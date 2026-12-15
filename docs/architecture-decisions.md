# Architecture Decision Records (ADR)

Catatan keputusan teknis utama di lab ini: kendala yang dihadapi, opsi yang dipertimbangkan, dan konsekuensinya. Detail kronologis tersedia di [docs/progress/](./progress/README.md).

---

## ADR-01: Nested Virtualization (VMware Workstation) vs Bare-Metal / SSD Eksternal

- **Tanggal:** `2026-11-13` | **Status:** `Accepted`
- **Konteks:** Laptop 2 (`pve-01`) dan Laptop 3 (`pve-02`) adalah laptop kantor ber-OS Windows 11 (RAM 8 GB) yang sewaktu-waktu dipakai kembali oleh user, sehingga OS tidak boleh dihapus dan tidak tersedia SSD eksternal.
- **Keputusan:** Menjalankan Proxmox VE di atas **VMware Workstation** dengan alokasi `3584 MB` RAM, `2 vCPU`, `50 GB` disk, dan `VMnet0` Bridged ke adapter LAN fisik.
- **Alternatif Ditolak:** Instalasi bare-metal dengan memformat SSD (melanggar kebijakan perangkat kantor), VirtualBox, dan boot dari SSD eksternal (perangkat tidak tersedia).
- **Konsekuensi:** RAM efektif per node awalnya terbatas (~3.5 GB), sehingga ZFS ARC dibatasi (`zfs_arc_max = 1 GB`) dan workload diarahkan ke container ringan. Pada `2026-11-27`, RAM VM `pve-01` dan `pve-02` ditingkatkan menjadi **`5120 MB` (`5 GB`)** saat laptop host tidak menjalankan aplikasi lain untuk memberi ruang bagi upgrade observability & security (Level 2–3).

---

## ADR-02: Non-VT-x & LXC-First Workload vs Nested KVM Virtual Machine

- **Tanggal:** `2026-11-17` | **Status:** `Accepted`
- **Konteks:** VM `pve-01` gagal start ketika opsi *Virtualize Intel VT-x/EPT* diaktifkan karena VT-x dikunci oleh *Memory Integrity (Core Isolation) / Hyper-V* Windows 11 kantor.
- **Keputusan:** Menonaktifkan *Virtualize Intel VT-x/EPT* di VMware dan menjalankan seluruh workload Fase 2–4 menggunakan **LXC Container** (bukan VM KVM). Direktori `packer/` dipertahankan sebagai referensi opsional untuk host yang mendukung VT-x.
- **Alternatif Ditolak:** Mematikan *Memory Integrity* Windows 11 atau mengubah pengaturan BIOS laptop kantor.
- **Konsekuensi:** Tidak dapat menjalankan VM KVM dengan akselerasi hardware di dalam Proxmox; keuntungannya, overhead memori LXC jauh lebih kecil dan provisioning Terraform/Ansible berlangsung cepat.

---

## ADR-03: MikroTik Hybrid Port (`pvid=10`) + Proxmox SDN (VXLAN) vs Full 802.1Q Trunk

- **Tanggal:** `2026-11-17` s.d. `2026-11-19` | **Status:** `Accepted` *(Implemented)*
- **Konteks:**
  1. Pada mode Bridged VMware di Windows 11, driver LAN Windows membuang (*strip*) tag VLAN 802.1Q, sehingga interface `vmbr0.10` (`pve-01`) dan LXC di VLAN 20 gagal terkoneksi meski `Priority & VLAN` sudah aktif.
  2. Interface fisik VMware di Proxmox terdeteksi sebagai `nic0` (bukan `ens33`).
  3. Saat Apply SDN pertama dilakukan ketika `pve-02` mati, `vnet20` belum terbentuk di `pve-02` (`bridge 'vnet20' does not exist`).
- **Keputusan:**
  - Port `ether3` dan `ether4` di MikroTik Lab diset sebagai **Hybrid Port** dengan **VLAN 10 Untagged (`pvid=10`)** untuk manajemen node (`vmbr0` pada `nic0`).
  - Segmen workload **VLAN 20 & VLAN 30** dipindahkan ke **Proxmox SDN (VXLAN)** (`labzone`, peers `10.10.10.11,10.10.10.12`, `MTU 1450`, `vnet20`, `vnet30`) dengan `CT 100` sebagai router/DHCP (`dnsmasq`) dan static route dari MikroTik Lab (`vlan20-core` & `vlan30-dmz` di MikroTik `disabled=yes`).
  - Setiap perubahan SDN wajib di-**Apply** saat seluruh node (`pve-01` & `pve-02`) online.
- **Alternatif Ditolak:** Tetap memakai 802.1Q trunking melalui driver NIC Windows 11 / VMware Bridged.
- **Konsekuensi:** Trafik VXLAN dibungkus UDP antar node di `VLAN 10`, sehingga tidak terpengaruh *VLAN tag stripping* Windows. Karena routing `vnet30` tidak lagi melewati interface VLAN MikroTik, firewall isolasi DMZ→MGMT diterapkan di `CT 100`.

---

## ADR-04: WireGuard Gateway di Privileged LXC `100` + `MASQUERADE` vs Native RouterOS / Unprivileged LXC

- **Tanggal:** `2026-11-18` s.d. `2026-11-20` | **Status:** `Accepted` *(Dengan Catatan Quorum)*
- **Konteks:**
  1. MikroTik Lab yang tersedia adalah **hAP lite (`RB941-2nD`, RouterOS `6.49.18`)** yang belum mendukung WireGuard native.
  2. LXC Unprivileged di Proxmox 9 memblokir perubahan `net.ipv4.ip_forward = 1` (`sysctl: permission denied` / `startup failed`).
  3. Setelah handshake WireGuard berhasil, akses dari tunnel (`10.10.99.x`) ke `pve-01` (`10.10.10.11`) terhambat *asymmetric routing*.
  4. Karena `pve-01` menjangkau QDevice (`10.10.99.3`) melalui `CT 100`, muncul ketergantungan melingkar (*circular dependency*) saat `pve-01` cold-boot sendirian tanpa `pve-02` (Corosync mempertahankan minimum expected votes `2` selama QDevice terdaftar di `corosync.conf`).
- **Keputusan:** Menjalankan WireGuard Gateway di **Privileged LXC `100` (`wg-gateway`, `10.10.10.10`, 128 MB RAM)** pada `pve-01` (`Start at boot: Yes`), dengan 1 rule `dstnat` UDP `51820` di MikroTik hAP lite dan `PostUp/PostDown iptables MASQUERADE` di `wg0.conf`.
- **Alternatif Ditolak:** Mengganti router ke RB450Gx4 (membutuhkan registrasi ulang MAC Address ke jaringan kantor), memakai L2TP v6, atau memasang WireGuard langsung di host OS `pve-01` (dicatat sebagai opsi perbaikan jika nanti `pve-01` perlu cold-boot tanpa `pve-02`).
- **Konsekuensi:** WireGuard dan routing SDN terpusat di `CT 100`, namun `CT 100` menjadi *single point of failure* sementara jika `pve-01` mati total atau cold-boot sendirian.

---

## ADR-05: VM Debian 12 (`PC-Ops`) di VMware 15 vs WSL2 + Docker Desktop

- **Tanggal:** `2026-11-18` s.d. `2026-11-19` | **Status:** `Accepted` *(Implemented)*
- **Konteks:** Host workstation Lenovo untuk `PC-Ops` menjalankan **Windows 10 versi 1803 (Build 17134)** yang belum mendukung WSL2 (`VirtualMachinePlatform`) maupun Docker Desktop modern, serta aktivasi WSL1 mewajibkan restart host.
- **Keputusan:** Menginstall **VMware Workstation 15** di host Windows 10 `PC-Ops`, mengaktifkan **`Intel(R) Virtualization Technology`** di BIOS Lenovo, dan menjalankan 1 VM **Debian 12 (`PC-Ops`)** untuk menyatukan WireGuard (`10.10.99.3/32`, `PersistentKeepalive = 25`), `corosync-qnetd` (QDevice Vote #3), Uptime Kuma, dan target offsite backup.
- **Alternatif Ditolak:** WSL2 di Windows 10 1803 (tidak kompatibel), Debian 32-bit tanpa VT-x (terbatas untuk Docker modern), dan *portproxy* Windows.
- **Konsekuensi:** Seluruh layanan out-of-band berjalan native di Debian 12 (`bookworm`) tanpa bergantung pada fitur Windows 10 versi lama.

---

## ADR-06: Virtual Disk ZFS Tambahan (`zfs-data`, 20 GB) vs `local-lvm` (`ext4/LVM-Thin`)

- **Tanggal:** `2026-11-18` | **Status:** `Accepted` *(Implemented)*
- **Konteks:** Node `pve-01` dan `pve-02` terinstall memakai filesystem default `ext4 / LVM-Thin` (`local-lvm`), sehingga Storage Replication gagal dengan error `missing replicate feature on volume 'local-lvm:...'`.
- **Keputusan:** Menambahkan virtual disk SCSI baru **20 GB** di VMware pada kedua node dan membuat ZFS pool bernama sama (**`zfs-data`**, Single Disk) tanpa menginstall ulang Proxmox.
- **Alternatif Ditolak:** Reinstall `pve-01` dan `pve-02` dari ISO, atau memakai migrasi *full-copy* tanpa jadwal replikasi.
- **Konsekuensi:** Replikasi terjadwal (`*/5`) berjalan normal dan migrasi incremental LXC antar node berlangsung dalam hitungan detik; seluruh container Terraform diarahkan ke `datastore_id = "zfs-data"`.

---

## ADR-07: Dedicated Internal DNS (`Technitium DNS` di `CT 202`) vs `dnsmasq` di `CT 100`

- **Tanggal:** `2026-11-20` | **Status:** `Accepted` *(Implemented)*
- **Konteks:** Opsi awal untuk domain `*.lab.internal` adalah menggabungkan DNS internal ke `dnsmasq` pada `CT 100` agar hemat RAM. Namun kapasitas RAM host masih cukup untuk memisahkan layanan DNS dari router/VPN (*separation of concerns*).
- **Keputusan:** Men-deploy **Technitium DNS Server** di container terpisah **`dns-01` (`CT 202`, `10.10.20.10/24`, `256 MB` RAM)** via Terraform, lalu mengarahkan DHCP `CT 100` (`dnsmasq`), container Terraform (`dns { servers = ["10.10.20.10"] }`), dan profil WireGuard Laptop 1 ke `10.10.20.10`.
- **Alternatif Ditolak:** Menggabungkan Authoritative DNS internal ke `CT 100 (wg-gateway)`.
- **Konsekuensi:** Fungsi router/VPN dan DNS terpisah jelas, pengelolaan record DNS lebih mudah melalui UI web tersendiri, dan restart DNS tidak memutus tunnel WireGuard atau routing SDN.

---

## ADR-08: Private PKI (`Step-CA` ACME) + `Traefik` Reverse Proxy + Windows `NRPT` Split-DNS

- **Tanggal:** `2026-11-20` s.d. `2026-11-21` | **Status:** `Accepted` *(Implemented)*
- **Konteks:**
  1. Dashboard internal (`pve`, `traefik`, `netbox`, `sso`, `grafana`) perlu diakses lewat HTTPS valid tanpa warning *Not Secure* maupun port manual.
  2. WireGuard Laptop 1 memakai *split-tunnel* (`AllowedIPs` hanya `10.10.x.x`) sehingga Windows 11 tetap memprioritaskan DNS Wi-Fi kantor. Sementara itu, `CT 203 (step-ca)` sempat memakai DNS host (`8.8.8.8`) sehingga gagal me-resolve `pve.lab.internal` saat *ACME HTTP-01 challenge*.
- **Keputusan:**
  - Men-deploy **Smallstep `step-ca`** (`CT 203`, `10.10.20.11:9000`, dari APT repo resmi Smallstep) dengan **ACME Provisioner** dan masa berlaku sertifikat 24 jam (*auto-renew*).
  - Men-deploy **Traefik v3.2.3** (`CT 302`, `10.10.30.10`) sebagai reverse proxy HTTPS (`:80` redirect ke `:443`).
  - Memasang `root_ca.crt` ke *Trusted Root Certification Authorities* Windows Laptop 1 dan ke trust store `traefik-01`.
  - Menerapkan **Windows `NRPT`** (`Add-DnsClientNrptRule -Namespace ".lab.internal" -NameServers "10.10.20.10"`) di Admin Workstation dan menambahkan blok `dns { servers = ["10.10.20.10"] }` di `terraform/main.tf`.
- **Alternatif Ditolak:** Self-signed certificate manual per layanan, atau memaksa full-tunnel WireGuard (mengganggu akses LAN kantor di Laptop 1).
- **Konsekuensi:** Semua dashboard internal mendapat sertifikat HTTPS valid yang diperbarui otomatis tanpa mengganggu DNS/trafik kantor di Laptop 1.

---

## ADR-09: `Keycloak 26` OIDC Tanpa OTP/MFA di Homelab & `UID 1000` Storage Ownership

- **Tanggal:** `2026-11-23` | **Status:** `Accepted` *(Implemented)*
- **Konteks:**
  1. Fase 3 membutuhkan Identity Provider OIDC untuk login terpusat ke Proxmox VE.
  2. Saat deploy `quay.io/keycloak/keycloak:26.0`, container gagal start (`ARJUNA012225`) karena bind mount `/opt/keycloak/data` dimiliki `root`, sementara container berjalan sebagai non-root `UID 1000`.
  3. Untuk efisiensi pemakaian lab, user meminta login tanpa kode OTP. Di sisi Proxmox OIDC, integrasi membutuhkan `preferred_username`, trust `root_ca.crt`, dan pemberian Role ACL setelah `Autocreate Users`.
- **Keputusan:** Men-deploy **Keycloak 26.0** di `sso-01` (`CT 205`, `10.10.20.13`, `768 MB` RAM) dengan kepemilikan volume `1000:1000`, menonaktifkan `Configure OTP` di level user dan realm (`lab`), lalu menghubungkannya ke Proxmox Realm `keycloak` (`preferred_username`) dengan `dodi@keycloak` sebagai `Administrator`.
- **Alternatif Ditolak:** Mewajibkan OTP pada setiap sesi login lab, atau memakai akun lokal terpisah di tiap layanan.
- **Konsekuensi:** Login Proxmox terpusat melalui `https://sso.lab.internal`, dan OTP/MFA tetap dapat diaktifkan kembali kapan saja di level Realm bila diperlukan.

---

## ADR-10: Pemisahan Observability (`Prometheus/Grafana` + `Uptime Kuma`) & Backup 3-2-1 (`vzdump` + `rsync`)

- **Tanggal:** `2026-11-23` | **Status:** `Accepted` *(Implemented & Verified)*
- **Konteks:**
  1. Diperlukan pemantauan metrik sistem internal sekaligus deteksi eksternal jika seluruh cluster mati.
  2. Menjalankan Proxmox Backup Server (PBS) terpisah di node ber-RAM `3.5 GB` akan membebani memori, sementara `PC-Ops` sudah terhubung via WireGuard dengan kapasitas storage VM 30 GB.
- **Keputusan:**
  - Memisahkan monitoring menjadi 2 lapisan: **internal (white-box)** di `mon-01` (`CT 206` pada `pve-02`: `Prometheus`, `Alertmanager`, `pve-exporter`, `Grafana`) dan **out-of-band (black-box)** di `PC-Ops` (`Uptime Kuma` di luar cluster), keduanya terhubung ke Bot Telegram `ProxMon`.
  - Menerapkan Backup 3-2-1 memakai **ZFS live (`zfs-data`) + `vzdump` lokal (`Keep Last: 2`, ZSTD) + `rsync -avP` over SSH via WireGuard** ke `PC-Ops:/backups/pve-offsite/` (jadwal `15:00` WIB).
- **Alternatif Ditolak:** Menaruh seluruh monitoring di dalam cluster (tidak bisa mengirim alert jika cluster mati total), atau memaksa instalasi server PBS penuh di node 3.5 GB RAM.
- **Konsekuensi:** Jika seluruh cluster Proxmox mati, Uptime Kuma di `PC-Ops` tetap mengirim alert Telegram. Pada revisi Level 1 (`2026-11-26` s.d. `2026-11-30`), `ansible/infra-coverage.yml` memperluas sinkronisasi `rsync` ke kedua node (`pve-01` & `pve-02`) ke `/backups/pve-offsite/<node>/`, namun jadwal harian otomatis dinonaktifkan (*on-demand* dengan `Keep Last: 1` dan `offsite_cron_enabled: false`) guna menghemat ruang disk lokal VM (`25 GB`) dan `PC-Ops` (~`5.7 GB` total untuk 1 salinan penuh).

---

## ADR-11: Pengecualian Traefik (`! -s 10.10.30.10`) pada Isolasi Zero-Trust DMZ→MGMT & Sinkronisasi Waktu `chrony`

- **Tanggal:** `2026-11-24` | **Status:** `Accepted` *(Implemented & Verified)*
- **Konteks:**
  1. Saat pengujian *Zero-Trust* Step 4.4, `dmz-web-01` (`10.10.30.20`, `vnet30`) masih bisa menghubungi `10.10.10.11:8006` karena routing `vnet30` → `vmbr0` melewati `CT 100` (bukan MikroTik). Namun `traefik-01` (`10.10.30.10`) juga berada di `vnet30` (`eth2`) dan perlu mengakses `10.10.10.11:8006` untuk mem-proxy `https://pve.lab.internal`.
  2. Jam sistem `pve-01` yang tertinggal saat VM dinyalakan kembali membuat `apt update` di `CT 100` ditolak (`Release file is not valid yet`) dan perpanjangan sertifikat 24 jam (`step-ca` ↔ `traefik-01`) gagal. Proxmox memakai **`chrony`**, bukan `systemd-timesyncd`.
- **Keputusan:**
  - Memasang blokir `iptables` persisten di `CT 100` (`/etc/wireguard/wg0.conf` `PostUp`) dengan pengecualian untuk Reverse Proxy:
    `iptables -I FORWARD -i eth2 ! -s 10.10.30.10 -d 10.10.10.0/24 -j DROP`.
  - Menyinkronkan waktu node Proxmox via **`chrony`** (`chronyc makestep`) sebelum menerbitkan ulang sertifikat ACME di `CT 302`.
- **Alternatif Ditolak:** Memblokir seluruh subnet `eth2 -> 10.10.10.0/24` tanpa pengecualian (memutus `https://pve.lab.internal`), atau memindahkan Traefik keluar dari `vnet30`.
- **Konsekuensi:** Workload DMZ (`dmz-web-01`) terblokir menuju LAN kantor (`<OFFICE_LAN_SUBNET>`) maupun Proxmox MGMT (`10.10.10.0/24`), sementara Reverse Proxy (`traefik-01`) tetap beroperasi normal.

---

## ADR-12: Pemisahan Ansible Day-0 Bootstrap vs Day-2 Idempotency & CI/CD Quality Gate

- **Tanggal:** `2026-11-26` | **Status:** `Accepted` *(Implemented)*
- **Konteks:**
  1. `terraform/main.tf` sebelumnya menghasilkan `ansible/inventory.ini` dengan `ansible_user=root`, sementara `ansible/base-hardening.yml` menonaktifkan `PermitRootLogin` dan membuat user `sysadmin`. Akibatnya, eksekusi ulang Ansible (`ansible -m ping` / re-run hardening) gagal dengan `Permission denied`.
  2. Validasi Terraform, Ansible, YAML, Prometheus rules, dan pemindaian secret sebelumnya hanya dijalankan manual di lokal tanpa gate otomatis di GitHub.
- **Keputusan:**
  - Mengubah output `ansible/inventory.ini` di `terraform/main.tf` agar default memakai `ansible_user=sysadmin` melalui `[lab_containers:vars]`, serta memisahkan `output "container_ips"` ke `terraform/outputs.tf`.
  - Memisahkan alur Ansible menjadi **Day-0 (`ansible/bootstrap.yml`)** yang melakukan override `ansible_user: root` untuk menyiapkan akun `sysadmin` + `sudo` + SSH key pada LXC baru, dan **Day-2 (`ansible/site.yml` → `base-hardening.yml`)** yang idempoten memakai `sysadmin` + `become: true` sebelum mematikan `PermitRootLogin`.
  - Menambahkan GitHub Actions workflow `.github/workflows/ci.yml` yang menjalankan `terraform fmt/validate`, `tflint`, `ansible-lint`, `ansible-playbook --syntax-check`, `yamllint`, `docker compose config`, `promtool`, dan `gitleaks` pada setiap `push`/`pull_request` ke `main`.
- **Alternatif Ditolak:** Membiarkan `PermitRootLogin yes` demi kenyamanan Ansible (menurunkan postur keamanan), atau menyimpan dua file inventory terpisah untuk host yang sama (rawan *drift*).
- **Konsekuensi:** Provisioning container baru cukup menjalankan urutan `terraform apply` → `ansible-playbook bootstrap.yml` → `ansible-playbook site.yml`, dan seluruh eksekusi Day-2 selanjutnya berjalan idempoten dengan `sysadmin`; setiap perubahan kode otomatis tervalidasi oleh CI/CD sebelum atau saat masuk branch `main`.

---

## ADR-13: Centralized Logging (`Grafana Loki` + `Promtail` `journald`) & Workaround TLS 1.3 OpenSSL 3.5 Debian 13

- **Tanggal:** `2026-11-30` s.d. `2026-12-01` | **Status:** `Accepted` *(Implemented & Verified)*
- **Konteks:**
  1. Observability lab baru mencakup metrik (`Prometheus`) dan availability (`Uptime Kuma`), belum memiliki agregasi log terpusat.
  2. Container LXC Debian 12 minimal tidak memasang `rsyslog`, sehingga `/var/log/auth.log` dan `/var/log/ufw.log` tidak tersedia; seluruh log SSH/sudo/systemd masuk ke **`systemd-journald`**.
  3. Saat men-deploy Promtail ke `pve-01` & `pve-02` (**Debian 13 `trixie`**, OpenSSL 3.5), koneksi HTTPS ke `apt.grafana.com` dan `deb.debian.org` gagal timeout (`_ssl.c:1012: The handshake operation timed out`) karena key-share *post-quantum* `X25519MLKEM768` memperbesar TLS 1.3 `ClientHello` menjadi **`1570 bytes`** (> MTU `1500` byte) dan ter-drop di jalur WAN kantor.
  4. Paket `.deb` resmi `promtail` membuat user `promtail` dengan grup utama `nogroup` (bukan grup `promtail`).
- **Keputusan:**
  - Menjalankan **Grafana Loki `3.3.2`** (`mon-01`, RAM dinaikkan ke `1536 MB`, port `3100/tcp`, TSDB `v13`, retensi `168h` / `7 hari`) dengan data source `http://loki:3100` di Grafana.
  - Menggunakan **Promtail** (~32 MB RAM di LXC, aman untuk `CT 100` 128 MB) via `ansible/logging.yml` yang membaca **`systemd-journal`** (dengan user `promtail` di grup `systemd-journal` & `adm`, `group: root`), **Traefik JSON access log** (`/var/log/traefik/access.log` + logrotate harian), dan **Nginx DMZ demo app** (`https://app.lab.internal`).
  - Mengatasi timeout HTTPS Debian 13+ di `ansible/logging.yml` dengan membatasi kurva TLS default di `/etc/ssl/openssl.cnf` (`Groups = P-256:X25519:P-384`) agar `ClientHello` berada di bawah MTU 1500 byte.
- **Alternatif Ditolak:** Menginstall `rsyslog` di semua container hanya untuk menghasilkan `/var/log/auth.log` (menambah overhead & duplikasi storage), atau mengecilkan MTU `vmbr0` di bawah `1500` (berisiko mengganggu VXLAN `MTU 1450` dan traffic LAN).
- **Konsekuensi:** Seluruh **11 host** (`8 LXC`, `CT 100`, `pve-01`, `pve-02`) mengirim log ke Loki secara real-time untuk query LogQL di Grafana Explore (`traefik`, `nginx`, `sshd`, `sudo`), serta `apt`/HTTPS pada node Proxmox Debian 13 kembali lancar.

---

## ADR-14: End-to-End Keycloak OIDC/`ForwardAuth` SSO & Step-CA Ephemeral SSH Certificates

- **Tanggal:** `2026-12-01` s.d. `2026-12-02` | **Status:** `Accepted` *(Implemented & Verified)*
- **Konteks:**
  1. Sebelumnya Keycloak (`CT 205 sso-01`) baru terhubung ke Proxmox VE, sementara Grafana (`mon-01`), NetBox (`netbox-01`), dan Traefik Dashboard (`traefik-01`) masih memakai login lokal terpisah atau belum dilindungi autentikasi sama sekali.
  2. NetBox `v4.7` (`social_core` `OpenIdConnectAuth`) secara default tidak memetakan role superuser/staff tanpa step pipeline tambahan, dan `social_core.utils.module_member` mewajibkan string *dotted-path* (`netbox_configuration_extra.set_keycloak_roles` sesuai loader `configuration.docker.py`).
  3. `oauth2-proxy v7.15.6` ketika diberi `ALLOWED_GROUPS` otomatis meminta scope `groups` yang tidak didukung Keycloak (menyebabkan `403 invalid_scope`) serta menolak redirect kembali tanpa `WHITELIST_DOMAINS`.
  4. Seluruh container masih mengandalkan SSH static key (`~/.ssh/id_lab`), belum mendukung sertifikat SSH jangka pendek.
- **Keputusan:**
  - **Grafana & NetBox OIDC:** Menghubungkan Grafana (`GF_AUTH_GENERIC_OAUTH_*` + mount `root_ca.crt` + role `grafana-admin`) dan NetBox (`OpenIdConnectAuth` + `ca-bundle.crt` gabungan + `netbox_configuration_extra.set_keycloak_roles` + role `netbox-admin`) ke Keycloak Realm `lab` dengan mapper `realm-roles` (`roles`).
  - **Traefik Dashboard `ForwardAuth`:** Menjalankan binary `oauth2-proxy v7.15.6` (~8 MB RSS) di `127.0.0.1:4180` pada `traefik-01` dengan `OAUTH2_PROXY_SCOPE="openid email profile roles"`, `OAUTH2_PROXY_WHITELIST_DOMAINS=traefik.lab.internal`, dan `OAUTH2_PROXY_ALLOWED_GROUPS=traefik-admin` di balik router `traefik-oauth2` + middleware `keycloak-auth`.
  - **Step-CA SSH User Certificates:** Mengaktifkan SSH User/Host CA pada `step-ca` (`CT 203`, durasi default `8h`, diuji dengan `12h` cert) dan men-deploy `/etc/ssh/ssh_user_ca.pub` + `TrustedUserCAKeys` ke seluruh 8 LXC via `ansible/ssh-ca.yml`, sambil mempertahankan `~/.ssh/id_lab` di `authorized_keys` untuk kebutuhan otomasi Ansible dan akses darurat.
- **Alternatif Ditolak:** Menghapus `authorized_keys` (`id_lab`) sepenuhnya di homelab (berisiko memutus eksekusi Ansible otomatis saat sertifikat kedaluwarsa), atau menaruh `oauth2-proxy` di container terpisah pada `sso-01` (menambah hop VXLAN dan tekanan RAM pada `CT 205` `768 MB`).
- **Konsekuensi:** Seluruh web control plane lab (`pve`, `grafana`, `netbox`, `traefik`) kini menggunakan satu pintu autentikasi Keycloak SSO dengan kontrol role terpusat, dan akses SSH mendukung autentikasi sertifikat sementara Step-CA tanpa perlu menyebar public key baru ke setiap host.

---

## ADR-15: NetBox v4.7 sebagai Dynamic Inventory SSOT, Modularisasi 3 Role Ansible, & Pola Vault Gitignored
- **Status:** Diterima
- **Konteks:** Pada Level 2 Step 2.3, inventaris host tidak lagi ideal hanya mengandalkan `ansible/inventory.ini` statis hasil output Terraform karena perangkat fisik (`pve-01`, `pve-02`) dan `CT 100 (wg-gateway)` berada di luar pengelolaan LXC Terraform, serta playbook Day-2 (`base-hardening.yml`, `logging.yml`, `ssh-ca.yml`) sebelumnya menyimpan task dan handler terpisah di root `ansible/` tanpa struktur role modular.
- **Keputusan:**
  1. Menjadikan **NetBox v4.7** sebagai *Single Source of Truth* (SSOT) melalui script idempoten [`ansible/scripts/seed_netbox.py`](../ansible/scripts/seed_netbox.py) (11 host: 2 device fisik Proxmox + 9 VM/LXC beserta IP, cluster, role, dan tag) dan plugin `netbox.netbox.nb_inventory` pada [`ansible/netbox_inventory.yml`](../ansible/netbox_inventory.yml) menggunakan API token **v1** (`Authorization: Token ...`) serta `ca_path: ../root_ca.crt`.
  2. Memetakan `ansible_user` dinamis pada `compose` dengan mengekstrak `slug` dari objek tag NetBox (`tags | default([]) | map(attribute='slug') | list`) dan menargetkan grup `tags_lxc-managed` (mempertahankan tanda hubung bawaan slug tag NetBox di Ansible).
  3. Memodularisasi konfigurasi Day-2 ke dalam 3 role pada `ansible/roles/` (`base_hardening`, `promtail`, `ssh_ca`) yang dipanggil serempak oleh [`ansible/site.yml`](../ansible/site.yml), dengan wrapper playbook masing-masing tetap dipertahankan untuk eksekusi granular.
  4. Menyediakan template terenkripsi [`ansible/group_vars/all/vault.yml.example`](../ansible/group_vars/all/vault.yml.example) dan playbook [`ansible/netbox-seed.yml`](../ansible/netbox-seed.yml), sedangkan file aktif `ansible/group_vars/all/vault.yml` serta `.vault_pass` di-gitignore.
- **Alternatif Ditolak:** Mengandalkan token v2 NetBox (belum kompatibel langsung dengan otentikasi default plugin `nb_inventory`), memakai filter string langsung `('lxc-managed' in tags)` tanpa `map(attribute='slug')` (selalu bernilai false karena `tags` berupa list dict), atau meng-commit file `vault.yml` terenkripsi ke Git (membuat `ansible-playbook --syntax-check` di GitHub Actions CI gagal tanpa vault password).
- **Konsekuensi:** Operator tetap dapat memakai `inventory.ini` statis maupun `netbox_inventory.yml` secara bergantian pada [`ansible/site.yml`](../ansible/site.yml) (`-e target_hosts=tags_lxc-managed --ask-vault-pass`), struktur Ansible menjadi standar produksi sesuai `ansible-lint`, dan GitHub Actions CI tetap hijau tanpa membocorkan rahasia.

---

## ADR-16: Backup Offsite Terenkripsi & Terdeduplikasi via Restic (SFTP) ke `PC-Ops` + Grafana Metrics
- **Status:** Diterima
- **Konteks:** Sinkronisasi offsite sebelumnya (`pve-offsite-sync.sh` berbasis `rsync`) menyimpan arsip `.tar.zst` tanpa enkripsi di `PC-Ops:/backups/pve-offsite/`, belum mem-backup konfigurasi cluster (`/etc/pve`, `/etc/network`, `/etc/ssh`), dan tidak memiliki retensi atau visibilitas status di Prometheus/Grafana. Sementara itu, hasil inspeksi langsung menunjukkan `PC-Ops` (`10.10.99.3`) berjalan dengan total RAM **`~928 MB`** (`/dev/shm` `464M`), disk `19 GB` (`7.3 GB` tersedia sebelum migrasi), serta memegang layanan kritis **`corosync-qnetd`** dan Docker **Uptime Kuma**.
- **Keputusan:**
  1. Memilih **Restic (`sftp:root@10.10.99.3:/backups/restic-repo`)** daripada memasang **Proxmox Backup Server (PBS)** di `PC-Ops`, karena Restic tidak membutuhkan daemon tambahan (`0 MB` RAM idle di `PC-Ops`) dan memanfaatkan jalur SSH/SFTP (`/root/.ssh/id_backup`) yang sudah aktif.
  2. Membangun role modular [`ansible/roles/restic_backup`](../ansible/roles/restic_backup/) + playbook [`ansible/backup.yml`](../ansible/backup.yml) dengan seluruh variabel memakai prefix `restic_backup_`, menyimpan passphrase repo lewat Ansible Vault (`vault_restic_password` → `/etc/restic/password` `0600`), menyediakan wrapper CLI `/usr/local/sbin/pve-restic`, serta kebijakan retensi per host (`keep-last: 3`, `keep-daily: 7`, `keep-weekly: 4`, mode cron *on-demand* by default).
  3. Mengintegrasikan observability melalui `node_exporter` textfile collector (`/var/lib/prometheus/node-exporter/restic_backup.prom` dengan permission `0644`), alert `ResticBackupFailed` di [`compose/monitoring/alert-rules.yml`](../compose/monitoring/alert-rules.yml), dan dashboard Grafana ter-provision [`compose/monitoring/grafana/dashboards/restic-backup.json`](../compose/monitoring/grafana/dashboards/restic-backup.json).
- **Alternatif Ditolak:** Meng-install **Proxmox Backup Server** di `PC-Ops` (berisiko menghabiskan RAM `~928 MB` sehingga mengancam kestabilan `corosync-qnetd` quorum cluster serta sempit di disk `19 GB`), atau meneruskan `rsync` polos tanpa enkripsi client-side.
- **Konsekuensi:** Seluruh backup cluster config & `vzdump` kini terenkripsi AES-256 + Poly1305, terdeduplikasi di 1 repo bersama (`5.7 GB` terenkripsi dari `pve-01` & `pve-02`), serta terpantau langsung di Grafana dan Alertmanager; operator wajib menyimpan salinan `vault_restic_password` di luar cluster agar restore darurat selalu dapat dilakukan.

---

## ADR-17: Dedicated Wazuh SIEM `v4.14` di `PC-Ubuntus` (`VLAN 10`) & Pengecualian DMZ *Least-Privilege* (`1514,1515/tcp`)
- **Status:** Diterima
- **Konteks:** Pada Level 3 (tema **Enterprise Security**), cluster `pve-01`/`pve-02` (`5 GB` RAM/node) dan `PC-Ops` (`~928 MB` RAM) tidak cukup lapang untuk menjalankan stack Wazuh SIEM lengkap (`Manager + OpenSearch Indexer + Dashboard`). Setelah disiapkan host baru **`PC-Ubuntus`** (`VMware Workstation` di `VLAN 10 MGMT`, VM Ubuntu 22.04 LTS `ubuntus`, `4.7 GiB` RAM, `57 GB` LVM), dibutuhkan penempatan IP, integrasi IaC tanpa merusak role `promtail`, ekspos HTTPS tepercaya, serta jalur agent DMZ tanpa melemahkan blokir Zero-Trust.
- **Keputusan:**
  1. Menempatkan `ubuntus` pada static IP **`10.10.10.15/24`** (di luar DHCP pool MikroTik `.51–100`) dengan VMware Bridged (`VMnet0`) sehingga dapat berkomunikasi langsung di `VLAN 10` dan dijangkau `Traefik` (`CT 302`) tanpa tunnel WireGuard tambahan.
  2. Mendaftarkan `ubuntus` ke [`ansible/scripts/seed_netbox.py`](../ansible/scripts/seed_netbox.py) (host ke-12, Device VMware, role `sec-siem`, tag `siem-host`), menambahkan [`ansible/security-host.yml`](../ansible/security-host.yml), memperketat guard role `promtail` menjadi `ansible_facts['distribution'] == 'Debian'` (agar Ubuntu `22.04` dengan `os_family == 'Debian'` tidak terkena workaround OpenSSL 3.5 Debian 13), serta mengekspos **`https://wazuh.lab.internal`** di belakang Traefik Step-CA (`insecure-transport`).
  3. Menambahkan aturan *least-privilege* pada `CT 100` (`/etc/wireguard/wg0.conf` `PostUp`/`PostDown`) di atas rule `DROP` sehingga `dmz-web-01` (`10.10.30.20`) hanya diizinkan menghubungi `10.10.10.15` pada **TCP port `1514` & `1515`**, sementara akses DMZ ke `pve-01:8006`, SSH `.15:22`, dan dashboard `.15:443` tetap `DROP`.
  4. Menyimpan role [`ansible/roles/wazuh_agent`](../ansible/roles/wazuh_agent/) + [`ansible/wazuh-agent.yml`](../ansible/wazuh-agent.yml) sebagai referensi IaC, sedangkan instalasi & enrollment agent dieksekusi manual lewat wizard **Deploy new agent** di Wazuh Dashboard untuk **`pve-01`**, **`pve-02`**, **`traefik-01`**, dan **`dmz-web-01`**.
- **Alternatif Ditolak:** Menjalankan Wazuh Manager di dalam cluster Proxmox `5 GB` atau `PC-Ops` (berisiko OOM), memakai VMware NAT pada `PC-Ubuntus` (mempersulit komunikasi agent `1514/1515`), atau mengecualikan seluruh subnet/IP `dmz-web-01` dari aturan `DROP` di `CT 100` (melanggar prinsip *least privilege*).
- **Konsekuensi:** Wazuh SIEM `v4.14` berjalan stabil di luar cluster dengan 4 endpoint utama aktif (`pve-01`, `pve-02`, `traefik-01`, `dmz-web-01`), diakses aman lewat `https://wazuh.lab.internal`, dan siap menerima log serangan WAF/IPS pada Step 3.3.

---

## ADR-18: Suricata `7.0.10` IPS (`NFQUEUE`) di `traefik-01`, `CT 303 (attacker)` Terisolasi, & Alert Wazuh ke Telegram `ProxMon`
- **Status:** Diterima
- **Konteks:** Pada Step 3.3, dibutuhkan komponen IPS jaringan untuk mencegat serangan aplikasi/scan di zona DMZ (`APP-DMZ`), portal target yang dapat mendemokan SQLi/XSS/LFI tanpa membebani RAM `256 MB` `dmz-web-01`, host penguji terpisah agar IP admin (`10.10.99.10`) tidak ikut ter-ban saat uji serangan, serta notifikasi insiden ke Telegram.
- **Keputusan:**
  1. Memasang **Suricata `7.0.10`** dari `bookworm-backports` pada `CT 302 (traefik-01)` setelah upgrade RAM/Swap ke **`512 MB`/`512 MB`** (disinkronkan ke [`terraform/variables.tf`](../terraform/variables.tf)), menggunakan `profile: low`, `EXTERNAL_NET: "any"` (agar sumber `10.10.30.50` terdeteksi), `fail-open: yes`, dan ruleset terfokus `/etc/suricata/rules/local.rules` (`sid:1000001–1000007`) alih-alih memuat seluruh ruleset ET Open.
  2. Menjalankan Suricata dalam mode **IPS `NFQUEUE` (`-q 0`)** melalui drop-in systemd (`suricata.service.d/override.conf`) dengan `--queue-bypass`: antrean `INPUT` memfilter sumber `10.10.30.50` (koneksi SSH admin tidak terganggu) dan antrean `OUTPUT` mencegat trafik HTTP plaintext dari `traefik-01` → `10.10.30.20:80` pasca-terminasi TLS, lalu meneruskan `/var/log/suricata/eve.json` ke **Wazuh Agent** (`0475-suricata_rules.xml`).
  3. Men-deploy aplikasi demo ringan Python3 + SQLite in-memory (`/opt/dmz-demo/app.py`, `127.0.0.1:5000`) di `dmz-web-01`, membuat `CT 303 (attacker)` (`10.10.30.50`) di `vnet30` lewat Proxmox Web UI, dan menambahkan integrasi `<integration>` (`custom-telegram` dengan filter `level >= 6` serta grup `suricata,attack,web,authentication_failures,sshd`) pada `ubuntus` menuju Bot Telegram **`ProxMon`**.
- **Alternatif Ditolak:** Memuat seluruh ruleset `ET/open` ke `CT 302` (`512 MB` RAM tidak cukup, berisiko OOM), memasang DVWA penuh di `dmz-web-01` (`256 MB` RAM tidak memadai untuk Apache/PHP/MariaDB), atau melakukan uji serangan dari IP admin `10.10.99.10`.
- **Konsekuensi:** Payload SQLi/XSS/LFI/scanner ke `https://app.lab.internal` dicegat sebelum menyentuh `dmz-web-01`, alert muncul di Wazuh MITRE ATT&CK dan Telegram `ProxMon` tanpa memblokir akses manajemen admin; uji OWASP Top 10 saat ini mencakup A01, A03, A05, A06, A07, dan A09, sedangkan A02/A10 serta audit `auditd`/`Lynis`/`Trivy` masuk ke Step 3.4.
