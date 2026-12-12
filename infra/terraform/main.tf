# Infraestructura como código (IaC): un servidor EC2 en AWS que arranca
# todo el centro de control con Docker Compose y Ollama.
#
# Uso (NO aplicado en este proyecto por coste, ver infra/README.md):
#   terraform init
#   terraform plan
#   terraform apply
#   terraform destroy   <- importante: apagar y borrar al terminar

# Imagen de sistema operativo: la última Ubuntu 24.04 oficial (Canonical).
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# Cortafuegos: solo abre la app (8501) y Grafana (3000), y solo a tu IP.
resource "aws_security_group" "centro_control" {
  name        = "centro-control-ferroviario"
  description = "App Streamlit y Grafana, solo desde la IP permitida"

  ingress {
    description = "App Streamlit"
    from_port   = 8501
    to_port     = 8501
    protocol    = "tcp"
    cidr_blocks = [var.ip_permitida]
  }

  ingress {
    description = "Grafana"
    from_port   = 3000
    to_port     = 3000
    protocol    = "tcp"
    cidr_blocks = [var.ip_permitida]
  }

  egress {
    description = "Salida a internet (APIs de trenes, descargas)"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = local.etiquetas
}

# El servidor. Al arrancar ejecuta arranque.sh.tftpl (instala y lanza todo).
resource "aws_instance" "centro_control" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.tipo_instancia
  vpc_security_group_ids = [aws_security_group.centro_control.id]

  user_data = templatefile("${path.module}/arranque.sh.tftpl", {
    repositorio   = var.repositorio
    imagen_app    = var.imagen_app
    modelo_ollama = var.modelo_ollama
  })

  root_block_device {
    volume_size = var.disco_gb
    volume_type = "gp3"
    encrypted   = true
  }

  # Obliga a usar IMDSv2 (buena práctica de seguridad en EC2).
  metadata_options {
    http_tokens = "required"
  }

  tags = merge(local.etiquetas, { Name = "centro-control-ferroviario" })
}

locals {
  etiquetas = {
    Proyecto = "centro-control-ferroviario"
    Entorno  = "demo"
    Gestion  = "terraform"
  }
}
