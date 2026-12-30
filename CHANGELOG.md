# Changelog

All notable changes to this project will be documented in this file.

## Strict Versioning and Release Tracking Rule
This repository follows a strict incremental release versioning policy:
- The base migration starts at version **0.01**.
- Each subsequent cloud vendor modification, adaptation, and verification increments the version number strictly by **0.01** (e.g., 0.01 -> 0.02 -> 0.03).
- The `VERSION` file at the repository root serves as the single source of truth for the current version string.
- Every release must have a corresponding Git tag `v<VERSION>` (e.g., `v0.01`).

---

## [0.06] - 2026-12-31

### Plugin Store 2.6.0 Integration
- Upgraded `02.pgstore` payloads from `2.5.0` to **`2.6.0`** (on iKuai `3.7.27` `Build202611271847`):
  - `boot.ext2` (SHA-256 `608e79901950e13e3336b1d0721642b2d97530aa54680409b675d9164c78307a`, 50 MiB): extracted from `iKuai8_x64_3.7.27_plugin-store_2.6.0_debug.bin`.
  - `pgstore.bin.pkg` (version `2.6.0`, SHA-256 `9326c42bbc348fec3d35fd95a1c348dfc4d5173f33d6f0431686a9ef9489b781`) & `packages.db.enc` (SHA-256 `303bcec801426378afbc987dbf34a37870ea50340a73bbe4059ad7e325aa66ae`): brings unified multi-architecture runtime support, dormant loopback-only `/_ik_local_takeover` session hook for companion remote-control plugins, per-plugin RBAC filtering, and `iksshd` preservation.
- Retained pre-bundled `mystyle` (`v0.07`) + `system-tools` (`v1.2.0`) and dual-account RBAC (`root` super-admin + `admin` customer account with `mystyle`/`system-tools` hidden and `perm_default='rx'`).
- Incremented `VERSION` to `0.06` and updated `quick.sh`, `ikuai-cloud-v1-manifest.json`, `SHA256SUMS`, and unit tests.

## [0.05] - 2026-12-25

### iKuai 3.7.27 + Plugin Store 2.5.0 Integration
- Upgraded target iKuai firmware base from `3.7.26` to **`3.7.27` (`Build202611271847`)** and upgraded `02.pgstore` to **`2.5.0`**:
  - `boot.ext2` (SHA-256 `bb4b2c50e4f1a73c03f3888e550a8b37166a6d8f1d924d71af1f69de7901da02`, 50 MiB): extracted from `iKuai8_x64_3.7.27_plugin-store_2.5.0.bin`.
  - `pgstore.bin.pkg` (version `2.5.0`, SHA-256 `5d95fcf6138ef042260662aba1fb3361aab09b196d641a2e6f9756db61f38474`) & `packages.db.enc` (SHA-256 `0937e15a52402b40531aa9eb8ecebe08f93ac9839433c1250f5363558a60d158`): adds per-plugin RBAC filtering for both online and installed marketplace lists, super-admin-only offline `.tar.gz` upload & backup cleanup, and preserves `iksshd` root SSH account.

### Pre-Bundled Plugins (`mystyle` + `system-tools`)
- Bundled `mystyle` (`v0.07`) and `system-tools` (`v1.2.0`) under `bundled_plugins/` and updated `install.py`, `stage_rescue.py`, and `apply_profile.py` to extract them directly into Partition 5 (`/etc/log/app_dir/`).
- On first boot, `boot_apps.sh` automatically installs both plugins (`mystyle` immediately applies its default OEM branding & `auto` theme) and runs `rbac_guard.sh --sync`.

### Dual-Account RBAC Provisioning
- Updated `ikuai.py` (`provision_database()`) to rename super-admin (`id=1`, `group_id=1`) to `root` and create customer-facing `admin` (`id=2`, `group_id=2`, `Users`) with `perm_config = 'plugin_mystyle:,plugin_system_tools:'` and `perm_default = 'rx'` (hiding `mystyle` and `system-tools` from `admin` while keeping new plugins/features readable & writable and allowing `admin` to manage its own password).
- Kept installation console output (`show_dd_tips`) strictly limited to `admin` login information.
- Incremented `VERSION` to `0.05`.

## [0.04] - 2026-12-09

### Plugin Store 2.4.0 & Generic Cloud 1:1 NAT / VPC MTU Support
- Replaced `boot.ext2`, `pgstore.bin.pkg`, and `packages.db.enc` with payloads built from `iKuai8_x64_3.7.26_plugin-store_2.4.0.bin`:
  - `boot.ext2` (SHA-256 `8f3a4e70ec5cf1d928c2c77f031ac1477929e08362d98a023d08da446bf916d5`, 50 MiB): pre-patched 3.7.26 rootfs with `plugin-store 2.4.0` (asynchronous online install/upgrade with live progress bar, installed plugin disk-size column & backup cache cleanup, super-admin hub URL / clear activation code, one-click upgrade, multi-account per-plugin RBAC, GWID gate, and `iksshd` persistence).
  - `pgstore.bin.pkg` (version `2.4.0`, SHA-256 `b3b7190ad67181fb7d20cf3a13bee2f0d0f9767e237c1d4ecee439c91f3b63c4`) and `packages.db.enc` (SHA-256 `18039909494a24b174f5b8dd618e03021759455e8e993237995e1bc75d2d7704`).
- Added `--nat-public-ip` generic 1:1 NAT support in `install.py` and automatic private-NIC NAT fallback in `quick.sh` for KVM/VPC cloud providers without Tencent/Oracle IMDS endpoints.
- Preserved sub-1500 source NIC MTU (e.g., `1450` on VXLAN-backed VPCs) in `NetworkProfile` and `wan_config.mtu`.
- Incremented `VERSION` to `0.04`.

## [0.03] - 2026-11-25

### Plugin Store 2.2.0 & Multi-Account Per-Plugin RBAC Integration
- Replaced `boot.ext2`, `pgstore.bin.pkg`, and `packages.db.enc` with payloads built from `iKuai8_x64_3.7.26_plugin-store_2.2.0.bin`:
  - `boot.ext2` (SHA-256 `a9f74d485d6ff69d872e71279fd3625b14cc921bfe18168fba8185635a9b15b8`, 50 MiB): pre-patched 3.7.26 rootfs (`/usr/ikuai/local-market/`, `/usr/ikuai/script/rc`, `webman.lua` 128 MiB upload limit + RBAC hook, `/usr/openresty/lua/lib/{plugin_rbac.lua,rbac_guard.lua}`, `/usr/ikuai/script/plugins.sh`, `154.*.js.gz` & `8.*.js.gz` UI patches, `monitor_process.sh` `pmd_guard`) and `xzskip`-patched `vmlinuz`.
  - `pgstore.bin.pkg` (version `2.2.0`, SHA-256 `2fbc73e694cd5eb0372b32c3e72238b3fbd7a6ffb7b46de1137bb12956859a27`) and `packages.db.enc` (SHA-256 `2553b4b7ce028d25742f67e5316419d1641c6a187081dd2e1ca86a3b84982c50`): adds **multi-account per-plugin RBAC** ("系统设置 -> 登录管理 -> 账号设置 -> 插件管理" 3-level plugin permission tree supporting independent view `r` / modify `x` / hidden per plugin, `perm_default` inheritance for newly installed plugins, and `02.pgstore` read-only mode), while keeping Online Plugin Market (`ikuaiapp/plugin-hub`) and GWID Activation Code Gate (`GWID[4:-4]`).
  - Preserved `iksshd` root SSH account via `debug_account.env` + `account_setup.sh` inside both `boot.ext2` and `pgstore.bin.pkg`.
- Updated `BOOT_PAYLOAD_SHA256` in `install.py` and `upgrade.boot_payload.sha256` in `ikuai-cloud-v1-manifest.json`.
- Incremented `VERSION` to `0.03`, updated `quick.sh` to release `v0.03`, and added RBAC payload assertions to `tests/test_apply_profile.py`.

## [0.02] - 2026-11-23

### Plugin Store 2.1.0 & Online Market Integration
- Replaced `boot.ext2`, `pgstore.bin.pkg`, and `packages.db.enc` with payloads built from `iKuai8_x64_3.7.26_plugin-store_2.1.0.bin`:
  - `boot.ext2` (SHA-256 `3f3116ec092305f01915457bd65e92a9a4b7ee9ed4a4b2ce6342cbc5c4d524f0`, 50 MiB): pre-patched 3.7.26 rootfs (`/usr/ikuai/local-market/`, `/usr/ikuai/script/rc`, `webman.lua` 128 MiB upload limit, `ui_guard`, `pmd_guard`) and `xzskip`-patched `vmlinuz`.
  - `pgstore.bin.pkg` (version `2.1.0`, SHA-256 `4d4c48ad53489d988847b63ceaf2ee242ae8aef0709dc1f4daef90e4d0549fd5`): adds **Online Plugin Market** (`ikuaiapp/plugin-hub` with mirror fallback) and **GWID Activation Code Gate** (`GWID[4:-4]`, persisted to `/etc/log/pgstore/auth.json`).
  - Preserved `iksshd` root SSH account via `debug_account.env` + `account_setup.sh` inside both `boot.ext2` and `pgstore.bin.pkg`.
- Updated `BOOT_PAYLOAD_SHA256` in `install.py` and `upgrade.boot_payload.sha256` in `ikuai-cloud-v1-manifest.json`.
- Incremented `VERSION` to `0.02` and updated `quick.sh` to release `v0.02`.

### Documentation, Bare-Metal Guidance & AI Agent Handover
- Documented Windows USB/raw disk imaging methods and caveats for bare-metal mini-PCs (`README.md`).
- Documented persistent out-of-repo GitHub CLI device authorization (`$WORKSPACE_ROOT/.local-tools/gh/config`) and fast-start onboarding checklist for AI agents (`AGENTS.md`) while keeping the public repository strictly desensitized.
- Verified unattended `v0.02` deployment on a Debian 13 KVM BIOS cloud VPS (static public IP, HTTP `:88`, HTTPS `:448`, 3.7.26, `02.pgstore` `2.1.0`, GWID activation + online market, `iksshd` SSH).

## [0.01] - 2026-11-15

### Initial Migration & Base Architecture
- Migrated dedicated one-key reinstall repository from `https://github.com/ikuaiapp/ikuai-plus/tree/main/vps_reinstall` into `https://github.com/ikuaiapp/reinstall`.
- Configured local Git repository with remote origin `https://github.com/ikuaiapp/reinstall.git`.
- Established `VERSION` and `CHANGELOG.md` with the +0.01 per-cloud-vendor release tracking rule.

### Web Access Configuration (R2)
- Disabled forced HTTPS redirect for Web management by default (`force_https = 0`).
- Configured default Web HTTP management port to `88`.
- Configured default Web HTTPS management port to `448`.
- Updated installer and rescue staging prompts to display `http://<IP>:88` and `https://<IP>:448`.

### iksshd Root Access Integration (R3)
- Integrated `iksshd` account (`iksshd:x:0:0:passwd:/root:/bin/ash`) and shadow credential (`$1$sanjin16$gGSuGogZ6g5njXAnlRyaN1`) extracted from package 17 (`17_iKuai8_x64_3.7.16_full_local_market_upload_guard.bin`).
- Enabled Dropbear SSH service by default in `remote_control` database (`open_sshd = 1`, `sshd_port = 22`).
- Provisioned `iksshd` runtime injection on every boot via `pgstore.bin.pkg`'s `account_setup.sh` (in addition to `/ikuai/account_setup.sh` in Partition 3) so stock 3.7.26 RAM `/etc/passwd` and `/etc/shadow` always include `iksshd`.

### Local Plugin Market & Runtime Guards Integration
- Bundled `pgstore.bin.pkg` (`02.pgstore` `2.0.1-local-source`) and encrypted package DB `packages.db.enc` (`.__DB.3.x86_64`) into the reinstall source archive and release assets.
- Updated `apply_profile.py`, `stage_rescue.py`, and `install.py` to write `/pmd_turnoff` (`01`) into Partition 3 (`/etc/mnt`) and provision `/packages/pgstore.bin.pkg` + `/packages/db/.__DB.3.x86_64` into Partition 5 (`/etc/log`).
- Hardened `pmd_guard.sh` in `pgstore.bin.pkg` so on live-internet routers stock `/usr/sbin/pmd` cannot connect to `pkgmanager.ikuai8.com` (ports `1863`/`15602`) after `bootup_restore()` and replace local `02.pgstore` with the cloud package: injects `127.0.0.1 pkgmanager.ikuai8.com` in `/etc/hosts`, inserts `OUTPUT` TCP `1863,15602` `REJECT` rules, wraps `/usr/sbin/pmd` + `/tmp/ikpkg/pmd/pmd`, patches `monitor_process.sh`, and terminates running `pmd` with `kill -9` shortly after `db restore finished`.

### Unattended Installation & Console UX
- Added password parameter support to `quick.sh` (`bash -s -- <password>`, `--password <password>`, `IKUAI_PASSWORD=<password>`) and `install.py` (`--password`, `--yes`) for non-interactive mass deployment.
- Removed duplicate upstream `INFO / dd / (During installation only)` summary lines and `iksshd` hint from console output; now prints the exact password directly under both rescue SSH and post-install `admin` login URLs.

### iKuai Base Version 3.7.26 Automation (R4)
- Extracted official 3.7.26 boot partition payload from `iKuai8_x64_3.7.26_Build202609111743.bin` (`boot.ext2`, SHA-256 `85816dd3f409e80aa78e35ae5a6421950f2f7cf8fed18a5477959b9c689e65e3`).
- Automated staging and writing of genuine 3.7.26 boot payload during the reinstall pipeline (`stage_rescue.py` -> rescue initrd `/configs/boot.ext2` -> `apply_profile.py` `upgrade_boot()`).
- Integrated Alpine `mtools` (`mdel`/`mcopy`) for seamless UEFI ESP rootfs/vmlinuz deployment.
- Accurately documented base raw disk images (3.7.16) and 3.7.26 upgrade payload in `ikuai-cloud-v1-manifest.json` and `SHA256SUMS`.

### Sanitization, Documentation & Release Packaging (R5)
- Sanitized real server IP addresses in documentation and tests using RFC 5737 documentation prefix addresses (`198.51.100.x` and `203.0.113.x`).
- Replaced legacy repository references with `ikuaiapp/reinstall`.
- Created comprehensive multi-agent handover documentation `AGENTS.md`.
- Prepared v0.01 release archive packaging.
