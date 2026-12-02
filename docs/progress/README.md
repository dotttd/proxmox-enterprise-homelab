# Indeks Log Progres Harian

Catatan kronologis pengerjaan, revisi arsitektur, troubleshooting, dan hasil verifikasi lab Proxmox VE dari hari pertama hingga selesai.

## Ringkasan Status Project (per 2026-12-02 14:21 WIB)

- **Fase 0 — Selesai:** Admin Workstation WSL2 Ubuntu, `Ansible 2.20.1`, `Packer v1.16.2`, `Terraform v1.17.2`, dan struktur repo.
- **Fase 1 — Selesai:** MikroTik Lab (`RB941-2nD`, RouterOS `6.49.18`) terisolasi (`PRIVATE_OFFICE` + NAT `masquerade`), Cluster `pve-01` & `pve-02` (`5120 MB` / `5 GB` RAM per node) + ZFS `zfs-data` + `PC-Ops` QDevice (`Total votes: 3`), WireGuard di `CT 100`, dan Proxmox SDN VXLAN (`labzone`, `vnet20`, `vnet30`).
- **Fase 2 — Selesai:** Provisioning LXC via `terraform/` dan hardening OS via `ansible/` (termasuk pemisahan Day-0 `bootstrap.yml` vs Day-2 `site.yml`).
- **Fase 3 — Selesai:** **Technitium DNS** (`10.10.20.10`), **Step-CA PKI/ACME** (`10.10.20.11`), **Traefik v3.2.3** (`10.10.30.10`), **NetBox v4.7** (`10.10.20.12`, 4 prefix IPAM terisi, `restart: unless-stopped`), dan **Keycloak 26.0 SSO/OIDC** (`10.10.20.13`, `dodi@keycloak` Administrator Proxmox).
- **Fase 4 — Selesai:**
  - [x] **Step 4.1:** Monitoring di `mon-01` (`10.10.20.14`): Prometheus (11 target `node_exporter` termasuk `CT 100`), Grafana (`1860` & `10347`), Alertmanager (Node Down, CPU, RAM, Disk), PVE Exporter.
  - [x] **Step 4.2:** **Uptime Kuma** (`PC-Ops` `:3001`) + Bot Telegram **`ProxMon`**.
  - [x] **Step 4.3:** Backup `vzdump` (`Keep Last: 1`) + `rsync` offsite per-node (`pve-01` & `pve-02`) ke `PC-Ops:/backups/pve-offsite/<node>/` (mode *on-demand* via `/usr/local/sbin/pve-offsite-sync.sh`).
  - [x] **Step 4.4:** Uji **Zero-Trust** (`<OFFICE_GW>` & `10.10.10.11:8006` diblokir dari `dmz-web-01`, dengan pengecualian `traefik-01`), **DR Restore `CT 101`**, dan **HA Failover** (`pve-02` mati → `CT 101` menyala di `pve-01`, **RTO ~2 menit**, **RPO 5 menit ZFS / on-demand offsite**). Detail di [dr-runbook.md](../dr-runbook.md).
- **Upgrade Level 1 — Selesai:** GitHub Actions CI & Security Gate hijau di `master`, sync `bootstrap.yml`, `site.yml` (8 LXC), `infra-coverage.yml`, dan Prometheus (`14/14` targets `up`).
- **Upgrade Level 2 — Berjalan:**
  - [x] **Step 2.1:** Centralized Logging (**Grafana Loki `3.3.2`** di `mon-01` `1536 MB` + **Promtail** di seluruh 11 host untuk `systemd-journal`, **Traefik** JSON log, dan **Nginx** DMZ `https://app.lab.internal`, termasuk fix TLS 1.3 OpenSSL Debian 13).
  - [x] **Step 2.2:** End-to-End Zero-Trust Identity (**Keycloak SSO** untuk Grafana, NetBox, & Traefik `ForwardAuth` via `oauth2-proxy`, plus **Step-CA SSH User Certificates** via `ansible/ssh-ca.yml`).
  - [x] **Step 2.3:** **NetBox Dynamic Inventory** (`nb_inventory`) + Modular 3 Ansible Roles (`base_hardening`, `promtail`, `ssh_ca`) & Ansible Vault (`vault.yml.example`).
  - [ ] **Step 2.4:** Deduplicated & Encrypted Offsite Backup (`Restic` / `PBS`).

## Arsip Log Harian

| Tanggal | Fase | Ringkasan | File |
| :--- | :--- | :--- | :--- |
| **2026-11-13** | Fase 0 | Penetapan desain lab; revisi instalasi node ke VMware (`3584 MB` RAM); perbaikan WSL (`3.0.5`); instalasi Ansible, Packer, Terraform; scaffolding repo. | [2026-11-13.md](./2026-11-13.md) |
| **2026-11-16** | Fase 1 | Registrasi MAC WAN MikroTik Lab (`<MIKROTIK_ETHER1_MAC>`) di MikroTik Utama; setup awal Bridge VLAN Filtering; temuan DHCP `ether2` gagal. | [2026-11-16.md](./2026-11-16.md) |
| **2026-11-17** | Fase 1 | Fix `bridge-lab` Tagged VLAN 10/20/30; fix konflik IP WAN `<OFFICE_CONFLICT_IP>` (IP Phone Backup) → `<OFFICE_WAN_IP>`; nonaktifkan nested VT-x (fokus LXC); fix `nic0` & Hybrid Port `pvid=10`; fix repo Proxmox Debian 13 `trixie` `.sources`; install `pve-02`. | [2026-11-17.md](./2026-11-17.md) |
| **2026-11-18** | Fase 1 | Join Cluster `pve-01`+`pve-02`; WireGuard dipindah ke LXC `100` Privileged + NAT `MASQUERADE`; revisi `PC-Ops` (Win10 1803 → VMware Debian 12 + BIOS VT-x); fix ZFS replication (`zfs-data`, migrasi 4 detik); revisi VLAN 20/30 → Proxmox SDN VXLAN. | [2026-11-18.md](./2026-11-18.md) |
| **2026-11-19** | Fase 1 | Fix APT/typo/SSH di `PC-Ops`; pairing WireGuard `PC-Ops` & aktifkan QDevice (`Total votes: 3`); **Fase 1 selesai** (SDN VXLAN + `CT 101`); audit `mikrotik-lab.rsc`; setup skill `daily-progress-log`. | [2026-11-19.md](./2026-11-19.md) |
| **2026-11-20** | Fase 1–3 | Analisis `Expected votes: 2` saat cold-boot; verifikasi `tracert` split-tunnel; **Fase 2 selesai** (Terraform + Ansible); Step 3.1 **Technitium DNS** (`CT 202`) + `NRPT`; Step 3.2 Part A init **Step-CA** (`CT 203`). | [2026-11-20.md](./2026-11-20.md) |
| **2026-11-21** | Fase 3 | **Step 3.2 selesai** (**Traefik** + Step-CA HTTPS `pve.lab.internal`); **Step 3.3 selesai** (**NetBox** `CT 204` di `pve-02`, naik ke `2048 MB` RAM, fix YAML `dynamic.yml`); tambah rule `GEMINI.md` & definisi `sso-01`. | [2026-11-21.md](./2026-11-21.md) |
| **2026-11-23** | Fase 3–4 | **Fase 3 selesai:** **Keycloak 26** (`CT 205`, fix `UID 1000`, tanpa OTP, OIDC `dodi@keycloak` full admin); **Step 4.1 selesai** (`mon-01` `CT 206`, Prometheus/Grafana, fix token `pve-exporter`); **Step 4.2 selesai** (`Uptime Kuma` di `PC-Ops` + fix `Alertmanager` `default-null` + Telegram `ProxMon`); **Step 4.3** setup backup `vzdump` + `rsync` offsite jam `15:00`. | [2026-11-23.md](./2026-11-23.md) |
| **2026-11-24** | Fase 4 | **Fase 4 selesai:** Verifikasi backup `PC-Ops` (**Step 4.3**); **Step 4.4** lolos uji **Zero-Trust** (fix `chrony`, SSL renew, & `iptables` pengecualian Traefik di `CT 100`), **DR Restore `CT 101`**, dan **HA Failover** (**RTO ~2 menit**); update [dr-runbook.md](../dr-runbook.md) & [README.md](../../README.md). | [2026-11-24.md](./2026-11-24.md) |
| **2026-11-25** | Finalisasi | Sanitasi public repo & sinkronisasi drift IaC; kurasi 14 screenshot; fix NetBox `502 Bad Gateway` & isi 4 prefix IPAM; buat 2 diagram topologi Light Theme (`SVG`/`PNG`); tulis ulang `README.md` & rapikan gaya bahasa `docs/`. | [2026-11-25.md](./2026-11-25.md) |
| **2026-11-26** | Level 1 Upgrade | Pasang GitHub Actions CI/CD & Gitleaks (`.github/workflows/ci.yml`), pisahkan Ansible Day-0 (`bootstrap.yml`) vs Day-2 (`site.yml`), tambah target `CT 100` & alert CPU/Disk, serta playbook offsite `pve-01`/`pve-02` (`infra-coverage.yml`). | [2026-11-26.md](./2026-11-26.md) |
| **2026-11-30** | Level 1 Live Sync | CI hijau di `master`; RAM `pve-01`/`pve-02` naik ke `5 GB`; fix permanen NetBox `502` (`unless-stopped`); live sync `bootstrap.yml`, `site.yml` (8 LXC), `infra-coverage.yml` (`CT 100` + `rsync` per-node on-demand), & Prometheus (`14/14` targets `up`). | [2026-11-30.md](./2026-11-30.md) |
| **2026-12-01** | Level 2 Step 2.1 | Deploy **Grafana Loki** (`mon-01` `1536 MB`) & **Promtail** di seluruh 11 host (`systemd-journal`, **Traefik** JSON log, **Nginx** DMZ `https://app.lab.internal`); fix grup `promtail` & OpenSSL TLS 1.3 Debian 13; verifikasi query LogQL di Grafana Explore. | [2026-12-01.md](./2026-12-01.md) |
| **2026-12-02** | Level 2 Step 2.2 & 2.3 | **Step 2.2:** Keycloak SSO (Grafana, NetBox, Traefik `oauth2-proxy`) & Step-CA SSH 12h. **Step 2.3:** Seeding 11 host ke NetBox SSOT (`seed_netbox.py`), aktifkan `nb_inventory` (`tags_lxc-managed`), modularisasi 3 role Ansible, & template Ansible Vault. | [2026-12-02.md](./2026-12-02.md) |
