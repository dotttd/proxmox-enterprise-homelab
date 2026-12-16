# Proxmox VE Private Cloud & Automated Infrastructure Lab

[![Infrastructure CI & Security Gate](https://github.com/dotttd/proxmox-enterprise-homelab/actions/workflows/ci.yml/badge.svg)](https://github.com/dotttd/proxmox-enterprise-homelab/actions/workflows/ci.yml)

Dokumentasi perancangan, otomasi, dan pengujian infrastruktur private cloud berbasis **Proxmox VE** yang dibangun menggunakan perangkat keras terbatas (3 laptop kantor, 1 MikroTik hAP lite, 1 workstation `PC-Ops`, dan 1 host dedicated `PC-Ubuntus` untuk SIEM) dalam kondisi terisolasi penuh dari jaringan operasional kantor.

---

## Tujuan & Objective Lab

Lab ini dibangun untuk mempraktikkan siklus lengkap pengelolaan infrastruktur secara real, mulai dari isolasi jaringan fisik hingga uji kegagalan node dengan target berikut:

1. **Isolasi Jaringan Zero-Trust:** Menjalankan seluruh eksperimen lab tanpa risiko menyentuh jaringan privat kantor (`RFC1918`) maupun memodifikasi OS Windows bawaan perangkat kantor.
2. **High Availability & Quorum pada Resource Terbatas:** Membangun cluster 2-node Proxmox VE (`5120 MB` / `5 GB` RAM per node; sebelumnya `3584 MB` pada Fase 1–4, non-VT-x) yang tetap mencapai quorum 3 suara melalui QDevice eksternal (`PC-Ops`) dan mendukung replikasi ZFS terjadwal.
3. **Provisioning & Hardening Otomatis (IaC):** Menghilangkan setup manual container lewat Terraform (`bpg/proxmox`) dan menyamakan baseline keamanan SSH, UFW, serta agent metrik lewat Ansible.
4. **Layanan Inti Internal Terpusat:** Menyediakan DNS internal (`*.lab.internal`), sertifikat HTTPS otomatis dari CA internal, pencatatan IPAM/DCIM, serta login terpusat (OIDC SSO) untuk Proxmox.
5. **Observability Dua Lapis & Pemulihan Bencana Terukur:** Memantau metrik internal (`Prometheus`/`Grafana`), log terpusat (`Loki`/`Promtail`), dan ketersediaan dari luar cluster (`Uptime Kuma`), menerapkan backup 3-2-1 terenkripsi (`Restic`), serta mengukur langsung angka **RTO**, **RPO**, dan isolasi DMZ lewat simulasi kegagalan.
6. **Deteksi & Pencegahan Ancaman (SOC/IPS):** Memantau endpoint melalui **Wazuh SIEM `v4.14`**, mencegat payload serangan web di edge DMZ menggunakan **Suricata `7.0.10` IPS (`NFQUEUE`)**, memetakan uji serangan ke **MITRE ATT&CK**, dan mengirim notifikasi insiden real-time ke Bot Telegram **`ProxMon`**.

---

## 4 Tahap Pengerjaan Project

> **Prasyarat (Fase 0 — Admin Workstation):** Penyiapan WSL2 Ubuntu di Laptop 1, instalasi toolchain (`Terraform v1.17.2`, `Ansible 2.20.1`, `Packer v1.16.2`), dan struktur repository dengan `.gitignore` untuk melindungi file rahasia/state.

### Tahap 1 — Isolasi Jaringan Edge, Proxmox HA Cluster, SDN VXLAN, & WireGuard `[x]`
Membangun fondasi jaringan terisolasi, cluster 2-node, dan akses remote terenkripsi:
- **Edge Isolation (`MikroTik hAP lite`, RouterOS `6.49.18`):** Registrasi MAC `ether1` di jaringan kantor, NAT `masquerade` untuk internet lab, blokir total trafik keluar dari lab ke `PRIVATE_OFFICE` (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), serta `DSTNAT` UDP `51820` menuju gateway VPN.
- **Hypervisor & ZFS Replication (`pve-01`, `pve-02`):** Instalasi Proxmox VE 9.2 di VMware Workstation (`VMnet0` Bridged, non-VT-x, LXC-first), penyesuaian repository Debian 13 (`trixie`), pembatasan `zfs_arc_max = 1 GB`, penambahan disk ZFS `zfs-data` (`20 GB`/node), dan replikasi terjadwal setiap 5 menit (`*/5`).
- **WireGuard & 3-Node Quorum (`CT 100` & `PC-Ops`):** Menjalankan WireGuard server di Privileged LXC `100` (`wg-gateway`, `10.10.10.10`) dengan `MASQUERADE`, serta VM Debian 12 `PC-Ops` (`10.10.99.3`) di VMware Workstation 15 sebagai **Corosync QDevice (Vote #3)** sehingga cluster memiliki `Total votes: 3` (`Quorum: 2`).
- **Bypass VLAN Tag Stripping (`Proxmox SDN VXLAN`):** Karena driver NIC Windows 11 + VMware Bridged membuang tag VLAN 802.1Q, manajemen node memakai Hybrid Port `pvid=10` Untagged (`VLAN 10 MGMT`), sedangkan workload dipindahkan ke **Proxmox SDN VXLAN** (`labzone`, `vnet20`, `vnet30`, MTU `1450`) dengan `CT 100` sebagai router dan DHCP server (`dnsmasq`).

### Tahap 2 — Infrastructure as Code (`Terraform`) & Hardening (`Ansible`) `[x]`
Mengotomatiskan pembuatan container LXC dan standar keamanan OS:
- **Declarative Provisioning (`terraform/`):** Konfigurasi [`terraform/main.tf`](./terraform/main.tf), [`terraform/variables.tf`](./terraform/variables.tf), dan [`terraform/outputs.tf`](./terraform/outputs.tf) (`bpg/proxmox`) membuat LXC pada storage `zfs-data`, menyuntikkan DNS internal (`10.10.20.10`) dan SSH public key, lalu otomatis menghasilkan [`ansible/inventory.ini`](./ansible/inventory.ini) dengan user Day-2 (`sysadmin`).
- **Day-0 Bootstrap & Day-2 Idempotent Roles (`ansible/`):** Playbook [`ansible/bootstrap.yml`](./ansible/bootstrap.yml) (sekali pakai sebagai `root` pada LXC baru) menyiapkan akun `sysadmin` + sudo + SSH key, kemudian [`ansible/site.yml`](./ansible/site.yml) mengeksekusi 3 role modular (`base_hardening`, `promtail`, `ssh_ca`) secara idempoten (kompatibel dengan [`ansible/inventory.ini`](./ansible/inventory.ini) maupun **NetBox SSOT Dynamic Inventory** [`ansible/netbox_inventory.yml`](./ansible/netbox_inventory.yml)) serta mendukung secret terenkripsi via [`ansible/group_vars/all/vault.yml.example`](./ansible/group_vars/all/vault.yml.example).
- **CI/CD Quality & Security Gate (`.github/workflows/ci.yml`):** GitHub Actions memvalidasi setiap perubahan dengan `terraform fmt/validate`, `tflint`, `ansible-lint`, `ansible-playbook --syntax-check`, `yamllint`, `docker compose config`, `promtool`, dan `gitleaks`.

### Tahap 3 — Layanan Inti Internal (DNS, PKI/HTTPS, IPAM, & SSO) `[x]`
Membangun layanan infrastruktur internal pada zona `VNet 20 (CORE-INFRA)` dan `VNet 30 (APP-DMZ)`:
- **Step 3.1 — Internal DNS (`CT 202 dns-01`):** Deploy **Technitium DNS Server** (`10.10.20.10`) untuk authoritative zone `lab.internal`, dipadukan dengan **Windows NRPT** di Laptop 1 agar resolusi `.lab.internal` lewat WireGuard tidak mengganggu DNS kantor.
- **Step 3.2 — Private PKI, HTTPS Reverse Proxy, & SSH CA (`CT 203 step-ca` & `CT 302 traefik-01`):** Deploy **Smallstep Step-CA** (`10.10.20.11:9000`) dengan ACME provisioner + **SSH User/Host CA** ([`ansible/ssh-ca.yml`](./ansible/ssh-ca.yml)) dan **Traefik v3.2.3** (`10.10.30.10`) untuk sertifikat HTTPS otomatis (`24 jam`, *auto-renew*) seluruh dashboard `*.lab.internal` serta proteksi Traefik Dashboard via `oauth2-proxy` `ForwardAuth`.
- **Step 3.3 — IPAM & DCIM (`CT 204 netbox-01`):** Deploy **NetBox v4.7** di `pve-02` (`2 vCPU`, `2048 MB` RAM, `1024 MB` Swap) melalui `https://netbox.lab.internal` sebagai pencatat prefix subnet (`MGMT`, `CORE-INFRA`, `APP-DMZ`, `WIREGUARD`) dan inventaris host, terintegrasi dengan **Keycloak OIDC SSO** (`netbox-admin` → superuser).
- **Step 3.4 — Centralized SSO/OIDC (`CT 205 sso-01`):** Deploy **Keycloak 26.0** (`https://sso.lab.internal`, Realm `lab`) sebagai Identity Provider terpusat untuk **Proxmox VE** (`dodi@keycloak`), **Grafana** (`grafana-admin`), **NetBox** (`netbox-admin`), dan **Traefik Dashboard** (`oauth2-proxy` + role `traefik-admin`).

### Tahap 4 — Observability, Backup 3-2-1, & Chaos/DR Testing `[x]`
Memastikan visibilitas layanan, cadangan data offsite, dan validasi ketahanan sistem:
- **Step 4.1 — Internal White-Box Monitoring & Logging (`CT 206 mon-01`):** Stack [`compose/monitoring/docker-compose.yml`](./compose/monitoring/docker-compose.yml) di `pve-02` (`1536 MB` RAM) menjalankan **Prometheus** (12 target `node_exporter` termasuk `CT 100 wg-gateway` & `ubuntus` + `pve-exporter`), **Grafana** (`https://grafana.lab.internal`, dashboard `1860`, `10347`, & provisioned **Proxmox Restic Encrypted Offsite Backup**), **Alertmanager** (`InstanceDown`, `HighCpuUsage`, `HighMemoryUsage`, `HighDiskUsage`, `ResticBackupFailed`), dan **Grafana Loki** (`:3100`, TSDB v13, retensi `7 hari`) yang mengumpulkan log `systemd-journal`, **Traefik** JSON access log, dan **Nginx** dari seluruh 12 host via **Promtail** ([`ansible/logging.yml`](./ansible/logging.yml)).
- **Step 4.2 — Out-of-Band Monitoring & Alerting (`PC-Ops`):** Menjalankan **Uptime Kuma** (`10.10.99.3:3001`) di luar cluster Proxmox agar tetap melapor saat seluruh cluster mati; baik Uptime Kuma maupun Alertmanager terhubung ke Bot Telegram **`ProxMon`**.
- **Step 4.3 — Backup 3-2-1 (`vzdump` + Restic Encrypted Offsite):** Kombinasi ZFS live (`zfs-data`), snapshot backup lokal `vzdump` (`.tar.zst`, *Keep Last: 1*), dan backup **Restic** terenkripsi AES-256 + terdeduplikasi via SFTP/WireGuard dari kedua node (`pve-01` & `pve-02`) ke `PC-Ops:/backups/restic-repo` melalui `/usr/local/sbin/pve-restic-backup.sh` ([`ansible/backup.yml`](./ansible/backup.yml) & role `restic_backup`, dengan ekspor metrik `node_exporter` textfile ke Prometheus/Grafana).
- **Step 4.4 — Chaos, DR, & Security Testing:**
  - **Zero-Trust DMZ:** Memasang `iptables -I FORWARD -i eth2 ! -s 10.10.30.10 -d 10.10.10.0/24 -j DROP` di `CT 100` (mengecualikan `traefik-01`) dan menguji blokir dari `dmz-web-01` ke LAN kantor maupun Proxmox MGMT.
  - **Restore Backup:** Menghapus paksa `CT 101` lalu memulihkannya penuh dari arsip `.tar.zst` ke `zfs-data`.
  - **HA Failover:** Mematikan paksa `pve-02` saat `CT 101` aktif; `pve-01` otomatis menyalakan `CT 101` dalam **~2 menit (RTO ~120 detik)** dengan **RPO 5 menit** (ZFS Replication).

### Roadmap Upgrade Lanjutan (`Level 1`–`Level 3`)

Setelah fondasi **Tahap 1–4** selesai dibangun dan teruji, project dilanjutkan melalui **3 level upgrade bertahap** berdasarkan peningkatan cakupan fungsi dan kapasitas perangkat keras:
- **Level 1 — IaC Hygiene & CI/CD Gate *(Tanpa Tambahan Resource)*:** Menutup celah otomasi Day-0/Day-2, menambah validasi GitHub Actions CI + Gitleaks, dan melengkapi cakupan target monitoring/backup.
- **Level 2 — Enterprise Platform & Observability *(Upgrade RAM Node ke `5 GB`)*:** Menambah agregasi log terpusat (Loki/Promtail), SSO menyeluruh (`oauth2-proxy` + SSH CA), NetBox sebagai Dynamic Inventory SSOT, dan backup terenkripsi (Restic).
- **Level 3 — Enterprise Security & SOC *(Tambah Host Khusus `PC-Ubuntus`)*:** Memisahkan beban keamanan ke host khusus untuk Wazuh SIEM, Suricata IPS (`NFQUEUE`), simulasi serangan terisolasi (`CT 303`), pemetaan MITRE ATT&CK, dan alerting insiden ke Telegram.

**Status Implementasi per Level:**
- **Level 1 — CI/CD, IaC Hygiene, & Coverage `[x]` (Selesai `2026-11-30`):** GitHub Actions CI & Gitleaks (`.github/workflows/ci.yml`), pemisahan Ansible Day-0 (`bootstrap.yml`) vs Day-2 (`site.yml`), penambahan `CT 100` ke Prometheus (`14/14` targets `up`), perluasan alert CPU/Disk, & upgrade RAM `pve-01`/`pve-02` ke `5120 MB`.
- **Level 2 — Enterprise Platform, Observability Penuh, & Encrypted Backup `[x]` (Selesai `2026-12-03`):**
  - **Step 2.1 (`2026-12-01`):** Centralized Logging **Grafana Loki `3.3.2`** (`mon-01` `1536 MB`) + **Promtail** di 11 host (`systemd-journal`, **Traefik** JSON log, & **Nginx** DMZ `https://app.lab.internal`), termasuk workaround TLS 1.3 OpenSSL Debian 13.
  - **Step 2.2 (`2026-12-02`):** End-to-End **Keycloak SSO** (Grafana, NetBox, & Traefik Dashboard `oauth2-proxy` `ForwardAuth`) + **Step-CA SSH User Certificates** (`ansible/ssh-ca.yml`).
  - **Step 2.3 (`2026-12-02`):** **NetBox v4.7 SSOT** (`seed_netbox.py`, 11 host) + **Dynamic Inventory** (`netbox_inventory.yml`), modularisasi 3 role Ansible, & template **Ansible Vault**.
  - **Step 2.4 (`2026-12-03`):** Backup offsite terenkripsi & terdeduplikasi **Restic over SFTP** (`ansible/backup.yml` & role `restic_backup`) ke `PC-Ops:/backups/restic-repo`, alert `ResticBackupFailed`, & provisioned dashboard Grafana.
- **Level 3 — Enterprise Security (`In Progress`):**
  - [x] **Step 3.1 (`2026-12-10`):** Integrasi Dedicated Security Host **`PC-Ubuntus` (`ubuntus`, `10.10.10.15`)** (Ubuntu 22.04 LTS di VMware, `4.7 GiB` RAM, `57 GB` disk LVM) ke NetBox SSOT (`12` host), Ansible hardening/UFW (`security-host.yml`), Promtail, dan Prometheus (`:9100`).
  - [x] **Step 3.2 (`2026-12-10` s.d. `2026-12-11`):** Deploy **Wazuh SIEM `v4.14`** All-in-One (`wazuh-indexer`, `wazuh-manager`, `wazuh-dashboard`) di `ubuntus`, ekspos **`https://wazuh.lab.internal`** via Traefik Step-CA, aturan *least-privilege* `1514,1515/tcp` di `CT 100` untuk DMZ (`dmz-web-01`), & enrollment **Wazuh Agent** (`11` host/LXC termasuk `pve-01`, `pve-02`, `traefik-01`, `dmz-web-01`).
  - [x] **Step 3.3 (`2026-12-11` s.d. `2026-12-15`):** Pasang **Suricata `7.0.10` IPS (`NFQUEUE`)** di `traefik-01` (`512 MB` RAM, `local.rules` `sid:1000001–1000007`), siapkan portal demo Python/SQLite di `dmz-web-01` + **`CT 303 (attacker)`** (`10.10.30.50`), uji serangan (`nmap`, SQLi/XSS/LFI/`sqlmap`, `hydra`, lateral check) ke **MITRE ATT&CK** Wazuh, & aktifkan alert real-time **`custom-telegram`** → Telegram **`ProxMon`**.
  - [ ] **Step 3.4 *(Lanjutan)*:** Pelengkap OWASP (`A02`/`A10 SSRF`), **`auditd` + `Lynis` Hardening Audit**, **Trivy CI** scan, & *opsional* Cross-Lab Hybrid Identity (`Active Directory DC01` → Keycloak).

---

## Arsitektur & Topologi

### Topologi 1 — Physical, Office LAN & Virtualization Stack
Menunjukkan koneksi fisik jaringan kantor (`<OFFICE_LAN_SUBNET>`), firewall isolasi di **MikroTik-Lab**, serta lapisan virtualisasi pada **Laptop 1**, **Laptop 2 (`pve-01`)**, **Laptop 3 (`pve-02`)**, **PC-Ops**, dan **PC-Ubuntus (`ubuntus`)**.

![Topology 1 - Physical, Office LAN & Virtualization](./docs/topology-physical.png)

### Topologi 2 — Logical Lab Architecture (Nodes, SDN, LXC, WireGuard & Security)
Menunjukkan tunnel **WireGuard** (`10.10.99.0/24`), koneksi antar-node (**Corosync**, **ZFS Replication**, **VXLAN**), segmentasi **Core Infra** & **DMZ**, seluruh container LXC (termasuk `CT 303 attacker`), **Grafana Loki**, **Restic Offsite**, **Suricata IPS**, **Wazuh SIEM (`ubuntus`)**, dan jalur isolasi **Zero-Trust**.

![Topology 2 - Logical Lab Architecture](./docs/topology-logical.png)

---

## Segmentasi Jaringan & Inventaris Layanan

### Segmen Jaringan
| Segmen | Nama | Subnet | Gateway | Transport | Peran |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **VLAN 10** | `MGMT` | `10.10.10.0/24` | `10.10.10.1` (MikroTik) | Hybrid `pvid=10` (`ether3–4`) & Access (`ether2`) | Proxmox Web UI, SSH, Ansible, Corosync, uplink `CT 100` |
| **VNet 20** | `CORE-INFRA` | `10.10.20.0/24` | `10.10.20.1` (`CT 100 eth1`) | Proxmox SDN VXLAN (`labzone`, Tag `20`) | Internal DNS, Step-CA PKI, NetBox IPAM, Keycloak SSO, Monitoring |
| **VNet 30** | `APP-DMZ` | `10.10.30.0/24` | `10.10.30.1` (`CT 100 eth2`) | Proxmox SDN VXLAN (`labzone`, Tag `30`) | Traefik HTTPS Reverse Proxy & DMZ Web Workload |
| **VPN** | `WIREGUARD` | `10.10.99.0/24` | `10.10.99.1` (`CT 100 wg0`) | UDP `51820` (`DSTNAT` MikroTik → `CT 100`) | Akses Admin Workstation & `PC-Ops` (QDevice / Offsite) |

### Inventaris Node & Container LXC
| ID / Host | Node | IP Address | Layanan & Spesifikasi Utama | Akses HTTPS (`*.lab.internal`) |
| :--- | :--- | :--- | :--- | :--- |
| `MikroTik-Lab` | Hardware | `10.10.10.1` | RB941-2nD (RouterOS `6.49.18`), NAT, Isolasi Office LAN, `DSTNAT :51820` | — |
| `pve-01` | Laptop 2 | `10.10.10.11` | Proxmox VE 9.2 (VMware `VMnet0`, `5120 MB` RAM, ZFS `zfs-data`), `:9100` | `https://pve.lab.internal` |
| `pve-02` | Laptop 3 | `10.10.10.12` | Proxmox VE 9.2 (VMware `VMnet0`, `5120 MB` RAM, ZFS `zfs-data`), `:9100` | — |
| `ubuntus` (`PC-Ubuntus`) | `PC-Ubuntus` | `10.10.10.15` | Ubuntu 22.04 LTS VM (VMware `VMnet0`, `4.7 GiB` RAM, `57 GB` disk): **Wazuh SIEM `v4.14`**, `:9100`, Promtail, `custom-telegram` | `https://wazuh.lab.internal` |
| `PC-Ops` | OOB Host | `10.10.99.3` | Debian 12 VM (VMware 15 NAT): `corosync-qnetd` (`:5403`), Uptime Kuma (`:3001`), Offsite Backup | — |
| `CT 100` (`wg-gateway`) | `pve-01` | `10.10.10.10` / `.20.1` / `.30.1` / `.99.1` | Privileged LXC (`128 MB`), WireGuard Server, `dnsmasq` DHCP, `iptables` Zero-Trust DMZ | — |
| `CT 101` (`ha-test`) | HA Target | `10.10.20.x` | Workload uji **HA Failover**, ZFS Replication `*/5`, & uji Backup/Restore | — |
| `CT 201` (`core-app-01`) | `pve-01` | `10.10.20.20` | LXC uji Fase 2 (Ansible SSH/UFW hardening + `node_exporter` `:9100`) | — |
| `CT 202` (`dns-01`) | `pve-01` | `10.10.20.10` | **Technitium DNS Server** (`:53`, UI `:5380`) — Authoritative zone `lab.internal` | — |
| `CT 203` (`step-ca`) | `pve-01` | `10.10.20.11` | **Smallstep Step-CA** (`:9000`) — Internal Root/Intermediate PKI + ACME + **SSH User CA** (`12h` cert) | — |
| `CT 204` (`netbox-01`) | `pve-02` | `10.10.20.12` | **NetBox v4.7** (`2 vCPU`, `2048 MB` RAM, `1024 MB` Swap) — IPAM & DCIM (`:8000`) + Keycloak OIDC | `https://netbox.lab.internal` |
| `CT 205` (`sso-01`) | `pve-01` | `10.10.20.13` | **Keycloak 26.0** (`768 MB` RAM, `:8080`) — SSO/OIDC untuk Proxmox, Grafana, NetBox & Traefik | `https://sso.lab.internal` |
| `CT 206` (`mon-01`) | `pve-02` | `10.10.20.14` | **Monitoring & Logging Stack** (`1536 MB` RAM): Prometheus, Grafana (OIDC), Loki (`:3100`), PVE Exporter, Alertmanager | `https://grafana.lab.internal` |
| `CT 301` (`dmz-web-01`) | `pve-01` | `10.10.30.20` | **Nginx + DMZ Demo App** (`256 MB` RAM, `:80` → `:5000`), UFW, `node_exporter`, Promtail, `wazuh-agent` | `https://app.lab.internal` |
| `CT 302` (`traefik-01`) | `pve-01` | `10.10.30.10` | **Traefik v3.2.3** (`512 MB` RAM/Swap) + `oauth2-proxy` + **Suricata `7.0.10` IPS (`NFQUEUE`)** + `wazuh-agent` | `https://traefik.lab.internal` |
| `CT 303` (`attacker`) | `pve-01` | `10.10.30.50` | LXC uji serangan terisolasi (`256 MB` RAM, Debian 12): `nmap`, `curl`, `hydra` | — |

---

## Hasil Uji Disaster Recovery, Platform, & Keamanan

Detail prosedur pemulihan tersedia di [`docs/dr-runbook.md`](./docs/dr-runbook.md):

| Skenario Pengujian | Metode Simulasi | Hasil Terukur / Verifikasi | Status |
| :--- | :--- | :--- | :---: |
| **HA Cluster Failover** | `pve-02` dimatikan paksa saat `CT 101` aktif; `PC-Ops` menjaga quorum (`2/3`) | `pve-01` otomatis menyalakan `CT 101` dari replikasi ZFS (`RTO ~2 menit / ~120 detik`, `RPO 5 menit`) | **PASS** |
| **3-2-1 Backup & Restic Encrypted Offsite** | Simulasi hapus & restore penuh `CT 101` ke `zfs-data` + backup Restic AES-256 via SFTP dari `pve-01` & `pve-02` | `CT 101` pulih normal (`Offsite RPO 24 jam`); repo Restic `5.7 GB` terenkripsi di `PC-Ops:/backups/restic-repo` + metrik aktif di Grafana | **PASS** |
| **Zero-Trust DMZ & Least-Privilege SIEM** | Uji koneksi dari `dmz-web-01` (`10.10.30.20`) ke LAN kantor, `10.10.10.11:8006`, & `10.10.10.15` (`443`, `1514`, `1515`) | LAN kantor `100% packet loss` (MikroTik); `:8006` & `:443` `DROP` (`CT 100`); hanya `:1514` & `:1515` (Wazuh Agent) serta `traefik-01` yang diizinkan | **PASS** |
| **CI/CD Gate, Loki Logging & End-to-End SSO** | Push ke `master`, query LogQL di Grafana Explore, login OIDC di 4 layanan, & login SSH dengan sertifikat Step-CA (`12h`) | GitHub Actions hijau (`Terraform`, `TFLint`, `Ansible-Lint`, `YAML/Promtool`, `Gitleaks`); log 12 host masuk Loki; SSO + SSH CA aktif | **PASS** |
| **Edge IPS, MITRE ATT&CK & SOC Alerting** | 4 skenario serangan (`nmap`, SQLi/XSS/LFI/`sqlmap`, `hydra`, lateral check) dari `CT 303` (`10.10.30.50`) ke `https://app.lab.internal` | Request normal `200 OK`; payload web dicegat **Suricata `7.0.10` `NFQUEUE`**; terpetakan di **Wazuh MITRE ATT&CK** (`11` agents) & alert masuk Telegram `ProxMon` | **PASS** |

---

## Bukti Implementasi (`docs/screenshots/`)

<details>
<summary>Klik untuk melihat daftar 27 screenshot verifikasi (Tahap 1–4 & Upgrade Level 1–3)</summary>

- **Tahap 1 (Edge & Cluster):**
  - [MikroTik VLAN, Routing & Firewall Isolation](./docs/screenshots/01-fase1-mikrotik-vlan-firewall.png)
  - [Proxmox Cluster 3 Votes & QDevice Online](./docs/screenshots/02-fase1-proxmox-cluster-qdevice.png)
- **Tahap 2 (IaC & Hardening):**
  - [Terraform Plan Output](./docs/screenshots/03a-fase2-terraform-plan.png)
  - [Ansible Ping & Hardening Verification (Part 1)](./docs/screenshots/03b-fase2-ansible-ping-part1.png)
  - [Ansible Verification (Part 2)](./docs/screenshots/03c-fase2-ansible-ping-part2.png)
  - [Ansible Verification (Part 3)](./docs/screenshots/03d-fase2-ansible-ping-part3.png)
- **Tahap 3 (Layanan Inti Internal):**
  - [Valid Step-CA ACME HTTPS pada Proxmox UI](./docs/screenshots/04-fase3-stepca-https-pve.png)
  - [NetBox IPAM Prefixes Dashboard](./docs/screenshots/04b-fase3-netbox-ipam.png)
  - [Keycloak 26 OIDC SSO Users](./docs/screenshots/05-fase3-keycloak-sso-users.png)
- **Tahap 4 (Observability, Backup & Zero-Trust):**
  - [Uptime Kuma Out-of-Band Monitoring](./docs/screenshots/06a-fase4-uptime-kuma.png)
  - [Telegram Bot ProxMon Alerting](./docs/screenshots/06b-fase4-telegram-alert.png)
  - [Grafana Proxmox Cluster & Nodes Dashboard](./docs/screenshots/06c-fase4-grafana-dashboard.png)
  - [Offsite Backup `rsync` Verification di PC-Ops](./docs/screenshots/07-fase4-offsite-backup-pc-ops.png)
  - [Zero-Trust DMZ Isolation Test Output](./docs/screenshots/08-fase4-zerotrust-dmz-test.png)
- **Upgrade Level 1 (CI/CD & Security Gate):**
  - [GitHub Actions CI & Security Gate Runs](./docs/screenshots/09-level1-github-actions-ci.png)
- **Upgrade Level 2 (Loki, End-to-End SSO, NetBox SSOT, & Restic Offsite):**
  - [Grafana Loki Centralized Logs Explore](./docs/screenshots/10-level2-grafana-loki-logs.png)
  - [Keycloak ForwardAuth Login untuk Traefik](./docs/screenshots/11a-level2-sso-traefik-forwardauth.png)
  - [Traefik v3.2.3 Dashboard Pasca-Autentikasi SSO](./docs/screenshots/11b-level2-traefik-dashboard-sso.png)
  - [NetBox SSOT Devices (`pve-01`, `pve-02`, `ubuntus`)](./docs/screenshots/12a-level2-netbox-devices.png)
  - [NetBox SSOT Virtual Machines (9 LXC)](./docs/screenshots/12b-level2-netbox-virtual-machines.png)
  - [Grafana Dashboard Proxmox Restic Encrypted Offsite Backup](./docs/screenshots/13a-level2-restic-backup-grafana.png)
  - [Restic Encrypted Offsite Snapshots (`pve-01` & `pve-02`)](./docs/screenshots/13b-level2-restic-snapshots-cli.png)
- **Upgrade Level 3 (Wazuh SIEM, Suricata IPS, MITRE ATT&CK, & Alerting):**
  - [Wazuh SIEM v4.14 Endpoints (11 Active Agents)](./docs/screenshots/14-level3-wazuh-endpoints-11-agents.png)
  - [DMZ Demo Portal HTTPS Valid (`https://app.lab.internal`)](./docs/screenshots/15a-level3-dmz-portal-https.png)
  - [Suricata IPS (`NFQUEUE`) Block Log & Uji Payload dari `CT 303`](./docs/screenshots/15b-level3-suricata-ips-block.png)
  - [Wazuh MITRE ATT&CK Attack Mapping Dashboard](./docs/screenshots/16-level3-wazuh-mitre-attack.png)
  - [Real-Time Wazuh Security Alert di Telegram `ProxMon`](./docs/screenshots/17-level3-telegram-wazuh-alert.jpeg)

</details>

---

## Struktur Repository

```text
proxmox-enterprise-homelab/
├── README.md                        # Tujuan lab, 4 tahap pengerjaan, inventaris & hasil uji DR
├── .gitignore                       # Pengecualian file sensitif (.tfvars, .env, keys, tfstate, alertmanager.yml)
├── .github/
│   └── workflows/
│       └── ci.yml                   # GitHub Actions CI: Terraform, TFLint, Ansible-Lint, YAML/Promtool, Gitleaks
├── .tflint.hcl                      # Konfigurasi TFLint (preset recommended)
├── .yamllint.yml                    # Konfigurasi yamllint lintas workflow, Ansible & Compose
├── .ansible-lint                    # Konfigurasi ansible-lint (profile production)
├── .gitleaks.toml                   # Aturan secret scanning Gitleaks (+ allowlist placeholder .example)
├── docs/
│   ├── topology-physical.png        # Topologi 1: Jaringan fisik kantor, MikroTik & layer VMware (PNG/SVG)
│   ├── topology-logical.png         # Topologi 2: Cluster, SDN VXLAN, LXC & WireGuard (PNG/SVG)
│   ├── network-design.md            # Detail segmen VLAN/VXLAN, IPAM, port fisik & matriks firewall
│   ├── architecture-decisions.md    # Architecture Decision Records (ADR-01 s.d. ADR-18)
│   ├── dr-runbook.md                # Prosedur pemulihan bencana & hasil uji RTO/RPO
│   ├── progress/                    # Log progres & troubleshooting harian (2026-11-13 s.d. 2026-12-15)
│   └── screenshots/                 # 27 screenshot verifikasi Tahap 1–4 & Upgrade Level 1–3
├── mikrotik/
│   └── mikrotik-lab.rsc             # Export konfigurasi RouterOS MikroTik Lab (sanitized)
├── terraform/
│   ├── providers.tf                 # Konfigurasi provider `bpg/proxmox` & `local`
│   ├── variables.tf                 # Definisi variabel & spesifikasi container LXC
│   ├── outputs.tf                   # Output daftar IP LXC yang di-provision
│   ├── terraform.tfvars.example     # Template konfigurasi Terraform tanpa credential
│   └── main.tf                      # Provisioning LXC `zfs-data` + auto-generate `ansible/inventory.ini`
├── ansible/
│   ├── ansible.cfg                  # Konfigurasi SSH & privilege escalation Ansible
│   ├── requirements.yml             # Koleksi Ansible (`ansible.posix`, `community.general`, `netbox.netbox`)
│   ├── bootstrap.yml                # Day-0 bootstrap user `sysadmin` via `root` pada LXC baru
│   ├── base-hardening.yml           # Wrapper playbook role `base_hardening`
│   ├── logging.yml                  # Wrapper playbook role `promtail` & fix OpenSSL Debian 13
│   ├── ssh-ca.yml                   # Wrapper playbook role `ssh_ca` (TrustedUserCAKeys Step-CA)
│   ├── site.yml                     # Entrypoint Day-2 idempoten (3 role: `base_hardening`, `promtail`, `ssh_ca`)
│   ├── backup.yml                   # Deploy backup Restic terenkripsi & terdeduplikasi (`restic_backup`)
│   ├── security-host.yml            # Hardening, Promtail, & SSH CA untuk host security (`ubuntus`)
│   ├── wazuh-agent.yml              # Referensi IaC deploy/enroll role `wazuh_agent` ke host lab
│   ├── netbox-seed.yml              # Wrapper playbook seeding inventaris NetBox SSOT
│   ├── netbox_inventory.yml         # Dynamic Inventory plugin `netbox.netbox.nb_inventory`
│   ├── group_vars/                  # Template Ansible Vault (`all/vault.yml.example`)
│   ├── roles/                       # Role modular (`base_hardening/`, `promtail/`, `ssh_ca/`, `restic_backup/`, `wazuh_agent/`)
│   ├── scripts/                     # Helper script seeding API NetBox v4 (`seed_netbox.py`, 12 host)
│   ├── infra-coverage.yml           # Coverage `node_exporter` `CT 100` & legacy `rsync` `pve-01`/`pve-02`
│   ├── inventory.ini                # Inventory LXC Day-2 (ter-generate otomatis oleh Terraform)
│   └── inventory-infra.ini.example  # Template inventory node Proxmox, gateway (`CT 100`), & `security_nodes`
├── apps/
│   └── dmz-portal/
│       ├── app.py                   # Demo portal DMZ ringan (Python 3 + SQLite in-memory, target uji IPS/OWASP)
│       └── notes/                   # Dokumen internal contoh untuk pengujian akses & LFI
├── compose/
│   └── monitoring/
│       ├── docker-compose.yml       # Stack Prometheus, Alertmanager, PVE Exporter, Grafana & Loki
│       ├── grafana/                 # Provisioning & dashboard JSON (`Proxmox Restic Encrypted Offsite Backup`)
│       ├── loki-config.yml          # Konfigurasi Loki 3.x single-node (TSDB v13, retensi 7 hari)
│       ├── prometheus.yml           # Target scrape PVE Exporter & 12 Node Exporters (termasuk CT 100 & ubuntus)
│       ├── alert-rules.yml          # Aturan alert node down, CPU, memori, storage & Restic backup
│       ├── .env.example             # Template credential Grafana
│       ├── alertmanager.yml.example # Template konfigurasi Telegram bot alert
│       └── pve.yml.example          # Template credential API Proxmox untuk PVE Exporter
└── packer/                          # Referensi direktori opsional untuk host dengan VT-x aktif
```

---

## Panduan Replikasi & Keamanan Repository

Seluruh file rahasia dan state lokal (`.env`, `*.tfvars`, `*.tfstate`, `alertmanager.yml`, `pve.yml`, `ansible/inventory-infra.ini`, `ansible/group_vars/all/vault.yml`, private SSH key, dan sertifikat) dikecualikan melalui [`.gitignore`](./.gitignore) dan digantikan template `*.example`.

1. **Jaringan Edge:** Sesuaikan aturan firewall, static route, dan VLAN pada [`mikrotik/mikrotik-lab.rsc`](./mikrotik/mikrotik-lab.rsc) dengan subnet WAN lokal.
2. **Provisioning Container (`Terraform`):**
   ```bash
   cd terraform
   cp terraform.tfvars.example terraform.tfvars   # Isi endpoint API, token Proxmox & path SSH key
   terraform init && terraform plan && terraform apply
   ```
3. **Bootstrap Day-0 & Konfigurasi Day-2 (`Ansible`):**
   ```bash
   cd ../ansible
   export ANSIBLE_CONFIG="$PWD/ansible.cfg"
   ansible-playbook -i inventory.ini bootstrap.yml
   ansible-playbook -i inventory.ini site.yml
   # Atau memakai NetBox Dynamic Inventory + Vault:
   # ansible-playbook -i netbox_inventory.yml site.yml -e target_hosts=tags_lxc-managed --ask-vault-pass
   ```
4. **Backup Offsite Terenkripsi (`Restic`) & Host Security (`ubuntus`):**
   ```bash
   cp inventory-infra.ini.example inventory-infra.ini
   cp group_vars/all/vault.yml.example group_vars/all/vault.yml && ansible-vault encrypt group_vars/all/vault.yml
   ansible-playbook -i inventory-infra.ini backup.yml --ask-vault-pass
   ansible-playbook -i inventory-infra.ini security-host.yml
   ```
5. **Stack Monitoring & Logging (`CT 206`):**
   ```bash
   cd ../compose/monitoring
   cp .env.example .env && cp pve.yml.example pve.yml && cp alertmanager.yml.example alertmanager.yml
   docker compose up -d
   ```

---

## Dokumentasi Pendukung
- [Network Design & IPAM](./docs/network-design.md) — Alokasi port fisik, matriks firewall, routing SDN, dan konfigurasi DNS internal.
- [Architecture Decision Records (ADR)](./docs/architecture-decisions.md) — Catatan teknis (*ADR-01* s.d. *ADR-18*) berisi kendala lapangan, opsi yang ditolak, dan alasan keputusan desain.
- [Disaster Recovery Runbook](./docs/dr-runbook.md) — Prosedur failover, restore `vzdump`/offsite, pemulihan `chrony`/ACME, dan hasil uji RTO/RPO.
- [Daily Progress & Troubleshooting Log](./docs/progress/README.md) — Rekam jejak penyelesaian masalah harian selama proses build.
