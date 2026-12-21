# Valores que se pueden cambiar sin tocar el resto del código.
# Se pueden dar en un archivo terraform.tfvars (que NO se sube a GitHub).

variable "region" {
  description = "Región de AWS. eu-south-2 es España (Aragón)."
  type        = string
  default     = "eu-south-2"
}

variable "tipo_instancia" {
  description = "Tamaño del servidor. Llama 3.2 necesita unos 8 GB de RAM."
  type        = string
  default     = "t3.large"
}

variable "disco_gb" {
  description = "Tamaño del disco en GB (imagen de la app + modelos de Ollama)."
  type        = number
  default     = 40
}

variable "ip_permitida" {
  description = "Solo esta IP (formato 1.2.3.4/32) puede abrir la app y Grafana."
  type        = string
  default     = "0.0.0.0/32"

  validation {
    condition     = can(cidrhost(var.ip_permitida, 0))
    error_message = "ip_permitida debe tener formato CIDR, por ejemplo 83.45.10.20/32."
  }
}

variable "repositorio" {
  description = "Repositorio público con el docker-compose.yml y la configuración."
  type        = string
  default     = "https://github.com/sangamayris-web/centro-control-ferroviario.git"
}

variable "imagen_app" {
  description = "Imagen de la app que publica el CD de GitHub Actions."
  type        = string
  default     = "ghcr.io/sangamayris-web/centro-control-ferroviario:latest"
}

variable "modelo_ollama" {
  description = "Modelo de lenguaje que se descarga en el servidor."
  type        = string
  default     = "llama3.2:3b"
}
