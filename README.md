# Enterprise Private Cloud & Automated Infrastructure Lab (Proxmox VE)

> **Target Role:** IT Infrastructure Engineer · Systems Engineer · Cloud & Platform Infrastructure  
> **Fokus Arsitektur:** *Zero-Trust Network Isolation*, *Resource-Efficient Virtualization* (`3.5 GB` RAM/node + *LXC-First*), *Infrastructure as Code* (Terraform + Ansible), *Internal PKI & OIDC SSO*, serta *High Availability & 3-2-1 Backup* yang diuji langsung (*Chaos / DR Verified*).

---

## Ringkasan Inti Project

Repository ini mendokumentasikan perancangan, otomasi, dan pengujian infrastruktur **Enterprise Private Cloud** berskala homelab yang berjalan **100% terisolasi dari jaringan produksi kantor**, dibangun menggunakan perangkat keras nyata yang tersedia tanpa mengganggu sistem operasi host bawaan.

### Masalah Nyata & Pendekatan Engineering
1. **Isolasi Total dari Jaringan Kantor:** Seluruh traffic keluar dari lab menuju segmen privat kantor (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) diblokir di router edge (**MikroTik hAP lite**) agar eksperimen infrastruktur tidak berisiko memengaruhi LAN perusahaan.
2. **Kendala Nested Virtualization (Non-VT-x & RAM Terbatas):** Host hypervisor (`Laptop 2` & `Laptop 3`) menjalankan Windows 11 dengan *Memory Integrity (Core Isolation)* aktif sehingga VT-x terkunci untuk VMware. Solusinya adalah menjalankan **Proxmox VE 9.2** (`3584 MB` RAM, `2 vCPU`, `20 GB` ZFS per node) dengan pola **LXC-First**.
3. **Bypass VLAN Tag Stripping pada Driver Windows/VMware:** Mode Bridged pada driver NIC Windows 11 membuang tag VLAN 802.1Q. Manajemen memakai port **Hybrid `pvid=10` Untagged** (`VLAN 10 MGMT`), sedangkan seluruh segmen workload dipindahkan ke **Proxmox SDN VXLAN** (`vnet20` & `vnet30`, MTU `1450`) dengan **`CT 100`** sebagai SDN Router & WireGuard Gateway.
4. **3-Node Quorum & Out-of-Band Operations:** Cluster 2-node (`pve-01` & `pve-02`) diperkuat dengan node eksternal **`PC-Ops`** (VM Debian 12 pada VMware Workstation 15 NAT) via WireGuard untuk **Corosync QDevice (Vote #3)**, **Uptime Kuma** (*black-box monitoring*), dan vault **Offsite Backup 3-2-1**.

---

## Arsitektur & Topologi

### Topologi 1 — Physical, Office LAN & Virtualization Stack
Menjelaskan jalur koneksi fisik jaringan kantor (`172.28.1.0/24`), pembatasan firewall di **MikroTik-Lab**, serta lapisan virtualisasi pada **Laptop 1**, **Laptop 2 (`pve-01`)**, **Laptop 3 (`pve-02`)**, dan **PC-Ops**.

![Topology 1 - Physical, Office LAN & Virtualization](./docs/topology-physical.png)

### Topologi 2 — Logical Lab Architecture (Nodes, SDN, LXC & WireGuard)
Menjelaskan seluruh arsitektur logikal lab: terowongan terenkripsi **WireGuard** (`10.10.99.0/24`), fabric antar-node (**Corosync Knet**, **ZFS Replication**, **VXLAN**), segmentasi **Core Infra** & **DMZ**, seluruh container LXC, serta kebijakan **Zero-Trust**.

![Topology 2 - Logical Lab Architecture](./docs/topology-logical.png)

---

## Segmentasi Jaringan & Inventaris Layanan

### Segmen Jaringan
| Segmen | Nama | Subnet | Gateway | Transport | Peran |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **VLAN 10** | `MGMT` | `10.10.10.0/24` | `10.10.10.1` (MikroTik) | Hybrid `pvid=10` (`ether3–4`) & Access (`ether2`) | Proxmox Web UI, SSH, Ansible, Corosync, uplink `CT 100` |
| **VNet 20** | `CORE-INFRA` | `10.10.20.0/24` | `10.10.20.1` (`CT 100 eth1`) | Proxmox SDN VXLAN (`labzone`, Tag `20`) | Internal DNS, Step-CA PKI, NetBox IPAM, Keycloak SSO, Monitoring |
| **VNet 30** | `APP-DMZ` | `10.10.30.0/24` | `10.10.30.1` (`CT 100 eth2`) | Proxmox SDN VXLAN (`labzone`, Tag `30`) | Traefik HTTPS Reverse Proxy & DMZ Web Workload |
| **VPN** | `WIREGUARD` | `10.10.99.0/24` | `10.10.99.1` (`CT 100 wg0`) | UDP `51820` (`DSTNAT` MikroTik → `CT 100`) | Akses aman Admin Workstation & `PC-Ops` (QDevice / Offsite) |

### Inventaris Node & Container LXC
| ID / Host | Node | IP Address | Layanan & Spesifikasi Utama | Akses HTTPS (`*.lab.internal`) |
| :--- | :--- | :--- | :--- | :--- |
| `MikroTik-Lab` | Hardware | `10.10.10.1` | RB941-2nD (RouterOS `6.49.18`), NAT, Isolasi Office LAN, `DSTNAT :51820` | — |
| `pve-01` | Laptop 2 | `10.10.10.11` | Proxmox VE 9.2 (VMware `VMnet0`, `3584 MB` RAM, ZFS `zfs-data`), `:9100` | `https://pve.lab.internal` |
| `pve-02` | Laptop 3 | `10.10.10.12` | Proxmox VE 9.2 (VMware `VMnet0`, `3584 MB` RAM, ZFS `zfs-data`), `:9100` | — |
| `PC-Ops` | OOB Host | `10.10.99.3` | Debian 12 VM (VMware 15 NAT): `corosync-qnetd` (`:5403`), Uptime Kuma (`:3001`), Offsite Backup | — |
| `CT 100` (`wg-gateway`) | `pve-01` | `10.10.10.10` / `.20.1` / `.30.1` / `.99.1` | Privileged LXC (`128 MB`), WireGuard Server, `dnsmasq` DHCP, `iptables` Zero-Trust DMZ | — |
| `CT 101` (`ha-test`) | HA Target | `10.10.20.x` | Workload uji **HA Failover**, ZFS Replication `*/5m`, & uji Backup/Restore | — |
| `CT 201` (`core-app-01`) | `pve-01` | `10.10.20.20` | LXC uji Fase 2 (Ansible SSH/UFW hardening + `node_exporter` `:9100`) | — |
| `CT 202` (`dns-01`) | `pve-01` | `10.10.20.10` | **Technitium DNS Server** (`:53`, UI `:5380`) — Authoritative zone `lab.internal` | — |
| `CT 203` (`step-ca`) | `pve-01` | `10.10.20.11` | **Smallstep Step-CA** (`:9000`) — Internal Root/Intermediate PKI + ACME | — |
| `CT 204` (`netbox-01`) | `pve-02` | `10.10.20.12` | **NetBox v4.7** (`2 vCPU`, `2048 MB` RAM) — DCIM & IPAM Source of Truth (`:8000`) | `https://netbox.lab.internal` |
| `CT 205` (`sso-01`) | `pve-01` | `10.10.20.13` | **Keycloak 26.0** (`768 MB` RAM, `:8080`) — Identity Provider OIDC untuk Proxmox (`dodi@keycloak`) | `https://sso.lab.internal` |
| `CT 206` (`mon-01`) | `pve-02` | `10.10.20.14` | **Monitoring Stack** (`1024 MB` RAM): Prometheus, Grafana, PVE Exporter, Alertmanager → Telegram `ProxMon` | `https://grafana.lab.internal` |
| `CT 301` (`dmz-web-01`) | `pve-01` | `10.10.30.20` | LXC DMZ terisolasi (Ansible hardening + UFW + `node_exporter` `:9100`) | — |
| `CT 302` (`traefik-01`) | `pve-01` | `10.10.30.10` | **Traefik v3.2.3** Reverse Proxy (`:80`/`:443`) + ACME otomatis ke `step-ca` | `https://traefik.lab.internal` |

---

## Implementasi Utama (Fase 0 – Fase 4)

### 1. Edge Isolation, SDN VXLAN & WireGuard Overlay (Fase 1)
- Konfigurasi router MikroTik [`mikrotik/mikrotik-lab.rsc`](./mikrotik/mikrotik-lab.rsc) memblokir seluruh trafik lab yang menuju `PRIVATE_OFFICE` (`RFC1918`) sambil mengizinkan akses internet dan `DSTNAT` WireGuard `51820/udp` ke `CT 100`.
- Cluster Proxmox VE `pve-cluster` berjalan dengan **3 Votes / Quorum 2** (`pve-01` + `pve-02` + `PC-Ops` QDevice) dan pool ZFS bernama seragam `zfs-data` (`20 GB`/node) untuk replikasi terjadwal setiap 5 menit (`*/5`).
- `CT 100` bertindak sebagai router inter-VNet, DHCP server (`dnsmasq`), gateway WireGuard (`MASQUERADE`), dan penegak isolasi DMZ (`iptables -I FORWARD -i eth2 ! -s 10.10.30.10 -d 10.10.10.0/24 -j DROP`).

### 2. Infrastructure as Code & Configuration Management (Fase 2)
- **Terraform (`bpg/proxmox` v0.123.1)** di [`terraform/main.tf`](./terraform/main.tf) mem-provision container LXC secara deklaratif ke datastore `zfs-data`, menyuntikkan DNS internal (`10.10.20.10`) serta SSH public key, lalu otomatis menghasilkan [`ansible/inventory.ini`](./ansible/inventory.ini).
- **Ansible** di [`ansible/base-hardening.yml`](./ansible/base-hardening.yml) melakukan *base hardening* seragam: instalasi `prometheus-node-exporter`, pembuatan user non-root `sysadmin` dengan key-based SSH, menonaktifkan `PermitRootLogin` & `PasswordAuthentication`, serta aktivasi **UFW** (`default deny incoming`) dengan pembukaan port per layanan secara dinamis (`host_service_ports`).

### 3. Enterprise Core Services: DNS, Internal PKI, IPAM & SSO (Fase 3)
- **Technitium DNS (`CT 202`) + Windows NRPT:** Menyediakan resolusi internal `*.lab.internal`; pada Laptop 1 diarahkan via **Windows NRPT** tanpa mengganggu DNS Wi-Fi kantor.
- **Step-CA (`CT 203`) + Traefik v3 (`CT 302`):** Seluruh dashboard internal dilayani melalui HTTPS valid (sertifikat ACME otomatis & *auto-renew*) tanpa port manual.
- **NetBox v4.7 (`CT 204`):** Berfungsi sebagai *IPAM & DCIM Source of Truth* untuk seluruh prefix, VLAN, node cluster, dan container lab.
- **Keycloak 26.0 (`CT 205`):** Terintegrasi sebagai **OIDC Identity Provider** ke Proxmox VE (`realm: keycloak`) dengan akun terpusat (`dodi@keycloak`).

### 4. Dual-Layer Observability, 3-2-1 Backup & Chaos Testing (Fase 4)
- **White-Box Telemetry (`CT 206`):** Stack Docker Compose [`compose/monitoring/docker-compose.yml`](./compose/monitoring/docker-compose.yml) menjalankan **Prometheus**, **PVE Exporter**, **Grafana**, dan **Alertmanager** dengan alert rules di [`compose/monitoring/alert-rules.yml`](./compose/monitoring/alert-rules.yml) yang terhubung ke bot Telegram **`ProxMon`**.
- **Black-Box Out-of-Band Monitoring (`PC-Ops`):** **Uptime Kuma** berjalan di luar cluster Proxmox agar tetap dapat mendeteksi dan mengirim notifikasi Telegram saat seluruh node lab mengalami gangguan total.
- **3-2-1 Backup Strategy:** Live ZFS (`zfs-data`) + snapshot harian `vzdump` lokal (`.tar.zst`) jam 14:00 WIB + sinkronisasi offsite harian `rsync` melalui tunnel WireGuard ke `PC-Ops:/backups/pve-offsite/` jam 15:00 WIB.

---

## Hasil Uji Disaster Recovery & Keamanan (Terverifikasi)

Detail SOP pemulihan bencana terdokumentasi di [`docs/dr-runbook.md`](./docs/dr-runbook.md):

| Skenario Pengujian | Metode Simulasi | Hasil Terukur / Verifikasi | Status |
| :--- | :--- | :--- | :---: |
| **HA Cluster Failover** | `pve-02` dimatikan mendadak saat `CT 101` aktif; `PC-Ops` menjaga quorum tetap tercapai | `pve-01` otomatis menyalakan `CT 101` dari replikasi ZFS (`RTO ~2 menit / ~120 detik`, `RPO 5 menit`) | **PASS** |
| **3-2-1 Offsite Backup & Restore** | Snapshot `vzdump` disinkronkan ke `PC-Ops`, lalu dilakukan simulasi restore penuh `CT 101` | Container pulih penuh ke `zfs-data` dan menyala normal (`Offsite RPO 24 jam`) | **PASS** |
| **Zero-Trust DMZ Isolation** | Uji koneksi langsung dari `dmz-web-01` (`10.10.30.20`) ke LAN kantor dan `10.10.10.11:8006` | LAN kantor terblokir MikroTik (`100% packet loss`), MGMT Proxmox terblokir `CT 100` (`Connection timed out`), sementara `traefik-01` tetap tembus | **PASS** |

---

## Bukti Implementasi (`docs/screenshots/`)

<details>
<summary>Klik untuk melihat daftar 14 screenshot verifikasi dari Fase 1 hingga Fase 4</summary>

- **Fase 1 (Edge & Cluster):**
  - [MikroTik VLAN, Routing & Firewall Isolation](./docs/screenshots/01-fase1-mikrotik-vlan-firewall.png)
  - [Proxmox Cluster 3 Votes & QDevice Online](./docs/screenshots/02-fase1-proxmox-cluster-qdevice.png)
- **Fase 2 (IaC & Hardening):**
  - [Terraform Plan Output](./docs/screenshots/03a-fase2-terraform-plan.png)
  - [Ansible Ping & Hardening Verification (Part 1)](./docs/screenshots/03b-fase2-ansible-ping-part1.png)
  - [Ansible Verification (Part 2)](./docs/screenshots/03c-fase2-ansible-ping-part2.png)
  - [Ansible Verification (Part 3)](./docs/screenshots/03d-fase2-ansible-ping-part3.png)
- **Fase 3 (Core Enterprise Services):**
  - [Valid Step-CA ACME HTTPS pada Proxmox UI](./docs/screenshots/04-fase3-stepca-https-pve.png)
  - [NetBox IPAM & DCIM Dashboard](./docs/screenshots/04b-fase3-netbox-ipam.png)
  - [Keycloak 26 OIDC SSO Users](./docs/screenshots/05-fase3-keycloak-sso-users.png)
- **Fase 4 (Observability, Backup & Zero-Trust):**
  - [Uptime Kuma Out-of-Band Monitoring](./docs/screenshots/06a-fase4-uptime-kuma.png)
  - [Telegram Bot ProxMon Alerting](./docs/screenshots/06b-fase4-telegram-alert.png)
  - [Grafana Proxmox Cluster & Nodes Dashboard](./docs/screenshots/06c-fase4-grafana-dashboard.png)
  - [Offsite Backup `rsync` Verification di PC-Ops](./docs/screenshots/07-fase4-offsite-backup-pc-ops.png)
  - [Zero-Trust DMZ Isolation Test Output](./docs/screenshots/08-fase4-zerotrust-dmz-test.png)

</details>

---

## Struktur Repository

```text
proxmox-enterprise-homelab/
├── README.md                        # Ringkasan arsitektur, inventaris & hasil uji SLA/DR
├── GEMINI.md                        # Guardrail eksekusi step-by-step workspace
├── .gitignore                       # Perlindungan file sensitif (.tfvars, .env, keys, tfstate)
├── docs/
│   ├── topology-physical.png        # Topologi 1: Jaringan fisik kantor, MikroTik & layer VMware (PNG/SVG)
│   ├── topology-logical.png         # Topologi 2: Cluster, SDN VXLAN, LXC & WireGuard (PNG/SVG)
│   ├── network-design.md            # Detail segmen VLAN/VXLAN, IPAM, port allocation & firewall matrix
│   ├── architecture-decisions.md    # Architecture Decision Records (ADR-01 s.d. ADR-11)
│   ├── dr-runbook.md                # SOP Disaster Recovery & hasil uji RTO/RPO
│   ├── progress/                    # Log progres & troubleshooting harian (2026-11-13 s.d. 2026-11-25)
│   └── screenshots/                 # 14 bukti screenshot dari Fase 1 hingga Fase 4
├── mikrotik/
│   └── mikrotik-lab.rsc             # Export konfigurasi RouterOS MikroTik Lab (sanitized)
├── terraform/
│   ├── providers.tf                 # Konfigurasi provider `bpg/proxmox` & `local`
│   ├── variables.tf                 # Definisi variabel & spesifikasi container LXC
│   ├── terraform.tfvars.example     # Template aman konfigurasi Terraform (tanpa credential)
│   └── main.tf                      # Provisioning LXC `zfs-data` + auto-generate `ansible/inventory.ini`
├── ansible/
│   ├── ansible.cfg                  # Konfigurasi koneksi SSH & privilege escalation Ansible
│   ├── base-hardening.yml           # Hardening SSH, non-root sudo user, UFW dinamis & `node_exporter`
│   └── inventory.ini                # Inventory host LXC (ter-generate otomatis oleh Terraform)
├── compose/
│   └── monitoring/
│       ├── docker-compose.yml       # Stack Prometheus, Alertmanager, PVE Exporter & Grafana
│       ├── prometheus.yml           # Target scrape PVE Exporter & Node Exporters
│       ├── alert-rules.yml          # Aturan alert node down, CPU, memori & storage
│       ├── .env.example             # Template credential Grafana
│       ├── alertmanager.yml.example # Template konfigurasi Telegram bot alert
│       └── pve.yml.example          # Template credential API Proxmox untuk PVE Exporter
└── packer/                          # Referensi direktori opsional untuk host dengan VT-x aktif
```

---

## Panduan Replikasi Cepat & Keamanan Repository

Semua file rahasia dan kredensial aktual (`.env`, `*.tfvars`, `*.tfstate`, `alertmanager.yml`, `pve.yml`, private SSH key, dan sertifikat) telah dikecualikan melalui [`.gitignore`](./.gitignore) dan digantikan template `*.example`.

1. **Siapkan Konfigurasi Jaringan Edge:** Adaptasikan aturan firewall dan VLAN pada [`mikrotik/mikrotik-lab.rsc`](./mikrotik/mikrotik-lab.rsc) sesuai subnet WAN lokal.
2. **Provisioning Container via Terraform:**
   ```bash
   cd terraform
   cp terraform.tfvars.example terraform.tfvars   # Isi endpoint API, token Proxmox & path SSH key
   terraform init
   terraform plan
   terraform apply
   ```
3. **Hardening OS & Monitoring Agent via Ansible:**
   ```bash
   cd ../ansible
   ansible lab_containers -m ping
   ansible-playbook base-hardening.yml
   ```
4. **Menjalankan Stack Monitoring (`CT 206`):**
   ```bash
   cd ../compose/monitoring
   cp .env.example .env
   cp pve.yml.example pve.yml
   cp alertmanager.yml.example alertmanager.yml
   docker compose up -d
   ```

---

## Dokumentasi Pendukung
- [Network Design & IPAM](./docs/network-design.md) — Alokasi port fisik, matriks firewall, routing SDN, dan konfigurasi DNS internal.
- [Architecture Decision Records (ADR)](./docs/architecture-decisions.md) — Catatan teknis (*ADR-01* s.d. *ADR-11*) berisi latar belakang masalah, opsi yang ditolak, dan alasan keputusan desain.
- [Disaster Recovery Runbook](./docs/dr-runbook.md) — Metrik verifikasi RTO/RPO dan hasil simulasi kegagalan.
- [Daily Progress & Troubleshooting Log](./docs/progress/README.md) — Rekam jejak penyelesaian masalah harian selama proses build.
