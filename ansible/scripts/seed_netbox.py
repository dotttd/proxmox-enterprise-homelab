#!/usr/bin/env python3
"""Idempotent NetBox seeding script for proxmox-enterprise-homelab (12 hosts).

Populates Site, Cluster, Roles, Platforms, Tags, 3 Devices (pve-01/02 + ubuntus),
9 LXC Virtual Machines (CT 100 + 8 Terraform LXC), interfaces, and Primary IPv4s.

Usage:
  export NETBOX_API="https://netbox.lab.internal"
  export NETBOX_TOKEN="<your_netbox_v1_token>"
  python3 ansible/scripts/seed_netbox.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import requests

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CA_BUNDLE = REPO_ROOT / "root_ca.crt"

DEVICES = [
    {
        "name": "pve-01",
        "role": "hypervisor",
        "platform": "debian-13-pve9",
        "ip_cidr": "10.10.10.11/24",
        "dns_name": "pve01.lab.internal",
        "iface": "vmbr0",
        "description": "Proxmox VE 9.2 Node 1 (Laptop 2, 5120 MB RAM, ZFS zfs-data)",
        "tags": ["prometheus-target", "promtail-agent"],
    },
    {
        "name": "pve-02",
        "role": "hypervisor",
        "device_type": "pve-vmware-node",
        "cluster": "pve-cluster",
        "platform": "debian-13-pve9",
        "ip_cidr": "10.10.10.12/24",
        "dns_name": "pve02.lab.internal",
        "iface": "vmbr0",
        "description": "Proxmox VE 9.2 Node 2 (Laptop 3, 5120 MB RAM, ZFS zfs-data)",
        "tags": ["prometheus-target", "promtail-agent"],
    },
    {
        "name": "ubuntus",
        "role": "sec-siem",
        "device_type": "vmware-workstation-vm",
        "cluster": None,
        "platform": "ubuntu-2204",
        "ip_cidr": "10.10.10.15/24",
        "dns_name": "wazuh.lab.internal",
        "iface": "ens33",
        "description": "PC-Ubuntus Dedicated Security & Wazuh SIEM Host (Ubuntu 22.04 LTS, 5 GB RAM, 58 GB Disk)",
        "tags": ["siem-host", "prometheus-target", "promtail-agent"],
    },
]

VIRTUAL_MACHINES = [
    {
        "name": "wg-gateway",
        "device": "pve-01",
        "role": "gateway",
        "platform": "debian-12",
        "vcpus": 1,
        "memory": 128,
        "disk": 4000,
        "ip_cidr": "10.10.10.10/24",
        "dns_name": "wg-gateway.lab.internal",
        "description": "CT 100 Privileged LXC - WireGuard VPN, SDN Router, dnsmasq, Zero-Trust iptables",
        "tags": ["prometheus-target", "promtail-agent"],
    },
    {
        "name": "core-app-01",
        "device": "pve-01",
        "role": "core-infra",
        "platform": "debian-12",
        "vcpus": 1,
        "memory": 256,
        "disk": 4000,
        "ip_cidr": "10.10.20.20/24",
        "dns_name": "core-app-01.lab.internal",
        "description": "CT 201 LXC - Core Workload & Hardening Test",
        "tags": ["lxc-managed", "prometheus-target", "promtail-agent"],
    },
    {
        "name": "dns-01",
        "device": "pve-01",
        "role": "core-infra",
        "platform": "debian-12",
        "vcpus": 1,
        "memory": 256,
        "disk": 4000,
        "ip_cidr": "10.10.20.10/24",
        "dns_name": "dns.lab.internal",
        "description": "CT 202 LXC - Technitium Authoritative Internal DNS (lab.internal)",
        "tags": ["lxc-managed", "prometheus-target", "promtail-agent"],
    },
    {
        "name": "step-ca",
        "device": "pve-01",
        "role": "core-infra",
        "platform": "debian-12",
        "vcpus": 1,
        "memory": 256,
        "disk": 4000,
        "ip_cidr": "10.10.20.11/24",
        "dns_name": "ca.lab.internal",
        "description": "CT 203 LXC - Smallstep Step-CA Internal PKI, ACME & SSH User CA",
        "tags": ["lxc-managed", "prometheus-target", "promtail-agent"],
    },
    {
        "name": "netbox-01",
        "device": "pve-02",
        "role": "core-infra",
        "platform": "debian-12",
        "vcpus": 2,
        "memory": 2048,
        "disk": 8000,
        "ip_cidr": "10.10.20.12/24",
        "dns_name": "netbox.lab.internal",
        "description": "CT 204 LXC - NetBox v4.7 IPAM/DCIM (SSOT) + Keycloak OIDC",
        "tags": ["lxc-managed", "prometheus-target", "promtail-agent"],
    },
    {
        "name": "sso-01",
        "device": "pve-01",
        "role": "core-infra",
        "platform": "debian-12",
        "vcpus": 1,
        "memory": 768,
        "disk": 6000,
        "ip_cidr": "10.10.20.13/24",
        "dns_name": "sso.lab.internal",
        "description": "CT 205 LXC - Keycloak 26.0 Identity Provider (Realm lab)",
        "tags": ["lxc-managed", "prometheus-target", "promtail-agent"],
    },
    {
        "name": "mon-01",
        "device": "pve-02",
        "role": "core-infra",
        "platform": "debian-12",
        "vcpus": 1,
        "memory": 1536,
        "disk": 8000,
        "ip_cidr": "10.10.20.14/24",
        "dns_name": "grafana.lab.internal",
        "description": "CT 206 LXC - Prometheus, Grafana (OIDC), Alertmanager, PVE Exporter & Loki",
        "tags": ["lxc-managed", "prometheus-target", "promtail-agent"],
    },
    {
        "name": "dmz-web-01",
        "device": "pve-01",
        "role": "app-dmz",
        "platform": "debian-12",
        "vcpus": 1,
        "memory": 256,
        "disk": 4000,
        "ip_cidr": "10.10.30.20/24",
        "dns_name": "app.lab.internal",
        "description": "CT 301 LXC - Isolated DMZ Nginx Demo App (VNet 30)",
        "tags": ["lxc-managed", "prometheus-target", "promtail-agent"],
    },
    {
        "name": "traefik-01",
        "device": "pve-01",
        "role": "app-dmz",
        "platform": "debian-12",
        "vcpus": 1,
        "memory": 256,
        "disk": 4000,
        "ip_cidr": "10.10.30.10/24",
        "dns_name": "traefik.lab.internal",
        "description": "CT 302 LXC - Traefik v3.2.3 HTTPS Proxy + oauth2-proxy ForwardAuth",
        "tags": ["lxc-managed", "prometheus-target", "promtail-agent"],
    },
]


class NetBoxClient:
    """Thin idempotent REST API wrapper for NetBox v4."""

    def __init__(self, base_url: str, token: str, verify: str | bool) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.verify = verify
        self.session.headers.update(
            {
                "Authorization": f"Token {token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}/api/{path.lstrip('/')}"
        resp = self.session.request(method, url, timeout=15, **kwargs)
        if not resp.ok:
            raise RuntimeError(f"{method} {url} -> {resp.status_code}: {resp.text}")
        return resp.json() if resp.text else {}

    def ensure(self, path: str, lookup: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Get existing object by lookup params or create it; patch fields if needed."""
        data = self._request("GET", path, params=lookup)
        results = data.get("results", [])
        if results:
            obj = results[0]
            obj_id = obj["id"]
            if self._needs_patch(obj, payload):
                obj = self._request("PATCH", f"{path.rstrip('/')}/{obj_id}/", json=payload)
                print(f"  [UPDATED] {path} -> {lookup}")
            else:
                print(f"  [EXISTS]  {path} -> {lookup}")
            return obj
        created = self._request("POST", path, json=payload)
        print(f"  [CREATED] {path} -> {lookup}")
        return created

    @staticmethod
    def _needs_patch(current: dict[str, Any], desired: dict[str, Any]) -> bool:
        for key, val in desired.items():
            cur_val = current.get(key)
            if isinstance(cur_val, dict) and "id" in cur_val and isinstance(val, int):
                if cur_val["id"] != val:
                    return True
            elif isinstance(cur_val, dict) and "value" in cur_val and isinstance(val, str):
                if cur_val["value"] != val:
                    return True
            elif key == "tags" and isinstance(cur_val, list):
                cur_slugs = sorted(t["slug"] for t in cur_val if isinstance(t, dict))
                des_slugs = sorted(t["slug"] for t in val if isinstance(t, dict))
                if cur_slugs != des_slugs:
                    return True
            elif cur_val != val:
                return True
        return False


def main() -> int:
    api_url = os.environ.get("NETBOX_API", "https://netbox.lab.internal")
    token = os.environ.get("NETBOX_TOKEN", "").strip()
    if not token:
        print("ERROR: Set NETBOX_TOKEN env var to your NetBox v1 API token.", file=sys.stderr)
        return 1

    ca_bundle = os.environ.get("NETBOX_CA_BUNDLE")
    if ca_bundle:
        verify: str | bool = ca_bundle
    elif DEFAULT_CA_BUNDLE.is_file():
        verify = str(DEFAULT_CA_BUNDLE)
    else:
        verify = True

    nb = NetBoxClient(api_url, token, verify)
    print(f"Seeding NetBox SSOT inventory at {api_url} ...")

    site = nb.ensure(
        "dcim/sites/",
        {"slug": "homelab-id"},
        {"name": "Homelab ID", "slug": "homelab-id", "status": "active"},
    )
    mfg = nb.ensure(
        "dcim/manufacturers/",
        {"slug": "proxmox"},
        {"name": "Proxmox", "slug": "proxmox"},
    )
    mfg_vmware = nb.ensure(
        "dcim/manufacturers/",
        {"slug": "vmware"},
        {"name": "VMware", "slug": "vmware"},
    )
    device_types = {
        "pve-vmware-node": nb.ensure(
            "dcim/device-types/",
            {"slug": "pve-vmware-node"},
            {"manufacturer": mfg["id"], "model": "PVE VMware Node", "slug": "pve-vmware-node"},
        ),
        "vmware-workstation-vm": nb.ensure(
            "dcim/device-types/",
            {"slug": "vmware-workstation-vm"},
            {"manufacturer": mfg_vmware["id"], "model": "VMware Workstation VM", "slug": "vmware-workstation-vm"},
        ),
    }

    roles = {
        "hypervisor": nb.ensure(
            "dcim/device-roles/",
            {"slug": "hypervisor"},
            {"name": "hypervisor", "slug": "hypervisor", "color": "2196f3", "vm_role": False},
        ),
        "gateway": nb.ensure(
            "dcim/device-roles/",
            {"slug": "gateway"},
            {"name": "gateway", "slug": "gateway", "color": "ff9800", "vm_role": True},
        ),
        "core-infra": nb.ensure(
            "dcim/device-roles/",
            {"slug": "core-infra"},
            {"name": "core-infra", "slug": "core-infra", "color": "4caf50", "vm_role": True},
        ),
        "app-dmz": nb.ensure(
            "dcim/device-roles/",
            {"slug": "app-dmz"},
            {"name": "app-dmz", "slug": "app-dmz", "color": "f44336", "vm_role": True},
        ),
        "sec-siem": nb.ensure(
            "dcim/device-roles/",
            {"slug": "sec-siem"},
            {"name": "sec-siem", "slug": "sec-siem", "color": "e91e63", "vm_role": False},
        ),
    }

    platforms = {
        "debian-13-pve9": nb.ensure(
            "dcim/platforms/",
            {"slug": "debian-13-pve9"},
            {"name": "Debian 13 (Proxmox VE 9)", "slug": "debian-13-pve9"},
        ),
        "debian-12": nb.ensure(
            "dcim/platforms/",
            {"slug": "debian-12"},
            {"name": "Debian 12 (Bookworm)", "slug": "debian-12"},
        ),
        "ubuntu-2204": nb.ensure(
            "dcim/platforms/",
            {"slug": "ubuntu-2204"},
            {"name": "Ubuntu 22.04 LTS", "slug": "ubuntu-2204"},
        ),
    }

    tag_defs = [
        ("lxc-managed", "009688"),
        ("siem-host", "e91e63"),
        ("prometheus-target", "9c27b0"),
        ("promtail-agent", "3f51b5"),
    ]
    for slug, color in tag_defs:
        nb.ensure("extras/tags/", {"slug": slug}, {"name": slug, "slug": slug, "color": color})

    cluster_type = nb.ensure(
        "virtualization/cluster-types/",
        {"slug": "proxmox-ve"},
        {"name": "Proxmox VE", "slug": "proxmox-ve"},
    )
    cluster = nb.ensure(
        "virtualization/clusters/",
        {"name": "pve-cluster"},
        {"name": "pve-cluster", "type": cluster_type["id"], "site": site["id"], "status": "active"},
    )

    device_ids: dict[str, int] = {}
    for dev in DEVICES:
        payload: dict[str, Any] = {
            "name": dev["name"],
            "role": roles[dev["role"]]["id"],
            "device_type": device_types[dev.get("device_type", "pve-vmware-node")]["id"],
            "site": site["id"],
            "platform": platforms[dev["platform"]]["id"],
            "status": "active",
            "description": dev["description"],
            "tags": [{"slug": t} for t in dev["tags"]],
        }
        if dev.get("cluster", "pve-cluster") is not None:
            payload["cluster"] = cluster["id"]
        obj = nb.ensure("dcim/devices/", {"name": dev["name"]}, payload)
        device_ids[dev["name"]] = obj["id"]
        iface = nb.ensure(
            "dcim/interfaces/",
            {"device_id": obj["id"], "name": dev["iface"]},
            {"device": obj["id"], "name": dev["iface"], "type": "virtual"},
        )
        ip_obj = nb.ensure(
            "ipam/ip-addresses/",
            {"address": dev["ip_cidr"]},
            {
                "address": dev["ip_cidr"],
                "status": "active",
                "assigned_object_type": "dcim.interface",
                "assigned_object_id": iface["id"],
                "dns_name": dev["dns_name"],
            },
        )
        nb.ensure("dcim/devices/", {"id": obj["id"]}, {"primary_ip4": ip_obj["id"]})

    for vm in VIRTUAL_MACHINES:
        obj = nb.ensure(
            "virtualization/virtual-machines/",
            {"name": vm["name"]},
            {
                "name": vm["name"],
                "site": site["id"],
                "cluster": cluster["id"],
                "device": device_ids[vm["device"]],
                "role": roles[vm["role"]]["id"],
                "platform": platforms[vm["platform"]]["id"],
                "status": "active",
                "vcpus": vm["vcpus"],
                "memory": vm["memory"],
                "disk": vm["disk"],
                "description": vm["description"],
                "tags": [{"slug": t} for t in vm["tags"]],
            },
        )
        iface = nb.ensure(
            "virtualization/interfaces/",
            {"virtual_machine_id": obj["id"], "name": "eth0"},
            {"virtual_machine": obj["id"], "name": "eth0"},
        )
        ip_obj = nb.ensure(
            "ipam/ip-addresses/",
            {"address": vm["ip_cidr"]},
            {
                "address": vm["ip_cidr"],
                "status": "active",
                "assigned_object_type": "virtualization.vminterface",
                "assigned_object_id": iface["id"],
                "dns_name": vm["dns_name"],
            },
        )
        nb.ensure("virtualization/virtual-machines/", {"id": obj["id"]}, {"primary_ip4": ip_obj["id"]})

    print("NetBox SSOT seeding complete (3 Devices + 9 Virtual Machines = 12 hosts).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
