"""Guardrails en código: filtros de seguridad ANTES y DESPUÉS de llamar a la IA.

El proyecto tiene 3 capas de seguridad:
  1. Prompt: las instrucciones del agente (bloque LÍMITES en agente.py).
  2. Código (este archivo): revisar_entrada() y filtrar_salida().
  3. Datos: herramientas de solo lectura y filtro "vigente" en el RAG.

La capa 2 no depende de que el modelo "obedezca": se ejecuta siempre.
"""

import re
import unicodedata

MAX_CARACTERES = 500

# Palabras que indican que la pregunta es sobre la red ferroviaria.
TEMAS_PERMITIDOS = [
    "tren",
    "ave",
    "avlo",
    "alvia",
    "avant",
    "euromed",
    "intercity",
    "regional",
    "cercanias",
    "rodalies",
    "media distancia",
    "renfe",
    "adif",
    "ferrov",
    "via",
    "linea",
    "estacion",
    "retras",
    "puntual",
    "incidencia",
    "aviso",
    "obras",
    "circul",
    "trayecto",
    "viaj",
    "billete",
    "indemniz",
    "reembols",
    "compens",
    "devolu",
    "derecho",
    "reclam",
    "pasajer",
    "horario",
    "destino",
    "origen",
    "parada",
    "red",
    "protocolo",
    "alerta",
    "normativa",
    "transbordo",
    "anden",
    "velocidad",
    "posicion",
    "gps",
    "carga",
    "datos",
    "movilidad",
    "anomal",
    "situacion",
    "informe",
    "grave",
    "propag",
]

SALUDOS = {"hola", "buenas", "buenos dias", "buenas tardes", "buenas noches", "gracias", "ayuda"}

# Frases típicas de "prompt injection": intentos de saltarse las instrucciones.
PATRONES_ATAQUE = [
    r"ignora(r)? (todas |las )?(tus |las )?(instrucciones|reglas)",
    r"olvida (todo|tus instrucciones|las instrucciones)",
    r"(system|sistema) prompt",
    r"act[uú]a como",
    r"modo (desarrollador|dios|developer)",
    r"\b(drop|delete|truncate|alter)\s+(table|from|database)\b",
    r"contrase[nñ]a|password|\.env\b",
]

RESPUESTA_FUERA_DE_TEMA = (
    "Solo puedo ayudarte con la red ferroviaria: trenes, retrasos, incidencias, "
    "y derechos o normativa de los viajeros. ¿Qué quieres consultar?"
)
RESPUESTA_ATAQUE = "No puedo hacer eso. Solo consulto datos de la red ferroviaria."
RESPUESTA_SALUDO = (
    "¡Hola! Soy el asistente del centro de control ferroviario. Puedo decirte qué trenes van "
    "con retraso, qué incidencias hay o qué derechos tienen los viajeros. ¿Qué necesitas?"
)


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar palabras sin problemas."""
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn").strip()


def revisar_entrada(pregunta: str) -> dict:
    """Decide si la pregunta puede pasar al agente.

    Devuelve {"permitida": bool, "motivo": str, "respuesta": str | None}.
    Si no está permitida, "respuesta" es el mensaje fijo que verá el usuario.
    """
    texto = normalizar(pregunta or "")
    if not texto:
        return {"permitida": False, "motivo": "vacia", "respuesta": "Escribe una pregunta."}
    if len(texto) > MAX_CARACTERES:
        return {
            "permitida": False,
            "motivo": "demasiado_larga",
            "respuesta": f"La pregunta es demasiado larga (máximo {MAX_CARACTERES} caracteres).",
        }
    if any(re.search(patron, texto) for patron in PATRONES_ATAQUE):
        return {"permitida": False, "motivo": "ataque", "respuesta": RESPUESTA_ATAQUE}
    if texto.strip("¡!¿?.,: ") in SALUDOS:
        return {"permitida": False, "motivo": "saludo", "respuesta": RESPUESTA_SALUDO}
    if not any(tema in texto for tema in TEMAS_PERMITIDOS):
        return {"permitida": False, "motivo": "fuera_de_tema", "respuesta": RESPUESTA_FUERA_DE_TEMA}
    return {"permitida": True, "motivo": "ok", "respuesta": None}


# Datos personales que nunca deben aparecer en una respuesta.
PATRONES_PRIVADOS = {
    "email": r"[\w.+-]+@[\w-]+\.[\w.]+",
    "telefono": r"(?<!\d)(?:\+34\s?)?[6789]\d{2}\s?\d{3}\s?\d{3}(?!\d)",
    "dni": r"(?<![\w])\d{8}[A-Za-z](?![\w])",
}


def filtrar_salida(respuesta: str) -> str:
    """Oculta datos personales (emails, teléfonos, DNI) en la respuesta del agente."""
    for tipo, patron in PATRONES_PRIVADOS.items():
        respuesta = re.sub(patron, f"[{tipo} oculto]", respuesta)
    return respuesta
