# Imagen de la app del centro de control (Streamlit + agente de IA + métricas).
# Construir y arrancar con:  docker compose --profile app up -d --build
FROM python:3.13-slim

# No crear archivos .pyc y mostrar los mensajes de Python al momento
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 1) Primero solo las dependencias: Docker reutiliza esta capa si no cambian
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Después el código del proyecto
COPY src/ src/
COPY docs/ docs/
COPY .streamlit/ .streamlit/

# Usuario sin permisos de administrador (buena práctica de seguridad)
RUN useradd --create-home appuser && mkdir -p data && chown -R appuser /app
USER appuser

# 8501 = interfaz web, 8000 = métricas para Prometheus
EXPOSE 8501 8000

CMD ["streamlit", "run", "src/ui/app.py", "--server.address=0.0.0.0", "--server.headless=true"]
