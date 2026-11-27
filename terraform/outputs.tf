output "container_ips" {
  description = "Daftar IP Container yang dibuat"
  value = {
    for name, ct in var.containers : name => split("/", ct.ip_cidr)[0]
  }
}
