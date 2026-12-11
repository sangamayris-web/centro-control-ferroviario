# Centro de Control Ferroviario con IA Agéntica

[![CI](https://github.com/sangamayris-web/centro-control-ferroviario/actions/workflows/ci.yml/badge.svg)](https://github.com/sangamayris-web/centro-control-ferroviario/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.13-blue)
![Licencia](https://img.shields.io/badge/licencia-MIT-green)

Proyecto final de Programación Avanzada. Centro de control de la red ferroviaria española que:

- **descarga datos reales** de trenes (posición, retraso) e incidencias y los guarda en PostgreSQL;
- muestra un **mapa, alertas, retrasos e incidencias** en una interfaz web;
- incluye un **asistente de IA** (agente con herramientas) que responde en lenguaje natural,
  con **guardrails** y **RAG con fuentes citadas** sobre normativa de viajeros;
- **monitoriza** el sistema y la calidad de los datos con Prometheus y Grafana;
- se ejecuta con **Docker** y tiene **CI/CD** con GitHub Actions (tests + estilo + imagen Docker).

## Arquitectura

```mermaid
flowchart LR
    APIs["APIs de trenes<br/>RadarDeTrenes · Trenalia"] -->|httpx| ETL["ETL<br/>src/ingest"]
    ETL -->|pandas + SQLAlchemy| DB[("PostgreSQL")]
    DB --> UI["App Streamlit<br/>mapa · alertas · chat"]
    UI --> G{"Guardrails"}
    G -->|datos| AG["Agente LangChain<br/>+ herramientas SQL"]
    G -->|normativa| RAG["RAG<br/>ChromaDB + fuentes"]
    AG --> LLM["Ollama<br/>llama3.2:3b"]
    RAG --> LLM
    UI -->|/metrics| P["Prometheus"] --> GR["Grafana"]
```

| Pieza | Tecnología | Carpeta |
|---|---|---|
| Ingesta y limpieza (ETL) | httpx, pandas | `src/ingest/` |
| Base de datos | PostgreSQL 16 (Docker), SQLAlchemy, psycopg | `src/db.py` |
| Agente de IA | LangChain `create_agent`, Ollama (`llama3.2:3b`) | `src/agents/` |
| RAG | ChromaDB, embeddings `bge-m3` | `src/rag/`, `docs/fuentes/` |
| Interfaz | Streamlit, Plotly (mapa) | `src/ui/` |
| Monitorización | prometheus_client, Prometheus, Grafana | `src/monitoring/`, `observabilidad/` |
| Calidad | pytest (34 tests), ruff, GitHub Actions | `tests/`, `.github/workflows/` |

## Puesta en marcha

Requisitos: Python 3.13, Docker Desktop y [Ollama](https://ollama.com) instalados.

```powershell
# 1. Preparar (una sola vez)
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env            # y rellenar las contraseñas
ollama pull llama3.2:3b           # modelo de lenguaje
ollama pull bge-m3                # modelo de embeddings para el RAG
docker compose up -d              # PostgreSQL + Prometheus + Grafana
python -m src.ingest.etl          # primera carga de datos
python -m src.rag.almacen         # índice de documentos (data/chroma)
```

**Opción A: desarrollo** (la app en tu Python local)

```powershell
docker compose up -d
streamlit run src/ui/app.py
```

**Opción B: todo en Docker** (la app también en un contenedor)

```powershell
docker compose --profile app up -d --build
```

En los dos casos, Ollama se queda en el PC (dentro de Docker se le llama por
`host.docker.internal`). Para parar: `docker compose --profile app stop`.

| Servicio | Dirección |
|---|---|
| App (centro de control) | http://localhost:8501 |
| Métricas de la app | http://localhost:8000/metrics |
| Prometheus | http://localhost:9090 (Status > Target health) |
| Grafana | http://localhost:3000 (panel ya cargado; usuario `admin` para editar) |

## Funcionalidades

### Datos (ETL)
`python -m src.ingest.etl` (o el botón **Descargar datos nuevos** de la app) descarga la flota
en tiempo real, los trenes con retraso y las incidencias, limpia los datos (fechas, tipos, nulos)
y los añade a PostgreSQL con su hora de carga (`cargado_en`), de modo que hay histórico.
Tablas: `posiciones`, `retrasos` e `incidencias`.

### Interfaz
Pestañas **Mapa** (trenes coloreados por nivel de alerta), **Alertas** (retrasos de 60 min o más
e incidencias que afectan a la circulación), **Retrasos**, **Incidencias** y **Asistente IA**.
Niveles de alerta del protocolo v2: verde (< 15 min), amarilla (15-59 min) y roja (≥ 60 min).

### Asistente de IA
- **Agente con herramientas** (`src/agents/herramientas.py`): 5 consultas SQL fijas y de solo
  lectura (resumen de la red, trenes más retrasados, retraso por producto, buscar tren,
  incidencias) y `buscar_normativa` para el RAG.
- **RAG con fuentes**: documentos en `docs/fuentes/` (derechos de los viajeros UE 2021/782,
  compromiso de puntualidad de Renfe, protocolo del centro de control, glosario). Cada respuesta
  termina con la lista de fuentes. Solo se usan documentos con `vigente: true`.
- **Guardrails en 3 capas**:
  1. *Prompt*: el agente tiene límites explícitos en sus instrucciones.
  2. *Código* (`src/agents/guardrails.py`): antes de llamar a la IA se bloquean preguntas vacías,
     demasiado largas, fuera de tema o con intentos de *prompt injection*; después se ocultan
     emails, teléfonos y DNI de la respuesta.
  3. *Datos*: SQL de solo lectura con parámetros y filtro de documentos vigentes.

### Monitorización
Métricas del **sistema**: `llm_calls_total` (por ruta: agente, rag, bloqueada, error),
`llm_latency_seconds`, `llm_tokens_total`, `guardrail_bloqueos_total`,
`agente_herramientas_total`, `etl_ejecuciones_total`.
Métricas de los **datos** (cada 30 s): `trenes_circulando`, `retraso_medio_minutos`,
`trenes_con_retraso`, `alertas_retraso`, `incidencias`, `datos_antiguedad_segundos` (frescura)
y `posiciones_gps_ratio` (calidad: proporción de posiciones con GPS real).

## Tests y CI/CD

```powershell
pytest            # 34 tests: no necesitan Ollama ni PostgreSQL (usan datos y modelos falsos)
ruff check .      # estilo del código
```

En cada `push` a `main`, GitHub Actions (`.github/workflows/ci.yml`) ejecuta ruff y pytest y,
si pasan, construye la imagen Docker de la app.

## Seguridad

- Las contraseñas van en `.env`, que **no se sube** a GitHub (`.gitignore`); `.env.example` es la
  plantilla sin secretos.
- La IA solo puede **leer** datos mediante consultas fijas: no puede modificar la base de datos.
- La imagen Docker se ejecuta con un usuario sin permisos de administrador.

## Limitaciones y mejoras

- El modelo `llama3.2:3b` es pequeño: a veces elige mal la herramienta (por eso hay un enrutado
  en código entre datos y normativa) o no combina toda la información de varios documentos.
  Mejora: un modelo mayor (`OLLAMA_MODEL=llama3.1:8b`) o un proveedor en la nube (AWS Bedrock).
- Las respuestas tardan 20-50 s en un portátil sin GPU.
- Solo una parte de las posiciones tiene GPS real (el resto son estimadas por la fuente) y las
  incidencias llegan sin causa ni hora de inicio: son limitaciones de las fuentes de datos.
- Mejoras posibles: alertas automáticas en Grafana, despliegue en la nube (AWS) y un servidor MCP
  con las herramientas de datos.

## Estructura

```
src/
  config.py        configuración (lee .env)
  db.py            conexión a PostgreSQL
  ingest/          clientes de las APIs, limpieza y ETL
  agents/          agente, herramientas y guardrails
  rag/             carga, fragmentado e índice de documentos
  ui/              interfaz Streamlit
  monitoring/      métricas Prometheus
docs/fuentes/      documentos para el RAG
observabilidad/    configuración de Prometheus y Grafana (panel)
notebooks/         exploración de datos (EDA) y pruebas de SQL
tests/             tests automáticos
Dockerfile         imagen de la app
docker-compose.yml PostgreSQL, Prometheus, Grafana y la app
```

## Fuentes de datos y atribución

- Datos originales: **Renfe** y **ADIF**.
- [RadarDeTrenes](https://radardetrenes.com): API de posiciones de la flota en tiempo real.
- [Trenalia](https://trenalia.org): API de retrasos e incidencias (datos abiertos CC BY 4.0).

## Licencia

MIT
