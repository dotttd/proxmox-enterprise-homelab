variable "proxmox_endpoint" {
  description = "URL API Proxmox VE"
  type        = string
  default     = "https://10.10.10.11:8006/"
}

variable "proxmox_api_token" {
  description = "API Token Proxmox format: user@realm!tokenid=secret"
  type        = string
  sensitive   = true
}

variable "ssh_public_key_path" {
  description = "Path ke file public key SSH untuk akses ke LXC"
  type        = string
  default     = "~/.ssh/id_lab.pub"
}

variable "ansible_user" {
  description = "User SSH default untuk operasional Day-2 Ansible setelah bootstrap"
  type        = string
  default     = "sysadmin"
}

variable "ansible_ssh_private_key_file" {
  description = "Path ke private key SSH untuk koneksi Ansible"
  type        = string
  default     = "~/.ssh/id_lab"
}

variable "template_file_id" {
  description = "ID template LXC di storage local Proxmox"
  type        = string
}

variable "containers" {
  description = "Daftar LXC Container yang akan dibuat oleh Terraform"
  type = map(object({
    vm_id        = number
    node         = string
    bridge       = string
    ip_cidr      = string
    gateway      = string
    cores        = number
    memory       = number
    swap         = optional(number, 256)
    disk_gb      = number
    unprivileged = optional(bool, true)
  }))
  default = {
    "core-app-01" = {
      vm_id   = 201
      node    = "pve-01"
      bridge  = "vnet20"
      ip_cidr = "10.10.20.20/24"
      gateway = "10.10.20.1"
      cores   = 1
      memory  = 256
      disk_gb = 4
    }
    "dns-01" = {
      vm_id   = 202
      node    = "pve-01"
      bridge  = "vnet20"
      ip_cidr = "10.10.20.10/24"
      gateway = "10.10.20.1"
      cores   = 1
      memory  = 256
      disk_gb = 4
    }
    "step-ca" = {
      vm_id   = 203
      node    = "pve-01"
      bridge  = "vnet20"
      ip_cidr = "10.10.20.11/24"
      gateway = "10.10.20.1"
      cores   = 1
      memory  = 256
      disk_gb = 4
    }
    "netbox-01" = {
      vm_id   = 204
      node    = "pve-02"
      bridge  = "vnet20"
      ip_cidr = "10.10.20.12/24"
      gateway = "10.10.20.1"
      cores   = 2
      memory  = 2048
      swap    = 1024
      disk_gb = 8
    }
    "sso-01" = {
      vm_id   = 205
      node    = "pve-01"
      bridge  = "vnet20"
      ip_cidr = "10.10.20.13/24"
      gateway = "10.10.20.1"
      cores   = 1
      memory  = 768
      disk_gb = 6
    }
    "mon-01" = {
      vm_id   = 206
      node    = "pve-02"
      bridge  = "vnet20"
      ip_cidr = "10.10.20.14/24"
      gateway = "10.10.20.1"
      cores   = 1
      memory  = 1536
      disk_gb = 8
    }
    "dmz-web-01" = {
      vm_id   = 301
      node    = "pve-01"
      bridge  = "vnet30"
      ip_cidr = "10.10.30.20/24"
      gateway = "10.10.30.1"
      cores   = 1
      memory  = 512
      swap    = 512
      disk_gb = 4
    }
    "traefik-01" = {
      vm_id   = 302
      node    = "pve-01"
      bridge  = "vnet30"
      ip_cidr = "10.10.30.10/24"
      gateway = "10.10.30.1"
      cores   = 1
      memory  = 512
      swap    = 512
      disk_gb = 4
    }
  }
}
