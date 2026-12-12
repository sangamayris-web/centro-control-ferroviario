# Centro de Control Ferroviario con IA Agéntica

[![CI](https://github.com/sangamayris-web/centro-control-ferroviario/actions/workflows/ci.yml/badge.svg)](https://github.com/sangamayris-web/centro-control-ferroviario/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.13-blue)
![Licencia](https://img.shields.io/badge/licencia-MIT-green)

Proyecto final de la asignatura Programación Avanzada del **Máster Universitario en Inteligencia
Artificial con AWS** (Universidad Camilo José Cela), por **Yris Jackelin Sangama Romero**. Centro de control de la red ferroviaria española que:

- **descarga datos reales** de trenes (posición, retraso) e incidencias y los guarda en PostgreSQL;
- muestra un **mapa, alertas, retrasos e incidencias** en una interfaz web;
- **detecta anomalías** (retrasos anómalos, retrasos que se propagan, retrasos generalizados e
  incidencias que afectan a varios servicios) y genera con IA un **informe de situación** que las
  explica, consulta el protocolo y **propone acciones**, que una **persona aprueba o rechaza**
  (aprobación humana con registro de decisiones);
- incluye un **asistente de IA** (agente con herramientas) que responde en lenguaje natural,
  con **guardrails** y **RAG con fuentes citadas** sobre normativa de viajeros;
- publica sus herramientas de solo lectura en un **servidor MCP** para que otras aplicaciones de IA
  puedan consultar la red;
- **monitoriza** el sistema y la calidad de los datos con Prometheus y Grafana;
- se ejecuta con **Docker** y tiene **CI/CD** con GitHub Actions (tests + estilo + imagen Docker
  publicada en GitHub Container Registry);
- define su **infraestructura como código** con Terraform (servidor en AWS, validado en el CI).

## Capturas

| Mapa de la red con niveles de alerta | Informe de situación con IA y fuentes |
|---|---|
| ![Mapa de trenes coloreados por nivel de alerta](docs/img/app-mapa.png) | ![Informe de situación generado por la IA con acciones del protocolo](docs/img/app-informe-situacion.png) |
| **Aprobación humana y registro de decisiones** | **Asistente con RAG y fuentes citadas** |
| ![Acciones del protocolo pendientes de decisión y registro de decisiones](docs/img/app-aprobacion-humana.png) | ![Respuesta del asistente citando el protocolo](docs/img/app-chat-rag.png) |

![Panel de Grafana con métricas de la red y del asistente de IA](docs/img/grafana.png)

## Arquitectura

```mermaid
flowchart LR
    APIs["APIs de trenes<br/>RadarDeTrenes · Trenalia"] -->|httpx| ETL["ETL<br/>src/ingest"]
    ETL -->|pandas + SQLAlchemy| DB[("PostgreSQL")]
    DB --> UI["App Streamlit<br/>mapa · alertas · chat"]
    DB --> AN["Detector de anomalías<br/>src/agents/anomalias.py"]
    AN --> INF["Informe de situación<br/>IA + protocolo (RAG)"]
    INF --> UI
    UI -->|aprobar / rechazar| DEC[("Registro de decisiones")]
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
| Anomalías e informe | reglas en pandas + IA + RAG | `src/agents/anomalias.py`, `informe.py` |
| Aprobación humana | SQLAlchemy (tabla `decisiones`) | `src/agents/decisiones.py` |
| Servidor MCP | MCP Python SDK (FastMCP) | `src/servidor_mcp/` |
| RAG | ChromaDB, embeddings `bge-m3` | `src/rag/`, `docs/fuentes/` |
| Interfaz | Streamlit, Plotly (mapa) | `src/ui/` |
| Monitorización | prometheus_client, Prometheus, Grafana | `src/monitoring/`, `observabilidad/` |
| Calidad y CI/CD | pytest (55 tests), ruff, GitHub Actions, GHCR | `tests/`, `.github/workflows/` |
| Infraestructura (IaC) | Terraform, AWS EC2 | `infra/` |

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
Pestañas **Mapa** (trenes coloreados por nivel de alerta), **Situación** (anomalías, informe
de la IA y aprobación humana de las acciones propuestas), **Alertas** (retrasos de 60 min o más
e incidencias que afectan a la circulación), **Retrasos**, **Incidencias** y **Asistente IA**.
Niveles de alerta del protocolo v2: verde (< 15 min), amarilla (15-59 min) y roja (≥ 60 min).

### Detección de anomalías e informe de situación
El **código** detecta (rápido, sin errores con los números) y la **IA** explica y propone:

| Anomalía | Regla |
|---|---|
| Retraso anómalo | alerta roja (≥ 60 min) o más del doble del retraso típico (mediana) de su tipo de tren |
| Retraso que se propaga | el mismo tren gana 10 min o más de retraso entre las últimas cargas (no es puntual) |
| Retraso generalizado | 3 o más trenes del mismo tipo con 15 min o más a la vez (posible causa común) |
| Incidencia multiservicio | incidencia "afecta" en 2 o más líneas/regiones, o varias incidencias en una línea |

El botón **Generar informe de situación** busca en el protocolo (RAG) qué hacer en cada caso y la
IA redacta: resumen, situaciones detectadas y **acciones propuestas** citando el protocolo. Son
propuestas: la IA no ejecuta nada y decide siempre una persona. El agente del chat también puede
usar la herramienta `detectar_anomalias`.

### Aprobación humana (*human in the loop*)
En la pestaña **Situación**, cada anomalía muestra la **acción que marca el protocolo** vigente
(se lee de `docs/fuentes/protocolo-centro-control.md`, la misma fuente que usa el RAG) con dos
botones: **✅ Aprobar** y **❌ Rechazar**, más un comentario opcional. Cada decisión se guarda en la
tabla `decisiones` de PostgreSQL (quién, qué, cuándo y por qué) y se ve en el **Registro de
decisiones** y en Grafana (`decisiones_operador_total`). La IA y el servidor MCP solo tienen
herramientas de lectura: **no pueden decidir ni ejecutar acciones**; eso queda siempre en manos de
una persona.

### Asistente de IA
- **Agente con herramientas** (`src/agents/herramientas.py`): 5 consultas SQL fijas y de solo
  lectura (resumen de la red, trenes más retrasados, retraso por producto, buscar tren,
  incidencias), `detectar_anomalias` y `buscar_normativa` para el RAG.
- **RAG con fuentes**: documentos en `docs/fuentes/` (derechos de los viajeros UE 2021/782,
  compromiso de puntualidad de Renfe, protocolo del centro de control, glosario). Cada respuesta
  termina con la lista de fuentes. Solo se usan documentos con `vigente: true`.
- **Guardrails en 3 capas**:
  1. *Prompt*: el agente tiene límites explícitos en sus instrucciones.
  2. *Código* (`src/agents/guardrails.py`): antes de llamar a la IA se bloquean preguntas vacías,
     demasiado largas, fuera de tema o con intentos de *prompt injection*; después se ocultan
     emails, teléfonos y DNI de la respuesta.
  3. *Datos*: SQL de solo lectura con parámetros y filtro de documentos vigentes.

### Servidor MCP
`src/servidor_mcp/servidor.py` publica con **MCP** (Model Context Protocol) 6 herramientas de solo
lectura: `resumen_red`, `trenes_mas_retrasados`, `buscar_tren`, `incidencias_actuales`,
`detectar_anomalias` y `buscar_normativa`. Cualquier cliente MCP (Claude Desktop, VS Code, otro
agente) puede usarlas sin acceso a la base de datos ni al código.

```powershell
python -m src.servidor_mcp.probar   # cliente de ejemplo: lista las herramientas y usa dos
```

### Monitorización
Métricas del **sistema**: `llm_calls_total` (peticiones por ruta: agente, rag, informe, bloqueada,
error), `llm_latency_seconds` (latencia), `errores_total` (errores por componente: asistente,
informe, etl, datos, decisiones), `decisiones_operador_total` (acciones aprobadas o rechazadas por
una persona), `llm_tokens_total` (uso del modelo), `guardrail_bloqueos_total`,
`agente_herramientas_total` y `etl_ejecuciones_total`.
Métricas de los **datos** (cada 30 s): `trenes_circulando`, `retraso_medio_minutos`,
`trenes_con_retraso`, `alertas_retraso`, `incidencias`, `datos_antiguedad_segundos` (frescura)
`posiciones_gps_ratio` (calidad: proporción de posiciones con GPS real) y `anomalias_detectadas`
(por tipo).

## Tests y CI/CD

```powershell
pytest            # 55 tests: no necesitan Ollama ni PostgreSQL (usan datos y modelos falsos)
ruff check .      # estilo del código
```

En cada `push` a `main`, GitHub Actions (`.github/workflows/ci.yml`) ejecuta tres trabajos:

| Trabajo | Qué hace |
|---|---|
| Ruff + Pytest | estilo del código y los 55 tests |
| Terraform (IaC) | `terraform fmt -check` y `terraform validate` de `infra/terraform` |
| Imagen Docker | si los dos anteriores pasan, construye la imagen y la **publica** en `ghcr.io/sangamayris-web/centro-control-ferroviario` (etiquetas `latest` y el commit). Este es el **CD**: cada versión aprobada queda lista para desplegar |

En un pull request la imagen se construye pero no se publica.

## Infraestructura como código

`infra/terraform/` describe un servidor **AWS EC2** que, al arrancar, instala Docker y Ollama,
descarga la imagen publicada por el CD y lanza todo con `docker compose --profile app up -d`.
El cortafuegos solo abre la app y Grafana a una IP. Se valida en el CI, pero **no se aplica** para
no generar costes: ver [infra/README.md](infra/README.md).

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
- La infraestructura en AWS está definida y validada, pero no desplegada (coste).
- En el informe de situación la IA puede equivocarse al contar (los números fiables son los de la
  lista de anomalías, que calcula el código). Por eso la acción se aprueba sobre la propuesta del
  protocolo y no sobre el texto libre de la IA.
- Mejoras posibles: alertas automáticas en Grafana, aplicar el Terraform con un `terraform apply`
  desde el pipeline (con aprobación manual) e inicio de sesión real para identificar al operador.

## Estructura

```
src/
  config.py        configuración (lee .env)
  db.py            conexión a PostgreSQL
  ingest/          clientes de las APIs, limpieza y ETL
  agents/          agente, herramientas, guardrails, anomalías, informe y decisiones
  rag/             carga, fragmentado e índice de documentos
  ui/              interfaz Streamlit
  monitoring/      métricas Prometheus
  servidor_mcp/    servidor MCP con las herramientas de solo lectura
docs/fuentes/      documentos para el RAG
observabilidad/    configuración de Prometheus y Grafana (panel)
notebooks/         exploración de datos (EDA) y pruebas de SQL
tests/             tests automáticos
infra/terraform/   infraestructura como código (AWS EC2)
.github/workflows/ CI/CD con GitHub Actions
Dockerfile         imagen de la app
docker-compose.yml PostgreSQL, Prometheus, Grafana y la app
```

## Fuentes de datos y atribución

- Datos originales: **Renfe** y **ADIF**.
- [RadarDeTrenes](https://radardetrenes.com): API de posiciones de la flota en tiempo real.
- [Trenalia](https://trenalia.org): API de retrasos e incidencias (datos abiertos CC BY 4.0).

## Autora

**Yris Jackelin Sangama Romero**<br>
Máster Universitario en Inteligencia Artificial con AWS · Universidad Camilo José Cela<br>
[LinkedIn](https://www.linkedin.com/in/yris-jackelin-sangama-romero-spain)

## Licencia

MIT
