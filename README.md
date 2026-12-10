# Centro de Control Ferroviario con IA Agéntica

Proyecto final de Programación Avanzada. Centro de control de la red ferroviaria española con:
datos en tiempo real, agente de IA con herramientas y guardrails, RAG con fuentes citadas,
interfaz con mapa y chat, y monitorización.

> En construcción.

## Estructura

```
src/
  config.py        configuración (lee .env)
  db.py            conexión a PostgreSQL
  ingest/          descarga, limpieza y ETL a PostgreSQL
  agents/          agente de IA (paso 2)
  rag/             búsqueda en documentos (paso 2)
  ui/              interfaz Streamlit (paso 3)
  monitoring/      métricas (paso 3)
notebooks/         exploración de datos
tests/             tests automáticos
data/              datos descargados (raw) y limpios (processed)
docs/fuentes/      documentos para el RAG
observabilidad/    configuración de Prometheus y Grafana (paneles)
```

## Instalación (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
pytest
```

## Base de datos (PostgreSQL en Docker)

```powershell
docker compose up -d          # arranca PostgreSQL
python -m src.ingest.etl      # descarga, limpia y guarda los datos
docker compose down           # para PostgreSQL (los datos se conservan)
```

Tablas: `posiciones` (flota en tiempo real), `retrasos` (trenes con 5 min o más) e
`incidencias` (avisos de ADIF). Cada ejecución del ETL añade una foto con su hora (`cargado_en`).

## Agente de IA con RAG (Ollama + LangChain + ChromaDB)

```powershell
ollama pull llama3.2:3b         # modelo de lenguaje (una sola vez)
ollama pull bge-m3              # modelo de embeddings para el RAG (una sola vez)
python -m src.rag.almacen       # crea el índice de documentos en data/chroma
python -m src.agents.agente     # chat con el agente en la terminal
```

- **Herramientas** (`src/agents/herramientas.py`): 5 consultas de solo lectura a PostgreSQL y
  `buscar_normativa`, que busca en los documentos de `docs/fuentes/` y devuelve la fuente.
- **Guardrails en 3 capas**: instrucciones del agente (prompt), filtros en código
  (`src/agents/guardrails.py`: preguntas fuera de tema, prompt injection, datos personales) y
  datos (SQL fijo de solo lectura y filtro `vigente: true` en el RAG).
- **Citas**: cada respuesta basada en documentos termina con la lista de fuentes.

## Interfaz (Streamlit)

```powershell
streamlit run src/ui/app.py     # se abre en http://localhost:8501
```

Pestañas: **Mapa** (trenes coloreados por nivel de alerta), **Alertas** (retrasos de 60 min o más
e incidencias que afectan a la circulación), **Retrasos**, **Incidencias** y **Asistente IA** (chat
con el agente, con guardrails y fuentes). Botón para lanzar el ETL desde la propia interfaz.

## Monitorización (Prometheus + Grafana)

La app publica sus métricas en http://localhost:8000/metrics (librería `prometheus_client`).
Prometheus las recoge cada 15 s y Grafana las muestra en el panel **Centro de control ferroviario**.

```powershell
docker compose up -d            # arranca PostgreSQL, Prometheus y Grafana
streamlit run src/ui/app.py     # al arrancar, abre también la página de métricas
```

| Servicio   | Dirección              |
|------------|------------------------|
| Métricas   | http://localhost:8000/metrics |
| Prometheus | http://localhost:9090 (Status > Targets) |
| Grafana    | http://localhost:3000 (panel ya cargado; usuario `admin` para editar) |

Métricas del **sistema**: `llm_calls_total` (preguntas por ruta: agente, rag, bloqueada, error),
`llm_latency_seconds` (histograma de tiempos), `llm_tokens_total`, `guardrail_bloqueos_total`
(por motivo), `agente_herramientas_total` y `etl_ejecuciones_total`.

Métricas de los **datos** (se recalculan cada 30 s): `trenes_circulando`, `retraso_medio_minutos`,
`trenes_con_retraso`, `alertas_retraso{nivel}`, `incidencias{nivel}`, `datos_antiguedad_segundos`
(frescura) y `posiciones_gps_ratio` (calidad: proporción de posiciones con GPS real).

## Fuentes de datos y atribución

- Datos originales: **Renfe** y **ADIF**.
- [RadarDeTrenes](https://radardetrenes.com): API de posiciones de la flota en tiempo real.
- [Trenalia](https://trenalia.org): API de retrasos e incidencias (datos abiertos CC BY 4.0).

## Licencia

MIT
