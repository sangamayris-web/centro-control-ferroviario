# Centro de Control Ferroviario con IA Agéntica

Proyecto final de Programación Avanzada. Centro de control de la red ferroviaria española con:
datos en tiempo real, agente de IA con herramientas y guardrails, RAG con fuentes citadas,
interfaz con mapa y chat, y monitorización.

> En construcción.

## Estructura

```
src/
  config.py        configuración (lee .env)
  ingest/          descarga y limpieza de datos
  agents/          agente de IA (paso 2)
  rag/             búsqueda en documentos (paso 2)
  ui/              interfaz Streamlit (paso 3)
  monitoring/      métricas (paso 3)
notebooks/         exploración de datos
tests/             tests automáticos
data/              datos descargados (raw) y limpios (processed)
docs/fuentes/      documentos para el RAG
```

## Instalación (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
pytest
```

## Fuentes de datos y atribución

- Datos originales: **Renfe** y **ADIF**.
- [RadarDeTrenes](https://radardetrenes.com): API de posiciones de la flota en tiempo real.
- [Trenalia](https://trenalia.org): API de retrasos e incidencias (datos abiertos CC BY 4.0).

## Licencia

MIT
