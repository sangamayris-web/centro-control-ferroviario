"""Interfaz del centro de control ferroviario (Streamlit).

Arrancar desde la carpeta del proyecto (con Docker y Ollama encendidos):
    streamlit run src/ui/app.py
Se abre sola en el navegador: http://localhost:8501
"""

import sys
from pathlib import Path

# Streamlit ejecuta este archivo directamente: añadimos la carpeta del proyecto
# para que funcionen los "from src..."
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from src import logs  # noqa: E402
from src.agents import decisiones  # noqa: E402
from src.agents.agente import crear_agente, crear_modelo, preguntar  # noqa: E402
from src.agents.informe import generar_informe  # noqa: E402
from src.ingest import programador  # noqa: E402
from src.monitoring import metricas  # noqa: E402
from src.ui import datos  # noqa: E402

st.set_page_config(page_title="Centro de control ferroviario", page_icon="🚆", layout="wide")


# ---------- Datos (se guardan 60 s en caché para no consultar la BD en cada clic) ----------
@st.cache_data(ttl=60, show_spinner="Consultando la base de datos...")
def cargar_datos():
    return (
        datos.posiciones_actuales(),
        datos.retrasos_actuales(),
        datos.incidencias_actuales(),
        datos.historico(),
        datos.anomalias_actuales(),
    )


@st.cache_resource(show_spinner="Cargando el modelo de IA...")
def cargar_asistente():
    modelo = crear_modelo()
    return crear_agente(modelo), modelo


@st.cache_resource
def iniciar_metricas():
    """Abre http://localhost:8000/metrics una sola vez (lo lee Prometheus)."""
    return metricas.iniciar()


@st.cache_resource
def iniciar_descarga_automatica():
    """Descarga datos nuevos cada pocos minutos en segundo plano (una sola vez)."""
    logs.configurar()  # texto o JSON según LOG_FORMAT
    return programador.iniciar()


iniciar_metricas()
iniciar_descarga_automatica()

# ---------- Barra lateral ----------
with st.sidebar:
    st.title("🚆 Centro de control")
    st.caption("Red ferroviaria española · datos de Renfe y ADIF")
    if st.button("🔄 Descargar datos nuevos (ETL)", width="stretch"):
        from src.ingest.etl import ejecutar

        try:
            with st.spinner("Descargando y guardando datos..."):
                filas = ejecutar()
            metricas.ETL_EJECUCIONES.labels(resultado="ok").inc()
            st.cache_data.clear()
            st.success(f"Datos actualizados: {filas}")
        except Exception as error:
            metricas.ETL_EJECUCIONES.labels(resultado="error").inc()
            metricas.registrar_error("etl")
            st.error(f"El ETL falló: {error}")
    if st.button("♻️ Recargar panel", width="stretch"):
        st.cache_data.clear()
    if programador.activado():
        ultima = programador.estado["ultima"]
        texto = f"última {datos.hora_espana(ultima)[-5:]}" if ultima else "primera en curso"
        st.caption(f"🔁 Descarga automática cada {programador.intervalo_minutos()} min · {texto}")
        if programador.estado["ultimo_error"]:
            st.caption("⚠️ La última descarga automática falló: se reintentará sola.")
    operador = st.text_input(
        "👤 Persona de turno",
        value="Operador de turno",
        max_chars=60,
        help="Queda apuntada en cada decisión que tomes en la pestaña Situación.",
    )
    st.divider()
    st.markdown(
        "**Niveles de alerta** (protocolo v2)\n\n"
        f"🟢 Verde: menos de {datos.UMBRAL_AMARILLA} min\n\n"
        f"🟡 Amarilla: {datos.UMBRAL_AMARILLA}-{datos.UMBRAL_ROJA - 1} min\n\n"
        f"🔴 Roja: {datos.UMBRAL_ROJA} min o más"
    )

try:
    posiciones, retrasos, incidencias, historico, anomalias = cargar_datos()
except Exception as error:  # la BD está apagada o vacía
    st.error(
        "No puedo leer la base de datos. ¿Está PostgreSQL encendido (`docker compose up -d`) "
        f"y has ejecutado el ETL al menos una vez?\n\nDetalle: {error}"
    )
    st.stop()

ind = datos.indicadores(posiciones, retrasos, incidencias)

# ---------- Cabecera con indicadores ----------
st.title("Centro de control ferroviario")
if ind["ultima_carga"] is not None:
    hora_local = datos.hora_espana(ind["ultima_carga"])
    st.caption(f"Última carga de datos: {hora_local} (hora de España)")

c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Trenes circulando", ind["trenes"])
c2.metric("Retraso medio", f"{ind['retraso_medio']} min")
c3.metric("Trenes con retraso ≥ 5 min", ind["con_retraso"])
c4.metric("Alertas rojas (≥ 60 min)", ind["alertas_rojas"])
c5.metric("Incidencias que afectan", ind["incidencias_afecta"])
c6.metric("Anomalías detectadas", len(anomalias))

(
    pestana_mapa,
    pestana_situacion,
    pestana_alertas,
    pestana_retrasos,
    pestana_incid,
    pestana_chat,
) = st.tabs(
    ["🗺️ Mapa", "🧭 Situación", "🚨 Alertas", "⏱️ Retrasos", "⚠️ Incidencias", "💬 Asistente IA"]
)

# ---------- Mapa ----------
with pestana_mapa:
    solo_gps = st.toggle("Mostrar solo posiciones GPS reales (ocultar las estimadas)")
    mapa = posiciones[posiciones["origen_posicion"] == "gps"] if solo_gps else posiciones
    figura = px.scatter_map(
        mapa,
        lat="latitud",
        lon="longitud",
        color="alerta",
        color_discrete_map=datos.COLORES_ALERTA,
        category_orders={"alerta": ["verde", "amarilla", "roja"]},
        hover_name="codigo_tren",
        hover_data={
            "producto": True,
            "origen": True,
            "destino": True,
            "proxima_estacion": True,
            "retraso_min": True,
            "origen_posicion": True,
            "latitud": False,
            "longitud": False,
        },
        zoom=4.6,
        center={"lat": 40.2, "lon": -3.7},
        height=620,
        map_style="carto-positron",
    )
    figura.update_layout(margin={"l": 0, "r": 0, "t": 0, "b": 0}, legend_title_text="Alerta")
    st.plotly_chart(figura, width="stretch")
    st.caption(f"{len(mapa)} trenes en el mapa. Pasa el ratón por un punto para ver el detalle.")

# ---------- Situación: anomalías + informe de la IA ----------
with pestana_situacion:
    st.caption(
        "El código detecta las anomalías al momento. Con el botón, la IA las explica, "
        "consulta el protocolo y propone acciones (la decisión es siempre de una persona)."
    )
    if not anomalias:
        st.success("No se detectan anomalías en la última carga de datos.")
    try:
        registro = decisiones.ultimas_decisiones()
    except Exception as error:
        metricas.registrar_error("decisiones")
        st.warning(f"No puedo leer el registro de decisiones: {error}")
        registro = pd.DataFrame()

    for numero, anomalia in enumerate(anomalias):
        aviso = st.error if anomalia["gravedad"] == "alta" else st.warning
        icono = "🔴" if anomalia["gravedad"] == "alta" else "🟠"
        aviso(f"{icono} **{anomalia['titulo']}** · {anomalia['detalle']}")

        previa = decisiones.decision_de(anomalia, registro)
        estado = (
            "⏳ pendiente de decisión"
            if previa is None
            else ("✅ " if previa["decision"] == "aprobada" else "❌ ") + previa["decision"]
        )
        with st.expander(f"📋 Acción del protocolo · {estado}", expanded=False):
            st.markdown(
                f"**Acción propuesta (protocolo v2):** {decisiones.accion_propuesta(anomalia)}"
            )
            if previa is not None:
                hora = datos.hora_espana(previa["decidido_en"])
                texto = f"**{previa['decision'].capitalize()}** por {previa['operador']} ({hora})"
                if previa.get("comentario"):
                    texto += f" · «{previa['comentario']}»"
                (st.success if previa["decision"] == "aprobada" else st.info)(texto)
            else:
                with st.form(f"decision_{numero}", border=False):
                    comentario = st.text_input(
                        "Comentario (opcional)", max_chars=decisiones.MAX_COMENTARIO
                    )
                    aprobar, rechazar = st.columns(2)
                    pulsado_aprobar = aprobar.form_submit_button("✅ Aprobar", width="stretch")
                    pulsado_rechazar = rechazar.form_submit_button("❌ Rechazar", width="stretch")
                if pulsado_aprobar or pulsado_rechazar:
                    decision = "aprobada" if pulsado_aprobar else "rechazada"
                    try:
                        decisiones.guardar_decision(anomalia, decision, operador, comentario)
                        metricas.registrar_decision(decision)
                        st.toast(f"Decisión guardada: {decision}")
                        st.rerun()
                    except Exception as error:
                        metricas.registrar_error("decisiones")
                        st.error(f"No se pudo guardar la decisión: {error}")

    if st.button("🧭 Generar informe de situación con IA", disabled=not anomalias):
        with st.spinner("La IA está revisando las anomalías y el protocolo..."):
            _, modelo = cargar_asistente()
            st.session_state.informe = generar_informe(modelo, anomalias)
    if "informe" in st.session_state:
        with st.container(border=True):
            st.markdown(st.session_state.informe["respuesta"])
            st.caption("🔧 herramientas: " + ", ".join(st.session_state.informe["herramientas"]))

    st.subheader("📒 Registro de decisiones")
    st.caption("Quién decidió qué y cuándo. La IA propone; la decisión es siempre de una persona.")
    if registro.empty:
        st.info("Aún no hay decisiones registradas.")
    else:
        vista = registro.drop(columns=["accion"]).copy()
        vista["decidido_en"] = vista["decidido_en"].map(datos.hora_espana)
        st.dataframe(vista, hide_index=True, width="stretch")

# ---------- Alertas ----------
with pestana_alertas:
    rojas = retrasos[retrasos["alerta"] == "roja"]
    amarillas = retrasos[retrasos["alerta"] == "amarilla"]
    afectan = incidencias[incidencias["nivel"] == "afecta"]

    if rojas.empty and afectan.empty:
        st.success("Sin alertas rojas ni incidencias que afecten a la circulación.")
    for _, tren in rojas.iterrows():
        st.error(
            f"🔴 Tren **{tren['id_tren']}** ({tren['producto']}): "
            f"**{tren['retraso_min']:.0f} min** de retraso. Revisar causa e informar a los "
            "viajeros de sus derechos."
        )
    for _, inc in afectan.iterrows():
        st.warning(f"⚠️ **{inc['titulo']}** · {inc['linea'] or ''} {inc['regiones'] or ''}")
    with st.expander(f"🟡 Alertas amarillas: {len(amarillas)} trenes con 15-59 min de retraso"):
        st.dataframe(amarillas, hide_index=True, width="stretch")

# ---------- Retrasos ----------
with pestana_retrasos:
    izquierda, derecha = st.columns(2)
    with izquierda:
        st.subheader("Trenes con más retraso")
        st.dataframe(retrasos.head(20), hide_index=True, width="stretch")
    with derecha:
        st.subheader("Retraso medio por producto")
        if not retrasos.empty:
            por_producto = (
                retrasos.groupby("producto", dropna=False)["retraso_min"]
                .mean()
                .round(1)
                .sort_values(ascending=False)
                .reset_index()
            )
            st.plotly_chart(
                px.bar(por_producto, x="producto", y="retraso_min", labels={"retraso_min": "min"}),
                width="stretch",
            )
    st.subheader("Evolución por carga")
    st.plotly_chart(
        px.line(
            historico,
            x="cargado_en",
            y="retraso_medio",
            markers=True,
            labels={"cargado_en": "Carga", "retraso_medio": "Retraso medio (min)"},
        ),
        width="stretch",
    )

# ---------- Incidencias ----------
with pestana_incid:
    niveles = st.multiselect(
        "Nivel", ["afecta", "aviso", "info"], default=["afecta", "aviso", "info"]
    )
    filtradas = incidencias[incidencias["nivel"].isin(niveles)]
    st.caption(f"{len(filtradas)} incidencias")
    st.dataframe(
        filtradas,
        hide_index=True,
        width="stretch",
        column_config={"url": st.column_config.LinkColumn("Más info")},
    )

# ---------- Chat con el asistente ----------
with pestana_chat:
    st.caption(
        "Pregunta por trenes, retrasos, incidencias, derechos de los viajeros o el protocolo. "
        "Las respuestas sobre normativa incluyen sus fuentes."
    )
    if "mensajes" not in st.session_state:
        st.session_state.mensajes = []

    historial = st.container(height=380)
    for mensaje in st.session_state.mensajes:
        historial.chat_message(mensaje["rol"]).markdown(mensaje["texto"])

    pregunta = st.chat_input("Escribe tu pregunta...")
    if pregunta:
        st.session_state.mensajes.append({"rol": "user", "texto": pregunta})
        historial.chat_message("user").markdown(pregunta)
        with historial.chat_message("assistant"):
            with st.spinner("Pensando..."):
                agente, modelo = cargar_asistente()
                resultado = preguntar(agente, pregunta, modelo)
            if resultado["bloqueada"]:
                detalle = f"🛡️ guardrail: pregunta bloqueada ({resultado['bloqueada']})"
            else:
                detalle = f"🔧 herramientas: {', '.join(resultado['herramientas']) or 'ninguna'}"
            texto = f"{resultado['respuesta']}\n\n_{detalle}_"
            st.markdown(texto)
        st.session_state.mensajes.append({"rol": "assistant", "texto": texto})
