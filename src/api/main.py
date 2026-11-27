import os
import time
import uuid
from collections import defaultdict, deque
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from src.orquestacion.grafo_agente import ejecutar_turno
from src.rag.reglas_loader import listar_capacidades_por_cliente

load_dotenv()

app = FastAPI(
    title="Agente Analizador de Scripts SQL",
    version="0.2.0",
)

# Límite simple de uso: máximo N peticiones por ventana de segundos
RATE_LIMIT_MAX = int(os.getenv("RATE_LIMIT_MAX", "30"))
RATE_LIMIT_WINDOW_S = int(os.getenv("RATE_LIMIT_WINDOW_S", "60"))
_historial_peticiones: dict[str, deque[float]] = defaultdict(deque)


class PeticionEjecutarAgente(BaseModel):
    pregunta: str = Field(..., min_length=1,
                          description="Solicitud o consulta del usuario")
    thread_id: str | None = Field(
        default=None, description="ID de hilo; si se omite, se genera uno")
    cliente: str = Field(
        default="", description="Cliente opcional (ej. fedex, marlboro)")
    actividad: str = Field(
        default="", description="Actividad opcional (revision, migracion, explicacion)")
    codigo_sql: str = Field(
        default="", description="Script o consulta SQL opcional")
    solicita_guardar: bool = Field(
        default=False, description="Si pide guardar dictamen (requiere aprobación)")
    top_pasos: int = Field(default=6, ge=1, le=20)


class PeticionAprobarAgente(BaseModel):
    aprobacion_humana: bool = Field(
        ..., description="True para aprobar escritura, False para rechazar")


def _verificar_token_y_limite(request: Request, x_api_token: str | None) -> None:
    """Valida API_TOKEN (si está definido) y aplica un límite básico de peticiones."""
    token_esperado = os.getenv("API_TOKEN", "").strip()
    if token_esperado and x_api_token != token_esperado:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o faltante (envía el encabezado X-API-Token).",
        )

    clave_cliente = x_api_token or (
        request.client.host if request.client else "anonimo")
    ahora = time.time()
    cola = _historial_peticiones[clave_cliente]

    # Limpia marcas de tiempo fuera de la ventana
    while cola and (ahora - cola[0]) > RATE_LIMIT_WINDOW_S:
        cola.popleft()

    if len(cola) >= RATE_LIMIT_MAX:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Límite de uso excedido ({RATE_LIMIT_MAX} peticiones por {RATE_LIMIT_WINDOW_S}s).",
        )

    cola.append(ahora)


@app.get("/health")
def health() -> dict[str, str]:
    """Endpoint de salud para comprobar que la API está activa."""
    return {"status": "ok"}


@app.get("/clientes")
def listar_clientes(
    request: Request,
    x_api_token: str | None = Header(default=None),
) -> dict:
    """Devuelve los clientes y actividades disponibles según los archivos de reglas existentes."""
    _verificar_token_y_limite(request, x_api_token)
    return {"clientes": listar_capacidades_por_cliente()}


@app.post("/agente/ejecutar")
def ejecutar_agente(
    cuerpo: PeticionEjecutarAgente,
    request: Request,
    x_api_token: str | None = Header(default=None),
) -> dict:
    """Ejecuta un turno del agente; si requiere escritura, queda en espera de aprobación humana."""
    _verificar_token_y_limite(request, x_api_token)
    thread_id = cuerpo.thread_id or f"hilo-{uuid.uuid4().hex[:8]}"

    estado = ejecutar_turno(
        thread_id=thread_id,
        pregunta=cuerpo.pregunta,
        cliente=cuerpo.cliente,
        actividad=cuerpo.actividad,
        codigo_sql=cuerpo.codigo_sql,
        solicita_guardar=cuerpo.solicita_guardar,
        aprobacion_humana=None,
        top_pasos=cuerpo.top_pasos,
    )

    return {
        "thread_id": thread_id,
        "estado_flujo": estado.get("estado_flujo"),
        "motivo_parada": estado.get("motivo_parada"),
        "cliente": estado.get("cliente"),
        "actividad": estado.get("actividad"),
        "fuera_de_alcance": estado.get("fuera_de_alcance"),
        "fuentes_citadas": estado.get("fuentes_citadas", []),
        "respuesta_agente": estado.get("respuesta_agente", ""),
        "resultado_escritura": estado.get("resultado_escritura"),
    }


@app.post("/agente/aprobar/{thread_id}")
def aprobar_agente(
    thread_id: str,
    cuerpo: PeticionAprobarAgente,
    request: Request,
    x_api_token: str | None = Header(default=None),
) -> dict:
    """Reanuda una ejecución pausada con la decisión de aprobación humana."""
    _verificar_token_y_limite(request, x_api_token)

    estado = ejecutar_turno(
        thread_id=thread_id,
        aprobacion_humana=cuerpo.aprobacion_humana,
    )

    return {
        "thread_id": thread_id,
        "estado_flujo": estado.get("estado_flujo"),
        "motivo_parada": estado.get("motivo_parada"),
        "resultado_escritura": estado.get("resultado_escritura"),
        "respuesta_agente": estado.get("respuesta_agente", ""),
    }
