# Indeks Log Progres Harian

Catatan kronologis pengerjaan, revisi arsitektur, troubleshooting, dan hasil verifikasi lab Proxmox VE dari hari pertama hingga selesai.

## Ringkasan Status Project (per 2026-11-30 11:38 WIB)

- **Fase 0 — Selesai:** Admin Workstation WSL2 Ubuntu, `Ansible 2.20.1`, `Packer v1.16.2`, `Terraform v1.17.2`, dan struktur repo.
- **Fase 1 — Selesai:** MikroTik Lab (`RB941-2nD`, RouterOS `6.49.18`) terisolasi (`PRIVATE_OFFICE` + NAT `masquerade`), Cluster `pve-01` & `pve-02` (`5120 MB` / `5 GB` RAM per node) + ZFS `zfs-data` + `PC-Ops` QDevice (`Total votes: 3`), WireGuard di `CT 100`, dan Proxmox SDN VXLAN (`labzone`, `vnet20`, `vnet30`).
- **Fase 2 — Selesai:** Provisioning LXC via `terraform/` dan hardening OS via `ansible/` (termasuk pemisahan Day-0 `bootstrap.yml` vs Day-2 `site.yml`).
- **Fase 3 — Selesai:** **Technitium DNS** (`10.10.20.10`), **Step-CA PKI/ACME** (`10.10.20.11`), **Traefik v3.2.3** (`10.10.30.10`), **NetBox v4.7** (`10.10.20.12`, 4 prefix IPAM terisi, `restart: unless-stopped`), dan **Keycloak 26.0 SSO/OIDC** (`10.10.20.13`, `dodi@keycloak` Administrator Proxmox).
- **Fase 4 — Selesai:**
  - [x] **Step 4.1:** Monitoring di `mon-01` (`10.10.20.14`): Prometheus (11 target `node_exporter` termasuk `CT 100`), Grafana (`1860` & `10347`), Alertmanager (Node Down, CPU, RAM, Disk), PVE Exporter.
  - [x] **Step 4.2:** **Uptime Kuma** (`PC-Ops` `:3001`) + Bot Telegram **`ProxMon`**.
  - [x] **Step 4.3:** Backup `vzdump` (`Keep Last: 1`) + `rsync` offsite per-node (`pve-01` & `pve-02`) ke `PC-Ops:/backups/pve-offsite/<node>/` (mode *on-demand* via `/usr/local/sbin/pve-offsite-sync.sh`).
  - [x] **Step 4.4:** Uji **Zero-Trust** (`<OFFICE_GW>` & `10.10.10.11:8006` diblokir dari `dmz-web-01`, dengan pengecualian `traefik-01`), **DR Restore `CT 101`**, dan **HA Failover** (`pve-02` mati → `CT 101` menyala di `pve-01`, **RTO ~2 menit**, **RPO 5 menit ZFS / on-demand offsite**). Detail di [dr-runbook.md](../dr-runbook.md).
- **Upgrade Level 1 (CI/CD, IaC Hygiene, & Live Sync) — Selesai:**
  - [x] GitHub Actions CI & Security Gate (`.github/workflows/ci.yml`: `terraform fmt/validate`, `tflint`, `ansible-lint`, `yamllint`, `docker compose config`, `promtool`, `gitleaks`) berstatus **hijau** di branch `master`.
  - [x] Eksekusi live `bootstrap.yml`, `site.yml` (8 LXC seragam `sysadmin` + UFW + `:9100`), `infra-coverage.yml` (`CT 100` `:9100` & sync offsite per-node), serta reload Prometheus `mon-01` (`14/14` targets `up`).
  - [ ] Lanjut ke **Level 2** (`Grafana Loki`, `Full Keycloak SSO`, `NetBox Dynamic Inventory`).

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
