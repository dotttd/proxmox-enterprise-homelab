resource "proxmox_virtual_environment_container" "lxc" {
  for_each = var.containers

  node_name   = each.value.node
  vm_id       = each.value.vm_id
  description = "Managed by Terraform (Enterprise Homelab)"

  unprivileged = each.value.unprivileged

  operating_system {
    template_file_id = var.template_file_id
    type             = "debian"
  }

  cpu {
    cores = each.value.cores
  }

  memory {
    dedicated = each.value.memory
    swap      = each.value.swap
  }

  disk {
    datastore_id = "zfs-data"
    size         = each.value.disk_gb
  }

  network_interface {
    name   = "eth0"
    bridge = each.value.bridge
  }

  initialization {
    hostname = each.key

    dns {
      servers = ["10.10.20.10"]
    }

    ip_config {
      ipv4 {
        address = each.value.ip_cidr
        gateway = each.value.gateway
      }
    }

    user_account {
      keys = [trimspace(file(pathexpand(var.ssh_public_key_path)))]
    }
  }

  features {
    nesting = true
  }
}

# Generate Ansible inventory secara otomatis dari hasil provisioning Terraform
resource "local_file" "ansible_inventory" {
  filename = "${path.module}/../ansible/inventory.ini"
  content = join("\n", concat(
    ["[lab_containers]"],
    [
      for name, ct in var.containers :
      "${name} ansible_host=${split("/", ct.ip_cidr)[0]} ansible_user=root ansible_ssh_private_key_file=~/.ssh/id_lab"
    ]
  ))
}

output "container_ips" {
  description = "Daftar IP Container yang dibuat"
  value = {
    for name, ct in var.containers : name => split("/", ct.ip_cidr)[0]
  }
}
