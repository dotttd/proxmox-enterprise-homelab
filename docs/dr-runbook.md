# Disaster Recovery (DR) Runbook

Prosedur pemulihan layanan, hasil uji RTO/RPO, dan pengecekan keamanan untuk cluster Proxmox VE lab.

## 1. Hasil Uji Terukur (2026-11-24 s.d. 2026-12-15)

| Skenario | Kondisi Uji | Hasil Terukur |
| :--- | :--- | :--- |
| **HA Failover** | `pve-02` dimatikan paksa saat `CT 101` aktif; `PC-Ops` menjaga quorum (`2/3`) | `CT 101` otomatis menyala di `pve-01` (**RTO ~2 menit / ~120 detik**, **RPO 5 menit** sesuai jadwal ZFS Replication `*/5`) |
| **Backup & Restore (`vzdump`)** | `CT 101` dihentikan, dihapus, lalu di-restore dari arsip `.tar.zst` (`vzdump`) ke `zfs-data` | Container pulih dan menyala normal (**RPO 24 jam** untuk backup harian ke `PC-Ops`) |
| **Encrypted Offsite Backup (`Restic`)** | Backup terenkripsi AES-256 + deduplikasi dari `pve-01` & `pve-02` (`/etc/pve`, `/etc/network`, `/etc/ssh`, `/var/lib/vz/dump`) ke `PC-Ops:/backups/restic-repo` (`2026-12-03`) | Repo terenkripsi `5.7 GB` tersimpan di `PC-Ops`, snapshot kedua node tercatat di `pve-restic snapshots`, metrik & alert aktif di Grafana/Prometheus |
| **Zero-Trust DMZ & Least-Privilege SIEM** | Uji koneksi dari `dmz-web-01` (`10.10.30.20`) ke `<OFFICE_GW>`, `10.10.10.11:8006`, serta `10.10.10.15` (`443`, `1514`, `1515`) | LAN kantor: `100% packet loss` (MikroTik); `:8006` & `:443` `DROP` (`CT 100`); hanya `10.10.10.15:1514,1515` (Wazuh Agent) dan `traefik-01` yang diizinkan |
| **Edge IPS & SOC Alerting (`Suricata + Wazuh`)** | 4 skenario serangan (`nmap`, SQLi/XSS/LFI/`sqlmap`, `hydra`, lateral check) dari `CT 303` (`10.10.30.50`) ke `https://app.lab.internal` (`2026-12-14`–`2026-12-15`) | Request normal `200 OK`; payload serangan web diblokir **Suricata `7.0.10` `NFQUEUE`**; terpetakan di **Wazuh MITRE ATT&CK** (`11` active agents) & alert `custom-telegram` masuk real-time ke Bot `ProxMon` |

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

### B. Pulihkan Arsip dari Repository Restic Terenkripsi di `PC-Ops` (Jika Storage Lokal Rusak)
Backup offsite terenkripsi & terdeduplikasi dikelola oleh role [`restic_backup`](../ansible/roles/restic_backup/) (`ansible/backup.yml`) ke repository bersama `sftp:root@10.10.99.3:/backups/restic-repo` di `PC-Ops` (`/etc/pve`, `/etc/network`, `/etc/ssh`, `/usr/local/sbin`, dan `/var/lib/vz/dump`). **Simpan salinan `vault_restic_password` di luar cluster**, karena data Restic tidak dapat didekripsi tanpa passphrase tersebut.
1. Cek daftar snapshot dan integritas repository dari `pve-01` atau `pve-02` memakai wrapper `/usr/local/sbin/pve-restic`:
   ```bash
   pve-restic snapshots
   pve-restic check --read-data-subset=10%
   ```
2. Pulihkan arsip `.tar.zst` atau file config yang dibutuhkan dari snapshot tertentu (misalnya ke `/tmp/restore-stage`):
   ```bash
   pve-restic restore <snapshot_id_atau_latest> --target /tmp/restore-stage --include /var/lib/vz/dump
   ls -lh /tmp/restore-stage/var/lib/vz/dump/
   ```
3. Salin file `.tar.zst` hasil dekripsi ke `/var/lib/vz/dump/`, lalu restore ke `zfs-data` via Web UI atau `pct restore <CTID> /var/lib/vz/dump/<nama-file>.tar.zst --storage zfs-data` (setelah selesai, hapus `/tmp/restore-stage`).

*(Catatan: jalur lama `/usr/local/sbin/pve-offsite-sync.sh` berbasis `rsync` ke `/backups/pve-offsite/<node>/` telah digantikan oleh `/usr/local/sbin/pve-restic-backup.sh` terenkripsi.)*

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

## 5. Verifikasi Ulang Isolasi Zero-Trust DMZ & Least-Privilege SIEM

Dari `dmz-web-01` (`10.10.30.20`), pastikan akses ke LAN kantor, Proxmox MGMT, dan Wazuh Dashboard gagal terhubung, sementara port Wazuh Agent (`1514`/`1515`) tetap terbuka:
```bash
sudo ping -c 2 <OFFICE_GW>
curl -Ik --connect-timeout 3 https://10.10.10.11:8006
curl -Ik --connect-timeout 3 https://10.10.10.15:443
nc -zv -w 3 10.10.10.15 1514 1515
```
Pastikan urutan rule di `CT 100` (`/etc/wireguard/wg0.conf` `PostUp`) menempatkan `ACCEPT` `10.10.30.20 → 10.10.10.15` (`1514,1515/tcp`) di atas rule `DROP` (dengan pengecualian `traefik-01` `10.10.30.10`):
```bash
iptables -L FORWARD -v -n | grep -E "10.10.10.0/24|10.10.10.15"
```
