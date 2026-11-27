import json
import os
import sqlite3
from pathlib import Path
from typing import Literal, TypedDict
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from src.herramientas.herramientas_sql import (
    herramienta_guardar_dictamen,
    herramienta_inspeccionar_sql,
)
from src.llm.cliente_llm import generar_respuesta_llm
from src.rag.reglas_loader import buscar_reglas, listar_capacidades_por_cliente

DB_CHECKPOINTS = Path("salidas/checkpoints.sqlite")
BASE_PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
DEFAULT_PROMPT_VERSION = "v3"

PROMPT_POR_ACTIVIDAD = {
    "revision": "sistema_revisor_sql.md",
    "migracion": "sistema_migrador_oracle_sql.md",
    "explicacion": "sistema_explicacion_sql.md",
}


def _cargar_prompt(nombre_archivo: str, version: str | None = None) -> str:
    ver = (version or os.getenv("PROMPT_VERSION")
           or DEFAULT_PROMPT_VERSION).strip()
    ruta = BASE_PROMPTS_DIR / ver / nombre_archivo
    if not ruta.exists():
        raise FileNotFoundError(
            f"No se encontró el prompt '{nombre_archivo}' en '{ruta}'")
    return ruta.read_text(encoding="utf-8").strip()


class EstadoAgente(TypedDict):
    pregunta: str
    cliente: str
    actividad: str
    codigo_sql: str
    solicita_guardar: bool
    top_pasos: int
    pasos_ejecutados: int
    motivo_parada: str
    fuera_de_alcance: bool
    inspeccion_sql: dict
    fuentes_citadas: list[str]
    respuesta_agente: str
    aprobacion_humana: bool | None
    resultado_escritura: dict | None
    estado_flujo: str


def _detectar_cliente_y_actividad(pregunta: str, cliente_in: str, actividad_in: str) -> tuple[str, str]:
    """Usa el valor explícito si viene; si no, intenta inferirlo del texto."""
    cliente = (cliente_in or "").strip().lower()
    actividad = (actividad_in or "").strip().lower()
    texto = pregunta.lower()

    capacidades = listar_capacidades_por_cliente()
    if not cliente:
        for c in capacidades:
            if c in texto:
                cliente = c
                break
        if not cliente and "inexistentecorp" in texto:
            cliente = "inexistentecorp"

    if not actividad:
        if any(k in texto for k in ("migra", "traduc", "oracle", "sql server", "t-sql a oracle", "oracle a sql")):
            actividad = "migracion"
        elif any(k in texto for k in ("explica", "analiza", "qué hace", "que hace", "impacto", "paso a paso")):
            actividad = "explicacion"
        elif any(k in texto for k in ("revisa", "audita", "nolock", "nomenclatura", "code review")):
            actividad = "revision"

    return cliente, actividad


def _detectar_si_pide_guardar(pregunta: str, solicita_guardar_in: bool) -> bool:
    if solicita_guardar_in:
        return True
    texto = pregunta.lower()
    return any(k in texto for k in ("guarda", "guardar", "guardalo", "guárdalo", "salva", "exporta", "dictamen"))


def nodo_validar_alcance(state: EstadoAgente) -> dict:
    pasos = state.get("pasos_ejecutados", 0) + 1
    top_pasos = state.get("top_pasos", 6)

    if pasos > top_pasos:
        return {
            "pasos_ejecutados": pasos,
            "fuera_de_alcance": True,
            "motivo_parada": "tope_de_pasos_alcanzado",
            "estado_flujo": "detenido_por_limite",
            "respuesta_agente": f"Se alcanzó el límite máximo de pasos ({top_pasos}) antes de completar la tarea.",
        }

    cliente, actividad = _detectar_cliente_y_actividad(
        state["pregunta"], state.get("cliente", ""), state.get("actividad", "")
    )
    solicita_guardar = _detectar_si_pide_guardar(
        state["pregunta"], state.get("solicita_guardar", False))
    capacidades = listar_capacidades_por_cliente()

    # Si no se detecta cliente ni actividad, probablemente es una pregunta general fuera de alcance
    if not cliente and not actividad:
        return {
            "cliente": cliente,
            "actividad": actividad,
            "solicita_guardar": solicita_guardar,
            "pasos_ejecutados": pasos,
            "fuera_de_alcance": True,
            "motivo_parada": "fuera_de_alcance",
            "estado_flujo": "rechazado_fuera_de_alcance",
            "respuesta_agente": (
                "Lo siento, esta solicitud está fuera del alcance del agente. "
                "Solo atiendo revisión, migración o explicación de scripts/consultas SQL según reglas por cliente."
            ),
        }

    if not cliente:
        return {
            "cliente": "",
            "actividad": actividad,
            "solicita_guardar": solicita_guardar,
            "pasos_ejecutados": pasos,
            "fuera_de_alcance": True,
            "motivo_parada": "cliente_no_especificado",
            "estado_flujo": "rechazado_fuera_de_alcance",
            "respuesta_agente": (
                f"No se identificó un cliente válido en la consulta. Clientes disponibles: {list(capacidades.keys())}."
            ),
        }

    if not actividad:
        acts = capacidades.get(cliente, [])
        return {
            "cliente": cliente,
            "actividad": "",
            "solicita_guardar": solicita_guardar,
            "pasos_ejecutados": pasos,
            "fuera_de_alcance": True,
            "motivo_parada": "actividad_no_especificada",
            "estado_flujo": "rechazado_fuera_de_alcance",
            "respuesta_agente": (
                f"No se identificó la actividad solicitada para '{cliente}'. "
                f"Actividades disponibles para {cliente}: {acts}."
            ),
        }

    consulta_reglas = buscar_reglas(
        cliente=cliente,
        actividad=actividad,
        consulta_sql=f"{state['pregunta']} {state.get('codigo_sql', '')}".strip(
        ),
    )

    if not consulta_reglas.disponible:
        return {
            "cliente": cliente,
            "actividad": actividad,
            "solicita_guardar": solicita_guardar,
            "pasos_ejecutados": pasos,
            "fuera_de_alcance": True,
            "motivo_parada": "actividad_no_disponible_para_cliente",
            "estado_flujo": "rechazado_no_disponible",
            "respuesta_agente": consulta_reglas.mensaje,
        }

    fuentes = [r.fuente for r in consulta_reglas.reglas]
    contexto_reglas = "\n\n".join(
        f"[{r.fuente}]\n{r.contenido}" for r in consulta_reglas.reglas
    )

    return {
        "cliente": cliente,
        "actividad": actividad,
        "solicita_guardar": solicita_guardar,
        "pasos_ejecutados": pasos,
        "fuera_de_alcance": False,
        "fuentes_citadas": fuentes,
        # Se usa como contexto temporal para el siguiente nodo
        "respuesta_agente": contexto_reglas,
        "estado_flujo": "reglas_cargadas",
    }


def nodo_analizar_y_responder(state: EstadoAgente) -> dict:
    pasos = state.get("pasos_ejecutados", 0) + 1
    top_pasos = state.get("top_pasos", 6)

    if pasos > top_pasos:
        return {
            "pasos_ejecutados": pasos,
            "motivo_parada": "tope_de_pasos_alcanzado",
            "estado_flujo": "detenido_por_limite",
        }

    codigo_sql = (state.get("codigo_sql") or "").strip()
    sql_para_inspeccion = codigo_sql or state["pregunta"]
    inspeccion = herramienta_inspeccionar_sql(sql_para_inspeccion)
    contexto_reglas = state.get("respuesta_agente", "")
    fuentes = state.get("fuentes_citadas", [])

    actividad = (state.get("actividad") or "revision").strip().lower()
    archivo_sistema = PROMPT_POR_ACTIVIDAD.get(
        actividad, PROMPT_POR_ACTIVIDAD["revision"])
    instruccion_sistema = _cargar_prompt(archivo_sistema)
    plantilla_usuario = _cargar_prompt("usuario_analisis_sql.md")

    prompt_usuario = plantilla_usuario.format(
        cliente=state.get("cliente", ""),
        actividad=actividad,
        pregunta=state.get("pregunta", ""),
        codigo_sql=codigo_sql or "(No enviado en codigo_sql)",
        inspeccion_json=json.dumps(inspeccion, ensure_ascii=False, indent=2),
        fuentes=json.dumps(fuentes, ensure_ascii=False),
        contexto_reglas=contexto_reglas or "(Sin reglas recuperadas)",
    )

    res_llm = generar_respuesta_llm(
        prompt=prompt_usuario, sistema=instruccion_sistema)

    pide_guardar = state.get("solicita_guardar", False)
    aprobacion = state.get("aprobacion_humana", None)

    if pide_guardar and aprobacion is None:
        return {
            "pasos_ejecutados": pasos,
            "inspeccion_sql": inspeccion,
            "respuesta_agente": res_llm.texto,
            "estado_flujo": "esperando_aprobacion_humana",
            "motivo_parada": "aprobacion_humana_requerida_para_escritura",
        }

    return {
        "pasos_ejecutados": pasos,
        "inspeccion_sql": inspeccion,
        "respuesta_agente": res_llm.texto,
        "estado_flujo": "completado",
        "motivo_parada": "completado_sin_escritura",
    }


def nodo_escritura_aprobada(state: EstadoAgente) -> dict:
    pasos = state.get("pasos_ejecutados", 0) + 1
    aprobacion = state.get("aprobacion_humana", None)

    if aprobacion is not True:
        return {
            "pasos_ejecutados": pasos,
            "estado_flujo": "escritura_cancelada",
            "motivo_parada": "aprobacion_humana_denegada_o_pendiente",
            "resultado_escritura": {
                "guardado": False,
                "motivo": "No se ejecutó la herramienta de escritura sin aprobación humana explícita.",
            },
        }

    resultado = herramienta_guardar_dictamen(
        cliente=state["cliente"],
        actividad=state["actividad"],
        titulo=f"{state['cliente']}_{state['actividad']}_dictamen",
        contenido=state["respuesta_agente"],
        fuentes=state.get("fuentes_citadas", []),
    )

    return {
        "pasos_ejecutados": pasos,
        "resultado_escritura": resultado,
        "estado_flujo": "completado_con_escritura",
        "motivo_parada": "completado",
    }


def _ruteo_tras_validar(state: EstadoAgente) -> Literal["analizar", "fin"]:
    return "fin" if state.get("fuera_de_alcance", False) else "analizar"


def _ruteo_tras_analizar(state: EstadoAgente) -> Literal["pausa", "escritura", "fin"]:
    if not state.get("solicita_guardar", False):
        return "fin"
    if state.get("aprobacion_humana", None) is None:
        return "pausa"
    return "escritura"


def construir_grafo(conn: sqlite3.Connection):
    checkpointer = SqliteSaver(conn)
    builder = StateGraph(EstadoAgente)

    builder.add_node("validar_alcance", nodo_validar_alcance)
    builder.add_node("analizar_y_responder", nodo_analizar_y_responder)
    builder.add_node("escritura_aprobada", nodo_escritura_aprobada)

    builder.add_edge(START, "validar_alcance")
    builder.add_conditional_edges(
        "validar_alcance",
        _ruteo_tras_validar,
        {"analizar": "analizar_y_responder", "fin": END},
    )
    builder.add_conditional_edges(
        "analizar_y_responder",
        _ruteo_tras_analizar,
        {"pausa": END, "escritura": "escritura_aprobada", "fin": END},
    )
    builder.add_edge("escritura_aprobada", END)

    return builder.compile(checkpointer=checkpointer)


def ejecutar_turno(
    thread_id: str,
    pregunta: str | None = None,
    cliente: str = "",
    actividad: str = "",
    codigo_sql: str = "",
    solicita_guardar: bool = False,
    aprobacion_humana: bool | None = None,
    top_pasos: int = 6,
) -> dict:
    """Ejecuta o reanuda una conversación usando el thread_id guardado en checkpoints.sqlite."""
    DB_CHECKPOINTS.parent.mkdir(parents=True, exist_ok=True)
    config = {"configurable": {"thread_id": thread_id}}

    with sqlite3.connect(DB_CHECKPOINTS, check_same_thread=False) as conn:
        grafo = construir_grafo(conn)
        estado_actual = grafo.get_state(config)

        if estado_actual and estado_actual.values:
            # Reanuda desde el último checkpoint guardando actualizaciones del usuario/aprobador
            actualizacion: dict = {"top_pasos": top_pasos}
            if pregunta is not None:
                actualizacion["pregunta"] = pregunta
            if cliente:
                actualizacion["cliente"] = cliente
            if actividad:
                actualizacion["actividad"] = actividad
            if codigo_sql:
                actualizacion["codigo_sql"] = codigo_sql
            if solicita_guardar:
                actualizacion["solicita_guardar"] = True
            if aprobacion_humana is not None:
                actualizacion["aprobacion_humana"] = aprobacion_humana

            grafo.update_state(config, actualizacion)
            salida = grafo.invoke(None, config=config)
        else:
            estado_inicial: EstadoAgente = {
                "pregunta": pregunta or "",
                "cliente": cliente,
                "actividad": actividad,
                "codigo_sql": codigo_sql,
                "solicita_guardar": solicita_guardar,
                "top_pasos": top_pasos,
                "pasos_ejecutados": 0,
                "motivo_parada": "",
                "fuera_de_alcance": False,
                "inspeccion_sql": {},
                "fuentes_citadas": [],
                "respuesta_agente": "",
                "aprobacion_humana": aprobacion_humana,
                "resultado_escritura": None,
                "estado_flujo": "iniciado",
            }
            salida = grafo.invoke(estado_inicial, config=config)

        return salida
