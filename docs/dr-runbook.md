# Disaster Recovery (DR) Runbook

Prosedur pemulihan layanan, hasil uji RTO/RPO, dan pengecekan keamanan untuk cluster Proxmox VE lab.

## 1. Hasil Uji Terukur (2026-11-24)

| Skenario | Kondisi Uji | Hasil Terukur |
| :--- | :--- | :--- |
| **HA Failover** | `pve-02` dimatikan paksa saat `CT 101` aktif; `PC-Ops` menjaga quorum (`2/3`) | `CT 101` otomatis menyala di `pve-01` (**RTO ~2 menit / ~120 detik**, **RPO 5 menit** sesuai jadwal ZFS Replication `*/5`) |
| **Backup & Restore** | `CT 101` dihentikan, dihapus, lalu di-restore dari arsip `.tar.zst` (`vzdump`) ke `zfs-data` | Container pulih dan menyala normal (**RPO 24 jam** untuk backup harian & `rsync` offsite jam `15:00` WIB ke `PC-Ops`) |
| **Zero-Trust DMZ** | Uji koneksi dari `dmz-web-01` (`10.10.30.20`) ke `<OFFICE_GW>` dan `10.10.10.11:8006` | LAN kantor: `100% packet loss` (diblokir MikroTik); MGMT Proxmox: `Connection timed out` (diblokir `iptables` `CT 100`) |

---

## 2. Prosedur Penanganan Node Down & Quorum

1. Cek status cluster dan suara quorum dari node yang masih hidup (`pve-01`):
   ```bash
   pvecm status
   ```
   Pastikan `Quorate: Yes` (`Total votes: 2/3` dengan `Qdevice` `PC-Ops` aktif).
2. Pantau status failover di Web UI **Datacenter → HA** atau via CLI `ha-manager status`. Container yang terdaftar di HA dan memiliki replikasi ZFS (`zfs-data`) akan otomatis pindah ke node sehat.
3. **Batasan operasional `CT 100 (wg-gateway)`:**
   - Jangan me-restart atau mematikan `CT 100` saat `pve-02` sedang mati, karena koneksi `pve-01` ke QDevice (`10.10.99.3`) melewati `CT 100`. Jika `CT 100` ikut mati, quorum turun ke `1/3` dan `/etc/pve` menjadi *read-only*.
   - Saat *cold-boot* seluruh lab dari kondisi mati, nyalakan `pve-01` dan `pve-02` bersamaan agar quorum (`2/3`) terpenuhi dan `CT 100` dapat menyala otomatis.

---

## 3. Prosedur Restore Container (`vzdump` & Offsite `PC-Ops`)

### A. Restore dari Storage Lokal Proxmox
1. Buka Web UI Proxmox → node target → `local` → **Backups**.
2. Pilih arsip `.tar.zst` terbaru, klik **Restore**, lalu arahkan **Storage** ke `zfs-data`.
3. Nyalakan container dan cek konektivitas jaringan (`vnet20`/`vnet30`).

### B. Ambil Arsip dari Offsite `PC-Ops` (Jika Storage Lokal Rusak)
Skrip `/usr/local/sbin/pve-offsite-sync.sh` (dikelola lewat `ansible/infra-coverage.yml`) menyinkronkan backup dari `pve-01` dan `pve-02` ke direktori terpisah `/backups/pve-offsite/<node>/` di `PC-Ops` (`10.10.99.3`) agar arsip antar node tidak saling menimpa. Untuk efisiensi disk lab, jadwal `vzdump` & cron harian diatur *on-demand* (`Keep Last: 1`) sehingga backup dijalankan manual (*Run now* + `/usr/local/sbin/pve-offsite-sync.sh`) sebelum perubahan besar.
1. Cek ketersediaan arsip di `PC-Ops` (`10.10.99.3`):
   ```bash
   ssh -i /root/.ssh/id_backup root@10.10.99.3 "ls -lh /backups/pve-offsite/ /backups/pve-offsite/pve-01/ /backups/pve-offsite/pve-02/"
   ```
2. Salin arsip yang dibutuhkan kembali ke `/var/lib/vz/dump/` di node target (`pve-01` atau `pve-02`):
   ```bash
   rsync -avP -e "ssh -i /root/.ssh/id_backup" root@10.10.99.3:/backups/pve-offsite/<node>/<nama-file>.tar.zst /var/lib/vz/dump/
   ```
3. Jalankan restore ke `zfs-data` via Web UI atau `pct restore <CTID> /var/lib/vz/dump/<nama-file>.tar.zst --storage zfs-data`.

---

## 4. Pemulihan Sinkronisasi Jam (`chrony`) & Sertifikat ACME

Jika VM Proxmox baru dinyalakan kembali dan jam sistem tertinggal (menyebabkan error `apt` *Release file is not valid yet* atau sertifikat 24 jam `*.lab.internal` ditolak):
1. Paksa sinkronisasi waktu di `pve-01` dan `pve-02`:
   ```bash
   systemctl restart chrony && chronyc makestep
   ```
2. Jika Traefik belum memperbarui sertifikat dari `step-ca`, reset `acme.json` di `CT 302 (traefik-01)` lalu restart layanan:
   ```bash
   truncate -s 0 /etc/traefik/acme.json && chmod 600 /etc/traefik/acme.json
   systemctl restart traefik
   ```

---

## 5. Verifikasi Ulang Isolasi Zero-Trust DMZ

Dari `dmz-web-01` (`10.10.30.20`), pastikan kedua pengujian ini gagal terhubung:
```bash
sudo ping -c 2 <OFFICE_GW>
curl -Ik --connect-timeout 3 https://10.10.10.11:8006
```
Pastikan rule di `CT 100` (`/etc/wireguard/wg0.conf` `PostUp`) tetap aktif dengan pengecualian `traefik-01` (`10.10.30.10`):
```bash
iptables -L FORWARD -v -n | grep 10.10.10.0/24
```
