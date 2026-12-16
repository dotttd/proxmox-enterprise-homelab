# Network Design & IPAM

Referensi segmen jaringan, alokasi port fisik, IPAM, routing Proxmox SDN VXLAN, dan aturan firewall lab.

## 1. Segmen Jaringan (VLAN & Overlay/Tunnel)

| Segmen / ID | Nama | Subnet | Gateway | Transport | Fungsi |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **VLAN 10** | `MGMT` | `10.10.10.0/24` | `10.10.10.1` | MikroTik Hybrid (`pvid=10` di `ether3–4`, Access di `ether2`) | Proxmox Web UI, SSH, Ansible, Corosync, uplink `CT 100` |
| **VNet 20** | `CORE-INFRA` | `10.10.20.0/24` | `10.10.20.1` (`CT 100 eth1`) | Proxmox SDN VXLAN (`labzone`, Tag `20`, MTU `1450`) | Internal DNS (`Technitium`), PKI (`Step-CA`), IPAM (`NetBox`), SSO (`Keycloak`), Monitoring (`mon-01`) |
| **VNet 30** | `APP-DMZ` | `10.10.30.0/24` | `10.10.30.1` (`CT 100 eth2`) | Proxmox SDN VXLAN (`labzone`, Tag `30`, MTU `1450`) | Reverse Proxy (`Traefik`), Web/App Container (`dmz-web-01`) |
| **TUNNEL** | `WIREGUARD` | `10.10.99.0/24` | `10.10.99.1` (`CT 100 wg0`) | UDP `51820` via `CT 100` (`wg-gateway`) | Akses Admin Workstation & `PC-Ops` (QDevice, Uptime Kuma, Offsite Backup `Restic SFTP`) |

## 2. Port Fisik & IPAM

### Port Fisik MikroTik Lab (`RB941-2nD` / hAP lite, RouterOS `6.49.18`)
| Port | Peran | Mode Bridge / VLAN | Keterangan |
| :--- | :--- | :--- | :--- |
| `ether1` | WAN (Uplink Kantor) | Non-bridge (`dhcp-client`) | Terhubung ke Switch Aruba → MikroTik Utama; MAC `<MIKROTIK_ETHER1_MAC>` terdaftar static lease (`<OFFICE_WAN_IP>`). |
| `ether2` | `PC-Ubuntus` / Akses Admin Lokal | Access VLAN 10 (`pvid=10` Untagged) | Koneksi kabel `PC-Ubuntus` (host DHCP `.10.94`, VM `ubuntus` `.10.15/24`) atau koneksi langsung Laptop 1 (DHCP `.51–.100`). |
| `ether3` | Node `pve-01` (Laptop 2) | Hybrid (`pvid=10` Untagged; VLAN 20/30 Tagged) | Terhubung ke `VMnet0` Bridged LAN fisik Laptop 2 (`nic0` → `vmbr0`). |
| `ether4` | Node `pve-02` (Laptop 3) | Hybrid (`pvid=10` Untagged; VLAN 20/30 Tagged) | Terhubung ke `VMnet0` Bridged LAN fisik Laptop 3 (`nic0` → `vmbr0`). |

### Inventaris IP Terpakai
| IP Address | Hostname / Perangkat | Segmen | Status | Catatan |
| :--- | :--- | :--- | :--- | :--- |
| `<OFFICE_WAN_IP>` | `MikroTik-Lab` (`ether1`) | Office LAN (WAN) | Aktif | Dipindah dari `<OFFICE_CONFLICT_IP>` karena terpakai Static ARP *IP Phone Backup* kantor. |
| `10.10.10.1` | `MikroTik-Lab` (`vlan10-mgmt`) | VLAN 10 `MGMT` | Aktif | Gateway & DHCP Server (`bridge-lab` di kolom `Tagged`; `vlan20-core` & `vlan30-dmz` `disabled=yes`). |
| `10.10.10.10` | `wg-gateway` (`CT 100`) | VLAN 10 `MGMT` | Aktif | Privileged LXC (`128 MB` RAM) di `pve-01`; `MASQUERADE` ke `eth0`, router/DHCP `dnsmasq` SDN, `node_exporter` `:9100`, & Promtail. |
| `10.10.10.11` | `pve01.lab.internal` (`pve-01`) | VLAN 10 `MGMT` | Aktif | Proxmox VE node 1 (`vmbr0`, `nic0`, `5120 MB` RAM, `zfs-data` 20 GB, `node_exporter` `:9100`). |
| `10.10.10.12` | `pve02.lab.internal` (`pve-02`) | VLAN 10 `MGMT` | Aktif | Proxmox VE node 2 (`vmbr0`, `nic0`, `5120 MB` RAM, `zfs-data` 20 GB, `node_exporter` `:9100`). |
| `10.10.10.15` | `ubuntus.lab.internal` (`ubuntus`) | VLAN 10 `MGMT` | Aktif | VM Ubuntu 22.04 LTS di `PC-Ubuntus` (host `.10.94`, `VMnet0` Bridged `ens33`, `4.7 GiB` RAM, `57 GB` LVM): **Wazuh SIEM `v4.14`** (`:443`, `:1514`, `:1515`), `node_exporter` `:9100`, Promtail. |
| `10.10.10.51–100` | DHCP Pool `dhcp_pool0` | VLAN 10 `MGMT` | Aktif | Pool DHCP untuk akses kabel VLAN 10 sementara (`ether2` / switch; sempat dipakai host `PC-Ubuntus` `.94`). |
| `10.10.20.1` | `wg-gateway` (`CT 100 eth1`) | VNet 20 `CORE-INFRA` | Aktif | Gateway & DHCP (`dnsmasq` `.51–.200`, DNS `10.10.20.10`) untuk `vnet20`. |
| `10.10.20.10` | `dns-01` (`CT 202`) | VNet 20 `CORE-INFRA` | Aktif | **Technitium DNS Server** (`pve-01`, `256 MB` RAM) — Zona `lab.internal` (`:53`, UI `:5380`). |
| `10.10.20.11` | `step-ca` (`CT 203`) | VNet 20 `CORE-INFRA` | Aktif | **Smallstep Step-CA** (`pve-01`, `256 MB` RAM) — Internal Root/Intermediate CA, ACME (`:9000`), & **SSH User CA** (`/ssh/roots`). |
| `10.10.20.12` | `netbox-01` (`CT 204`) | VNet 20 `CORE-INFRA` | Aktif | **NetBox v4.7 IPAM/DCIM** (`pve-02`, `2 vCPU`, `2048 MB` RAM / `1024 MB` Swap di `variables.tf`; `:8000` → `https://netbox.lab.internal`, OIDC SSO). |
| `10.10.20.13` | `sso-01` (`CT 205`) | VNet 20 `CORE-INFRA` | Aktif | **Keycloak 26.0 SSO/OIDC** (`pve-01`, `768 MB` RAM, `6 GB` disk; `:8080` → `https://sso.lab.internal`, client `proxmox`, `grafana`, `netbox`, `traefik`). |
| `10.10.20.14` | `mon-01` (`CT 206`) | VNet 20 `CORE-INFRA` | Aktif | **Monitoring & Logging Stack** (`pve-02`, `1536 MB` RAM, `8 GB` disk): Prometheus (`:9090`), Alertmanager (`:9093`), PVE Exporter (`:9221`), Loki (`:3100`), Grafana (`:3000` → `https://grafana.lab.internal`, OIDC SSO). |
| `10.10.20.20` | `core-app-01` (`CT 201`) | VNet 20 `CORE-INFRA` | Aktif | LXC uji Fase 2 (`pve-01`, `256 MB` RAM, Ansible hardening + `node_exporter` `:9100`). |
| `10.10.30.1` | `wg-gateway` (`CT 100 eth2`) | VNet 30 `APP-DMZ` | Aktif | Gateway & DHCP (`dnsmasq` `.51–.200`, DNS `10.10.20.10`) untuk `vnet30`. |
| `10.10.30.10` | `traefik-01` (`CT 302`) | VNet 30 `APP-DMZ` | Aktif | **Traefik v3.2.3** (`pve-01`, `512 MB` RAM/Swap) — `:80`/`:443` Step-CA ACME, `oauth2-proxy`, **Suricata `7.0.10` IPS (`NFQUEUE`)**, `wazuh-agent`. |
| `10.10.30.20` | `dmz-web-01` (`CT 301`) | VNet 30 `APP-DMZ` | Aktif | **Nginx + DMZ Demo Portal** (`pve-01`, `256 MB` RAM, `:80` → `127.0.0.1:5000`), UFW, `node_exporter`, Promtail, `wazuh-agent`. |
| `10.10.30.50` | `attacker` (`CT 303`) | VNet 30 `APP-DMZ` | Aktif | LXC uji serangan terisolasi (`pve-01`, `256 MB` RAM, Debian 12): `nmap`, `curl`, `hydra`. |
| `10.10.99.1` | `wg-gateway` (`CT 100 wg0`) | `WIREGUARD` | Aktif | Server WireGuard di `CT 100`, `ListenPort = 51820`. |
| `10.10.99.3` | `PC-Ops` (Debian 12 VM) | `WIREGUARD` | Aktif | VM di host Windows 10 `PC-Ops` (VMware 15 NAT `<PC_OPS_VMWARE_NAT_IP>`); menjalankan `corosync-qnetd` (`:5403`), **Uptime Kuma** (`:3001`), dan target repo Restic terenkripsi `/backups/restic-repo` *(menggantikan `/backups/pve-offsite/`)*. |
| `10.10.99.10` | Laptop 1 (Admin Workstation) | `WIREGUARD` | Aktif | Split-tunnel WireGuard dari Wi-Fi kantor via `<OFFICE_WAN_IP>:51820` + Windows `NRPT` `.lab.internal` → `10.10.20.10`. |

## 3. Proxmox SDN (VXLAN), Routing, & DNS

- **Status SDN:** Aktif di `pve-01` dan `pve-02` (`/etc/network/interfaces.d/sdn` tersinkron setelah di-Apply saat kedua node menyala).
- **VXLAN Zone:** `labzone` (`Peers: 10.10.10.11,10.10.10.12`, `MTU: 1450`)
  - `vnet20` (`Tag: 20`) → `CORE-INFRA` (`10.10.20.0/24`)
  - `vnet30` (`Tag: 30`) → `APP-DMZ` (`10.10.30.0/24`)
- **Static Routes di MikroTik Lab (`mikrotik/mikrotik-lab.rsc`):**
  - `10.10.20.0/24`, `10.10.30.0/24`, dan `10.10.99.0/24` → `10.10.10.10` (`CT 100`).
- **Internal DNS (`Technitium DNS` — `10.10.20.10`):**
  - Zona `lab.internal`: `pve01` → `.10.11`, `pve02` → `.10.12`, `ubuntus` → `.10.15`, `dns` → `.20.10`, `ca` → `.20.11`, serta `pve`, `traefik`, `netbox`, `sso`, `grafana`, `app`, `wazuh` → `10.10.30.10` (`Traefik` HTTPS).

## 4. Matriks Firewall & Port Layanan

| Arah / Komponen Traffic | Aksi | Keterangan |
| :--- | :--- | :--- |
| `forward` → `dst-address-list=PRIVATE_OFFICE` (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) `out-interface=ether1` | `DROP` | Di MikroTik Lab — memblokir seluruh trafik lab ke jaringan privat kantor, sambil tetap mengizinkan internet publik. |
| `forward` `connection-state=established,related` | `ACCEPT` | Di MikroTik Lab — mengizinkan trafik balasan sebelum rule `DROP`. |
| `APP-DMZ` (`10.10.30.0/24`) → `MGMT` (`10.10.10.0/24`) | `DROP` *(kecuali Traefik & 1514/1515 SIEM)* | Di `CT 100` (`PostUp wg0.conf`): aturan `ACCEPT` *least-privilege* untuk `10.10.30.20 → 10.10.10.15` (`TCP 1514, 1515` Wazuh Agent) berada di atas `iptables -I FORWARD -i eth2 ! -s 10.10.30.10 -d 10.10.10.0/24 -j DROP`. **`traefik-01` (`10.10.30.10`)** dikecualikan agar dapat mem-proxy `10.10.10.11:8006` & `10.10.10.15:443`. |
| `WAN (ether1):51820/udp` → `10.10.10.10:51820` | `DSTNAT` | Meneruskan handshake WireGuard ke `CT 100`. |
| `10.10.99.0/24` → `10.10.10.0/24` (via `CT 100`) | `MASQUERADE` | Menghindari *asymmetric routing* dari WireGuard ke node Proxmox. |
| `pve-01/pve-02` ↔ `10.10.99.3` (`TCP 5403`, `TCP 22`) | `ALLOW` | Corosync QDevice (`:5403`) dan offsite backup **Restic over SFTP** (`:22`, `/usr/local/sbin/pve-restic-backup.sh`) ke `PC-Ops`. |
| `Lab & Laptop 1` → `10.10.20.10` (`53/tcp+udp`, `5380/tcp`) | `ALLOW` | Resolusi DNS internal & Web UI Technitium DNS. |
| `Traefik (10.10.30.10)` ↔ `Step-CA (10.10.20.11)` (`9000/tcp`, `80/tcp`) | `ALLOW` | ACME directory (`:9000`) dan verifikasi `HTTP-01` challenge (`:80`). |
| `Laptop 1` → `Traefik (10.10.30.10)` (`80/443/tcp`) | `ALLOW` | Akses HTTPS ke `pve`, `traefik`, `netbox`, `sso`, `grafana`, `app`, dan `wazuh`. |
| `Traefik` → Backends (`pve-01:8006`, `ubuntus:443`, `netbox:8000`, `sso:8080`, `mon:3000`, `dmz-web:80`) | `ALLOW` | Routing internal lintas `vnet30`, `vnet20`, dan `VLAN 10`. |
| `Wazuh Agents` (`11` host/LXC) → `ubuntus (10.10.10.15)` (`1514/tcp`, `1515/tcp`) | `ALLOW` | Enrollment & telemetri terenkripsi Wazuh Agent (termasuk `eve.json` Suricata dari `traefik-01`) ke Manager (`ubuntus`). |
| `ubuntus (10.10.10.15)` → `api.telegram.org` (`443/tcp`) | `ALLOW` | Integrasi Wazuh `custom-telegram` (`level >= 6`, grup `suricata,attack,web,authentication_failures,sshd`) → Bot `ProxMon`. |
| `pve-01`, `mon-01`, `netbox-01`, `traefik-01` → `sso.lab.internal` (`10.10.30.10:443`) | `ALLOW` | Pertukaran token OIDC Proxmox, Grafana, NetBox, & `oauth2-proxy` (`ForwardAuth`) ↔ Keycloak (mempercayai `root_ca.crt`). |
| `Prometheus (10.10.20.14)` → Targets (`9100/tcp`, `9221/tcp`, `9093/tcp`) | `ALLOW` | Scraping `node_exporter` (12 host termasuk `ubuntus`), `pve-exporter`, dan pengiriman alert via `Alertmanager`. |
| `Promtail (12 Host)` → `Loki (10.10.20.14:3100/tcp)` | `ALLOW` | Push terpusat log `systemd-journal`, `traefik`, dan `nginx` dari 8 LXC, `CT 100`, `pve-01`, `pve-02`, dan `ubuntus`. |
| `Uptime Kuma (10.10.99.3:3001)` → Lab (`8006`, `443`) & Telegram API | `ALLOW` | Monitoring out-of-band dan notifikasi bot `ProxMon`. |

## 5. Catatan Teknis Implementasi
- **WireGuard di `CT 100`:** RouterOS v6 (`6.49.18`) pada MikroTik hAP lite belum mendukung WireGuard native, sehingga WireGuard Gateway dijalankan di Privileged LXC `100` (`10.10.10.10`, 128 MB RAM) pada `pve-01` dengan `dstnat` UDP `51820` di MikroTik dan `MASQUERADE` di `CT 100`.
- **Hybrid Port & Proxmox SDN VXLAN:** Driver NIC Windows 11 + VMware Bridged membuang tag VLAN 802.1Q. Manajemen Proxmox memakai **VLAN 10 Untagged (`pvid=10`)** di `ether3` dan `ether4` (`nic0` → `vmbr0`), sedangkan segmen workload (`vnet20` & `vnet30`) memakai **Proxmox SDN VXLAN** dengan router `CT 100`.
- **DNS Container & Split-DNS Windows 11:** Container Terraform mendapat `dns { servers = ["10.10.20.10"] }` dari `terraform/main.tf`. Pada Laptop 1, Windows **NRPT** mengarahkan `.lab.internal` ke `10.10.20.10` tanpa memengaruhi DNS kantor.
- **UFW Hardening:** Playbook `ansible/site.yml` (`base_hardening` / `base-hardening.yml`) diterapkan ke 8 LXC dan `ansible/security-host.yml` ke `ubuntus` dengan `base_hardening_host_service_ports` (`:3100` di `mon-01` untuk Loki, `:80` di `dmz-web-01` untuk Nginx, serta `:443`, `:1514`, `:1515` di `ubuntus` untuk Wazuh SIEM).

## 6. Diagram Topologi

### Topologi 1 — Physical, Office LAN & Virtualization Architecture
![Topology 1 - Physical, Office LAN & Virtualization](./topology-physical.png)

### Topologi 2 — Logical Lab Architecture (Nodes, SDN, LXC & WireGuard)
![Topology 2 - Logical Lab Architecture](./topology-logical.png)

```mermaid
flowchart TB
  Office["Office LAN & Internet (<OFFICE_LAN_SUBNET>)"]
  Admin["Laptop 1 Admin Workstation (Terraform, Ansible, WSL2)"]
  PCOps["PC-Ops Debian 12 VM (QDevice Vote #3, Uptime Kuma, Restic Offsite)"]
  MT["MikroTik hAP lite (WAN + NAT + Block Lab to Office)"]

  Office <-->|"WAN ether1 (Lab->Office DROP)"| MT
  Admin -.->|"WireGuard 10.10.99.10 (UDP 51820)"| CT100
  PCOps -.->|"WireGuard 10.10.99.3 (QDevice :5403 + Restic SFTP :22)"| CT100

  subgraph Cluster["Proxmox VE Cluster (pve-cluster) - ZFS Replication + SDN VXLAN"]
    subgraph PVE1["pve-01 (10.10.10.11)"]
      CT100["CT 100 wg-gateway & SDN Router (10.10.10.10 / .20.1 / .30.1)"]
      DNS["dns-01 Technitium DNS (10.10.20.10)"]
      CA["step-ca Internal PKI (10.10.20.11)"]
      SSO["sso-01 Keycloak OIDC (10.10.20.13)"]
      CoreApp["core-app-01 (10.10.20.20)"]
      Traefik["traefik-01 + Suricata IPS (10.10.30.10)"]
      DMZ["dmz-web-01 Nginx + DMZ Portal (10.10.30.20 - Blocked to MGMT)"]
      Attacker["CT 303 attacker (10.10.30.50)"]
    end

    subgraph PVE2["pve-02 (10.10.10.12)"]
      NetBox["netbox-01 IPAM/DCIM (10.10.20.12)"]
      Mon["mon-01 Prometheus/Grafana/Loki/Alertmanager (10.10.20.14)"]
    end
  end

  MT -->|"VLAN 10 MGMT (ether3/4)"| PVE1
  MT -->|"VLAN 10 MGMT (ether3/4)"| PVE2
  MT -->|"VLAN 10 MGMT (ether2, 10.10.10.15)"| SIEM["ubuntus - Wazuh SIEM v4.14 (PC-Ubuntus)"]
  PVE1 <-->|"ZFS Replication & Corosync"| PVE2
  CT100 --- DNS & CA & SSO & CoreApp & NetBox & Mon
  CT100 --- Traefik & DMZ & Attacker
```
