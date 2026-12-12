# Lo que Terraform muestra al terminar "terraform apply".

output "ip_publica" {
  description = "IP pública del servidor"
  value       = aws_instance.centro_control.public_ip
}

output "url_app" {
  description = "Dirección de la app (tarda unos 10 minutos en estar lista)"
  value       = "http://${aws_instance.centro_control.public_ip}:8501"
}

output "url_grafana" {
  description = "Dirección del panel de Grafana"
  value       = "http://${aws_instance.centro_control.public_ip}:3000"
}
