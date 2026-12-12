# Infraestructura como código (Terraform)

Esta carpeta describe **con código** el servidor donde se podría desplegar el
centro de control en la nube (AWS), en lugar de crearlo a mano con clics.

## Qué crea

| Recurso | Para qué |
|---|---|
| `aws_instance` (EC2, Ubuntu 24.04, t3.large, 40 GB cifrados) | El servidor |
| `aws_security_group` | Cortafuegos: solo abre 8501 (app) y 3000 (Grafana) a **tu IP** |
| `arranque.sh.tftpl` | Al arrancar instala Docker y Ollama, descarga la imagen que publica el CD (`ghcr.io/...`) y lanza todo con `docker compose --profile app up -d` |

Las contraseñas de PostgreSQL y Grafana se generan **dentro del servidor**: no
aparecen en el código ni en el estado de Terraform.

## Por qué no está desplegado

Un servidor con RAM suficiente para el modelo de IA cuesta dinero por cada hora
encendido. En este proyecto la infraestructura se **define y se valida** (el CI
ejecuta `terraform fmt -check` y `terraform validate` en cada push), pero no se
aplica. El proyecto funciona en local con `docker compose`.

## Cómo se desplegaría

Requisitos: cuenta de AWS, credenciales configuradas (`aws configure`) y Terraform.

```bash
cd infra/terraform
terraform init
terraform plan  -var "ip_permitida=TU.IP.PUBLICA/32"
terraform apply -var "ip_permitida=TU.IP.PUBLICA/32"
# ... al terminar, para no pagar más:
terraform destroy -var "ip_permitida=TU.IP.PUBLICA/32"
```

Terraform muestra al final `url_app` y `url_grafana`. El servidor tarda unos
minutos en instalar todo y descargar los modelos.
