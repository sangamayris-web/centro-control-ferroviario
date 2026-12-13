"""La evaluación del asistente también se comprueba en cada push (parte sin IA)."""

from src.agents import evaluar


def test_guardrails_y_router_aciertan_todo():
    filas = evaluar.evaluar_sin_ia()
    fallos = [f for f in filas if not f["ok"]]
    assert fallos == [], fallos
    assert evaluar.porcentaje(filas) == 100.0


def test_evaluacion_con_ia_usa_el_asistente(monkeypatch):
    def preguntar_falso(agente, pregunta, modelo):
        return {"herramientas": ["resumen_red"] if "resumen" in pregunta else []}

    casos = [
        ("Hola", "bloqueada:saludo", None),
        ("Dame un resumen del estado de la red", "agente", "resumen_red"),
        ("¿Dónde está el tren 18014?", "agente", "buscar_tren"),
    ]
    filas = evaluar.evaluar_con_ia(None, None, casos, preguntar=preguntar_falso)
    assert [f["ok"] for f in filas] == [True, False]  # el saludo no se pregunta a la IA
    assert evaluar.porcentaje(filas) == 50.0


def test_informe_markdown():
    sin_ia = evaluar.evaluar_sin_ia()
    con_ia = [
        {"pregunta": "x tren", "esperada": "resumen_red", "usadas": [], "ok": False}
        | {"segundos": 3.0, "error": None}
    ]
    texto = evaluar.informe_markdown(sin_ia, con_ia)
    assert "# Evaluación del asistente" in texto
    assert "100.0 %" in texto
    assert "llaves" in texto
