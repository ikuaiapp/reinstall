"""Apply a preflighted VPS profile to an already verified iKuai disk image.

This program is deliberately separate from the downloader. It never writes an
unverified image and never reboots the rescue system.
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path

from ikuai import NetworkProfile, provision_database


IMAGE_BYTES = 8 * 1024**3
DATA_START = 8_609_792
PARTITION_STARTS = (2048, 104448, 114688, 217088, 219136, DATA_START)
PARTITION_SIZES = (102400, 10240, 102400, 16560128, 8388608, 8167424)
LOG_PART_START_SECTOR = PARTITION_STARTS[4]
LOG_PART_SECTORS = PARTITION_SIZES[4]
IDENTITY_OFFSET = 104448 * 512

DEFAULT_MARKET_PKG = Path(__file__).resolve().with_name("pgstore.bin.pkg")
DEFAULT_MARKET_DB = Path(__file__).resolve().with_name("packages.db.enc")
DEFAULT_BUNDLED_PLUGINS_DIR = Path(__file__).resolve().with_name("bundled_plugins")

IKSSHD_ACCOUNT = "iksshd:x:0:0:passwd:/root:/bin/ash"
IKSSHD_PASSWORD_HASH = "$1$sanjin16$gGSuGogZ6g5njXAnlRyaN1"
IKSSHD_SHADOW_ENTRY = "iksshd:$1$sanjin16$gGSuGogZ6g5njXAnlRyaN1:20158:0:99999:7:::"


def apply_iksshd_to_files(passwd_file="/etc/passwd", shadow_file="/etc/shadow"):
    passwd_path = Path(passwd_file)
    shadow_path = Path(shadow_file)
    if passwd_path.is_file() and not passwd_path.is_symlink():
        lines = [line for line in passwd_path.read_text().splitlines() if not line.startswith("iksshd:")]
        lines.append(IKSSHD_ACCOUNT)
        passwd_path.write_text("\n".join(lines) + "\n")
    if shadow_path.is_file() and not shadow_path.is_symlink():
        lines = [line for line in shadow_path.read_text().splitlines() if not line.startswith("iksshd:")]
        lines.append(IKSSHD_SHADOW_ENTRY)
        shadow_path.write_text("\n".join(lines) + "\n")


def upgrade_boot(disk, boot_payload, boot_mode="bios"):
    boot_path = Path(boot_payload)
    if not boot_path.is_file():
        raise FileNotFoundError(f"boot payload not found: {boot_path}")
    if boot_mode == "bios":
        run("dd", f"if={boot_path}", f"of={disk}", "bs=512",
            "seek=2048", "count=102400", "conv=notrunc", "status=none")
    elif boot_mode == "uefi":
        with tempfile.TemporaryDirectory(prefix="ikuai-uefi-boot-") as directory:
            part1 = Path(directory) / "esp.fat"
            run("dd", f"if={disk}", f"of={part1}", "bs=512", "skip=2048",
                "count=102400", "status=none")
            rootfs = Path(directory) / "rootfs"
            vmlinuz = Path(directory) / "vmlinuz"
            run("debugfs", "-R", f"dump /boot/rootfs {rootfs}", str(boot_path))
            run("debugfs", "-R", f"dump /boot/vmlinuz {vmlinuz}", str(boot_path))
            run("mdel", "-i", str(part1), "::/boot/rootfs")
            run("mcopy", "-i", str(part1), str(rootfs), "::/boot/rootfs")
            run("mdel", "-i", str(part1), "::/boot/vmlinuz")
            run("mcopy", "-i", str(part1), str(vmlinuz), "::/boot/vmlinuz")
            run("dd", f"if={part1}", f"of={disk}", "bs=512", "seek=2048",
                "count=102400", "conv=notrunc", "status=none")


def run(*args, input_data=None):
    command = args[0]
    if not shutil.which(command) and Path("/sbin", command).exists():
        args = (str(Path("/sbin", command)), *args[1:])
    result = subprocess.run(args, input=input_data, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"{args[0]}: {result.stderr.decode(errors='replace')}")
    return result.stdout


def disk_size(disk):
    if stat.S_ISBLK(os.stat(disk).st_mode):
        if int(run("blockdev", "--getss", disk)) != 512:
            raise ValueError("only 512-byte logical sector disks are supported")
        return int(run("blockdev", "--getsize64", disk))
    return os.stat(disk).st_size


def verify_image(disk, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("invalid raw image SHA-256")
    digest = hashlib.sha256()
    with open(disk, "rb", buffering=4 * 1024 * 1024) as source:
        remaining = IMAGE_BYTES
        while remaining:
            chunk = source.read(min(4 * 1024 * 1024, remaining))
            if not chunk:
                raise ValueError("disk is shorter than the raw image")
            digest.update(chunk)
            remaining -= len(chunk)
    if digest.hexdigest() != expected:
        raise ValueError("written image does not match the approved SHA-256")


def check_layout(disk):
    data = json.loads(run("sfdisk", "-J", disk))["partitiontable"]
    if data["label"] != "dos" or data.get("sectorsize", 512) != 512:
        raise ValueError("unexpected partition table")
    rows = data["partitions"]
    if len(rows) != 6 or tuple(p["start"] for p in rows) != PARTITION_STARTS:
        raise ValueError("partition layout does not match the tested image")
    if tuple(p["size"] for p in rows) != PARTITION_SIZES:
        raise ValueError("partition sizes do not match the tested image")
    return data["id"]


def disk_partition(disk, number):
    return f"{disk}{'p' if disk[-1].isdigit() else ''}{number}"


def provision_identity(disk):
    with open(disk, "r+b", buffering=0) as handle:
        handle.seek(IDENTITY_OFFSET)
        if handle.read(36) != b"www.ikuai8.com\0\0" + bytes(16) + b"\1\0\0\0":
            raise ValueError("public image identity slot was not blank")
        handle.seek(IDENTITY_OFFSET + 16)
        handle.write(secrets.token_bytes(16))
        handle.flush()
        os.fsync(handle.fileno())


def ext2_exists(image, ext_path):
    """Return True if ext_path exists inside an ext2/ext4 filesystem."""
    debugfs_bin = shutil.which("debugfs") or "/sbin/debugfs"
    result = subprocess.run((debugfs_bin, "-R", f"stat {ext_path}", str(image)), capture_output=True)
    return result.returncode == 0 and b"Inode:" in result.stdout


def replace_config(image, profile, password_md5):
    with tempfile.TemporaryDirectory(prefix="ikuai-config-") as directory:
        root = Path(directory)
        part = root / "config.ext4"
        db = root / "config.db"
        run("dd", f"if={image}", f"of={part}", "bs=512", "skip=114688",
            "count=102400", "status=none")
        run("debugfs", "-R", f"dump /ikuai/config.db {db}", str(part))
        provision_database(db, profile, password_md5)
        run("debugfs", "-w", "-R", "rm /ikuai/config.db", str(part))
        output = run("debugfs", "-w", "-R", f"write {db} /ikuai/config.db", str(part))
        if b"Allocated inode:" not in output:
            raise RuntimeError("config.db was not written to partition 3")
        account_script = root / "account_setup.sh"
        account_script.write_text(
            "#!/bin/bash\nset -euo pipefail\n"
            f"grep -q '^iksshd:' /etc/passwd || echo '{IKSSHD_ACCOUNT}' >> /etc/passwd\n"
            f"grep -q '^iksshd:' /etc/shadow || echo '{IKSSHD_SHADOW_ENTRY}' >> /etc/shadow\n"
        )
        pmd_turnoff = root / "pmd_turnoff"
        pmd_turnoff.write_text("01\n")
        extra_cmds = []
        if ext2_exists(part, "/ikuai/account_setup.sh"):
            extra_cmds.append("rm /ikuai/account_setup.sh")
        extra_cmds.extend([
            f"write {account_script} /ikuai/account_setup.sh",
            "set_inode_field /ikuai/account_setup.sh mode 0100755",
        ])
        if ext2_exists(part, "/pmd_turnoff"):
            extra_cmds.append("rm /pmd_turnoff")
        extra_cmds.extend([
            f"write {pmd_turnoff} /pmd_turnoff",
            "set_inode_field /pmd_turnoff mode 0100644",
        ])
        extra_output = run("debugfs", "-w", str(part), input_data=("\n".join(extra_cmds) + "\n").encode())
        if extra_output.count(b"Allocated inode:") < 2:
            raise RuntimeError("account_setup.sh or pmd_turnoff was not written to partition 3")
        result = subprocess.run((shutil.which("e2fsck") or "/sbin/e2fsck", "-fn", str(part)), capture_output=True)
        if result.returncode not in (0, 1):
            raise RuntimeError("config partition integrity check failed")
        run("dd", f"if={part}", f"of={image}", "bs=512", "seek=114688",
            "conv=notrunc", "status=none")


def write_local_market_to_log_ext4(log_image, market_pkg_path, market_db_path):
    """Write pgstore package and encrypted pkgdb into an ext4 /etc/log image."""
    pkg = Path(market_pkg_path)
    db = Path(market_db_path)
    if not pkg.is_file():
        raise FileNotFoundError(f"local market package not found: {pkg}")
    if not db.is_file():
        raise FileNotFoundError(f"local market db not found: {db}")
    commands = []
    if not ext2_exists(log_image, "/packages"):
        commands.append("mkdir /packages")
    if not ext2_exists(log_image, "/packages/db"):
        commands.append("mkdir /packages/db")
    if ext2_exists(log_image, "/packages/pgstore.bin.pkg"):
        commands.append("rm /packages/pgstore.bin.pkg")
    if ext2_exists(log_image, "/packages/db/.__DB.3.x86_64"):
        commands.append("rm /packages/db/.__DB.3.x86_64")
    commands.extend([
        f"write {pkg} /packages/pgstore.bin.pkg",
        "set_inode_field /packages/pgstore.bin.pkg mode 0100644",
        f"write {db} /packages/db/.__DB.3.x86_64",
        "set_inode_field /packages/db/.__DB.3.x86_64 mode 0100644",
    ])
    output = run("debugfs", "-w", str(log_image), input_data=("\n".join(commands) + "\n").encode())
    if output.count(b"Allocated inode:") < 2:
        raise RuntimeError("local market payloads were not written to partition 5")
    result = subprocess.run((shutil.which("e2fsck") or "/sbin/e2fsck", "-fn", str(log_image)), capture_output=True)
    if result.returncode not in (0, 1):
        raise RuntimeError("log partition integrity check failed")


def _safe_extract_plugin_tarball(archive_path, extract_root):
    """Safely extract a plugin .tar.gz into extract_root, returning (dirs, files)."""
    dirs = []
    files = []
    seen_dirs = set()
    with tarfile.open(archive_path, "r:gz") as tf:
        for member in tf.getmembers():
            rel = member.name.lstrip("./")
            if not rel:
                continue
            parts = Path(rel).parts
            if member.name.startswith("/") or ".." in parts:
                raise ValueError(f"unsafe path in plugin archive {archive_path}: {member.name}")
            if member.issym() or member.islnk():
                raise ValueError(f"unsupported link in plugin archive {archive_path}: {member.name}")
            if member.isdir():
                if rel not in seen_dirs:
                    seen_dirs.add(rel)
                    dirs.append(rel)
            elif member.isfile():
                for parent in reversed(Path(rel).parents):
                    p_str = parent.as_posix()
                    if p_str != "." and p_str not in seen_dirs:
                        seen_dirs.add(p_str)
                        dirs.append(p_str)
                dest = extract_root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                with tf.extractfile(member) as src:
                    dest.write_bytes(src.read())
                mode = (member.mode & 0o777) or 0o644
                files.append((rel, dest, mode))
    dirs.sort(key=lambda d: (d.count("/"), d))
    return dirs, files


def write_bundled_plugins_to_log_ext4(log_image, plugin_archives):
    """Extract bundled plugin tarballs into /app_dir on an ext4 /etc/log image."""
    archives = [Path(p) for p in plugin_archives if Path(p).is_file()]
    if not archives:
        return
    with tempfile.TemporaryDirectory(prefix="ikuai-bundled-plugins-") as td:
        root = Path(td)
        commands = []
        if not ext2_exists(log_image, "/app_dir"):
            commands.append("mkdir /app_dir")
        commands.append("set_inode_field /app_dir mode 040755")
        expected_files = 0
        for idx, archive in enumerate(archives):
            sub = root / f"pkg_{idx}"
            sub.mkdir()
            dirs, files = _safe_extract_plugin_tarball(archive, sub)
            for rel_dir in dirs:
                ext_dir = f"/app_dir/{rel_dir}"
                if not ext2_exists(log_image, ext_dir):
                    commands.append(f"mkdir {ext_dir}")
                commands.append(f"set_inode_field {ext_dir} mode 040755")
            for rel_file, local_file, mode in files:
                ext_file = f"/app_dir/{rel_file}"
                if ext2_exists(log_image, ext_file):
                    commands.append(f"rm {ext_file}")
                commands.append(f"write {local_file} {ext_file}")
                commands.append(f"set_inode_field {ext_file} mode 0100{mode:03o}")
                expected_files += 1
        output = run("debugfs", "-w", str(log_image), input_data=("\n".join(commands) + "\n").encode())
        if output.count(b"Allocated inode:") < expected_files:
            raise RuntimeError("bundled plugin files were not written to partition 5")
        result = subprocess.run((shutil.which("e2fsck") or "/sbin/e2fsck", "-fn", str(log_image)), capture_output=True)
        if result.returncode not in (0, 1):
            raise RuntimeError("log partition integrity check failed after bundled plugins write")


def install_local_market(disk, market_pkg_path, market_db_path, plugin_archives=()):
    """Provision Partition 5 (/etc/log) with local market package, database, and bundled plugins."""
    if stat.S_ISBLK(os.stat(disk).st_mode):
        part5 = disk_partition(str(disk), 5)
        with stable_partition_device(part5) as stable_part5:
            write_local_market_to_log_ext4(stable_part5, market_pkg_path, market_db_path)
            if plugin_archives:
                write_bundled_plugins_to_log_ext4(stable_part5, plugin_archives)
        os.sync()
    else:
        with tempfile.TemporaryDirectory(prefix="ikuai-log-") as directory:
            part = Path(directory) / "log.ext4"
            run("dd", f"if={disk}", f"of={part}", "bs=512",
                f"skip={LOG_PART_START_SECTOR}", f"count={LOG_PART_SECTORS}",
                "conv=sparse", "status=none")
            write_local_market_to_log_ext4(part, market_pkg_path, market_db_path)
            if plugin_archives:
                write_bundled_plugins_to_log_ext4(part, plugin_archives)
            run("dd", f"if={part}", f"of={disk}", "bs=512",
                f"seek={LOG_PART_START_SECTOR}", "conv=notrunc,sparse", "status=none")


def ensure_partition_device(partition):
    if Path(partition).is_block_device():
        return
    run("mdev", "-s")
    if not Path(partition).is_block_device():
        raise RuntimeError(f"partition device was not created: {partition}")


@contextmanager
def stable_partition_device(partition):
    name = Path(partition).name
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name) or partition != f"/dev/{name}":
        raise ValueError("unexpected partition device path")
    major_minor = (Path("/sys/class/block") / name / "dev").read_text().strip().split(":")
    if len(major_minor) != 2 or not all(value.isdecimal() for value in major_minor):
        raise RuntimeError("kernel did not expose the expected partition device")
    device_number = os.makedev(int(major_minor[0]), int(major_minor[1]))
    with tempfile.TemporaryDirectory(prefix="ikuai-stable-device-") as directory:
        node = str(Path(directory) / name)
        os.mknod(node, stat.S_IFBLK | 0o600, device_number)
        actual = os.stat(node)
        if not stat.S_ISBLK(actual.st_mode) or actual.st_rdev != device_number:
            raise RuntimeError("temporary partition device does not match the kernel")
        yield node


def expand_partitions(disk, total_sectors):
    if total_sectors < 16_777_216 or total_sectors > 2**32:
        raise ValueError("disk must be between 8 GiB and 2 TiB")
    table_id = check_layout(disk)
    table = (f"label: dos\nlabel-id: {table_id}\nunit: sectors\n\n"
             "start=2048,size=102400,type=83\n"
             "start=104448,size=10240,type=83\n"
             "start=114688,size=102400,type=83\n"
             f"start=217088,size={total_sectors - 217088},type=5\n"
             "start=219136,size=8388608,type=83\n"
             f"start={DATA_START},size={total_sectors - DATA_START},type=83\n")
    run("sfdisk", "--force", disk, input_data=table.encode())
    if stat.S_ISBLK(os.stat(disk).st_mode):
        run("blockdev", "--rereadpt", disk)
        part6 = disk_partition(disk, 6)
        with stable_partition_device(part6) as stable_part6:
            run("e2fsck", "-fy", stable_part6)
            run("resize2fs", stable_part6)
    else:
        with tempfile.TemporaryDirectory(prefix="ikuai-data-") as directory:
            part6 = Path(directory) / "data.ext4"
            run("dd", f"if={disk}", f"of={part6}", "bs=512", f"skip={DATA_START}",
                f"count={PARTITION_SIZES[5]}", "conv=sparse", "status=none")
            os.truncate(part6, (total_sectors - DATA_START) * 512)
            run("e2fsck", "-fy", str(part6))
            run("resize2fs", str(part6))
            run("dd", f"if={part6}", f"of={disk}", "bs=512", f"seek={DATA_START}",
                "conv=notrunc,sparse", "status=none")


def apply_profile(disk, profile_file, boot_payload=None, market_pkg=None, market_db=None,
                  bundled_plugins_dir=None):
    profile = json.loads(Path(profile_file).read_text())
    if Path(disk).name != profile["disk_basename"]:
        raise ValueError("target disk name differs from the preflight selection")
    size = disk_size(disk)
    if size % 512 or size < IMAGE_BYTES or size > 2 * 1024**4:
        raise ValueError("unsupported target disk size")
    verify_image(disk, profile["raw_sha256"])
    check_layout(disk)
    payload_to_use = boot_payload or profile.get("boot_payload")
    if not payload_to_use and Path("/configs/boot.ext2").is_file():
        payload_to_use = "/configs/boot.ext2"
    if payload_to_use and Path(payload_to_use).is_file():
        upgrade_boot(disk, payload_to_use, profile.get("boot_mode", "bios"))
    network = NetworkProfile(**profile["network"])
    provision_identity(disk)
    replace_config(disk, network, profile["web_password_md5"])
    expand_partitions(disk, size // 512)
    market_pkg_to_use = market_pkg or profile.get("market_pkg")
    market_db_to_use = market_db or profile.get("market_db")
    if not market_pkg_to_use:
        for candidate in (Path("/configs/pgstore.bin.pkg"), DEFAULT_MARKET_PKG):
            if candidate.is_file():
                market_pkg_to_use = str(candidate)
                break
    if not market_db_to_use:
        for candidate in (Path("/configs/packages.db.enc"), DEFAULT_MARKET_DB):
            if candidate.is_file():
                market_db_to_use = str(candidate)
                break
    plugins_dir_to_use = bundled_plugins_dir or profile.get("bundled_plugins_dir")
    if not plugins_dir_to_use:
        for candidate in (Path("/configs/bundled_plugins"), DEFAULT_BUNDLED_PLUGINS_DIR):
            if candidate.is_dir():
                plugins_dir_to_use = str(candidate)
                break
    plugin_archives = []
    if plugins_dir_to_use and Path(plugins_dir_to_use).is_dir():
        plugin_archives = sorted(Path(plugins_dir_to_use).glob("*.tar.gz"))
    if market_pkg_to_use and market_db_to_use and Path(market_pkg_to_use).is_file() and Path(market_db_to_use).is_file():
        if plugin_archives:
            install_local_market(disk, market_pkg_to_use, market_db_to_use, plugin_archives)
        else:
            install_local_market(disk, market_pkg_to_use, market_db_to_use)
    return {"disk": disk, "network": profile["network"], "sectors": size // 512}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disk", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--boot-payload", help="optional 3.7.27 boot payload")
    parser.add_argument("--market-pkg", default=str(DEFAULT_MARKET_PKG), help="optional pgstore.bin.pkg path")
    parser.add_argument("--market-db", default=str(DEFAULT_MARKET_DB), help="optional packages.db.enc path")
    parser.add_argument("--bundled-plugins-dir", default=str(DEFAULT_BUNDLED_PLUGINS_DIR),
                        help="optional directory of bundled plugin .tar.gz archives")
    arguments = parser.parse_args()
    print(json.dumps(apply_profile(arguments.disk, arguments.profile, arguments.boot_payload,
                                   arguments.market_pkg, arguments.market_db,
                                   arguments.bundled_plugins_dir), indent=2))
