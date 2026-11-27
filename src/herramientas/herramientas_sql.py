import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from pydantic import BaseModel, Field
from src.rag.reglas_loader import buscar_reglas, listar_capacidades_por_cliente

SALIDAS_DIR = Path("salidas")
ARCHIVO_DICTAMENES = SALIDAS_DIR / "dictamenes.json"


class EntradaGuardarDictamen(BaseModel):
    """Contrato de entrada para guardar un dictamen o script de forma idempotente."""

    cliente: str = Field(..., min_length=1)
    actividad: str = Field(..., min_length=1)
    titulo: str = Field(..., min_length=1)
    contenido: str = Field(..., min_length=1)
    fuentes: list[str] = Field(default_factory=list)
    clave_idempotencia: str | None = Field(
        default=None,
        description="Clave única para evitar duplicados si se reintenta la misma escritura",
    )


class SalidaGuardarDictamen(BaseModel):
    """Contrato de salida al guardar un dictamen."""

    guardado: bool
    ya_existia: bool
    clave_idempotencia: str
    ruta_archivo: str
    mensaje: str


def _generar_clave_idempotencia(cliente: str, actividad: str, titulo: str, contenido: str) -> str:
    """Genera una clave determinista si el usuario/agente no envió una."""
    base = f"{cliente.lower().strip()}|{actividad.lower().strip()}|{titulo.strip()}|{contenido.strip()}"
    digest = hashlib.sha256(base.encode("utf-8")).hexdigest()[:12]
    return f"{cliente.lower().strip()}_{actividad.lower().strip()}_{digest}"


def herramienta_consultar_reglas(cliente: str, actividad: str, consulta_sql: str) -> dict:
    """Herramienta 1 (lectura): consulta reglas del cliente/actividad si existe el archivo."""
    resultado = buscar_reglas(
        cliente=cliente, actividad=actividad, consulta_sql=consulta_sql)
    return resultado.model_dump()


def herramienta_inspeccionar_sql(codigo_sql: str) -> dict:
    """Herramienta 2 (análisis técnico rápido): detecta señales básicas en el SQL/SP."""
    sql_upper = codigo_sql.upper()

    motor_probable = "desconocido"
    if any(k in sql_upper for k in ("VARCHAR2", "NVL(", "SYSDATE", "ROWNUM", "DBMS_", "CREATE OR REPLACE")):
        motor_probable = "oracle"
    elif any(k in sql_upper for k in ("CREATE PROCEDURE", "SET NOCOUNT", "GETDATE()", "NVARCHAR", "TOP (")):
        motor_probable = "sql_server"

    senales: list[str] = []
    if re.search(r"\bSELECT\s+\*\b", sql_upper):
        senales.append("uso_select_asterisco")
    if "NOLOCK" not in sql_upper and "SELECT" in sql_upper:
        senales.append("sin_nolock_visible")
    if re.search(r"\bORDER\s+BY\s+\d+", sql_upper):
        senales.append("order_by_posicion_numerica")
    if re.search(r"\bIF\s+EXISTS\b", sql_upper):
        senales.append("uso_if_exists")
    if re.search(r"\bDELETE\s+FROM\s+\S+\s*;", sql_upper) or (
        "DELETE FROM" in sql_upper and "WHERE" not in sql_upper
    ):
        senales.append("posible_delete_sin_where")
    if re.search(r"\bCURSOR\b", sql_upper):
        senales.append("uso_cursor")
    if re.search(r"(^|[\s,(])#[A-Za-z0-9_]+", codigo_sql):
        senales.append("tabla_temporal_numeral")

    # Extraer nombres de objetos probables (tablas/SPs)
    objetos_detectados = sorted(
        set(re.findall(
            r"\b(?:FROM|JOIN|UPDATE|INTO|PROCEDURE)\s+([a-zA-Z0-9_.\[\]]+)", codigo_sql, flags=re.IGNORECASE))
    )

    return {
        "motor_probable": motor_probable,
        "longitud_caracteres": len(codigo_sql),
        "senales_detectadas": senales,
        "objetos_detectados": objetos_detectados,
        "clientes_configurados": listar_capacidades_por_cliente(),
    }


def herramienta_guardar_dictamen(
    cliente: str,
    actividad: str,
    titulo: str,
    contenido: str,
    fuentes: list[str] | None = None,
    clave_idempotencia: str | None = None,
) -> dict:
    """Herramienta 3 (escritura e idempotente): guarda el dictamen sin duplicar si ya existe la clave."""
    entrada = EntradaGuardarDictamen(
        cliente=cliente,
        actividad=actividad,
        titulo=titulo,
        contenido=contenido,
        fuentes=fuentes or [],
        clave_idempotencia=clave_idempotencia,
    )

    clave = entrada.clave_idempotencia or _generar_clave_idempotencia(
        entrada.cliente, entrada.actividad, entrada.titulo, entrada.contenido
    )

    SALIDAS_DIR.mkdir(parents=True, exist_ok=True)
    if ARCHIVO_DICTAMENES.exists():
        datos = json.loads(ARCHIVO_DICTAMENES.read_text(encoding="utf-8"))
    else:
        datos = {}

    if clave in datos:
        salida = SalidaGuardarDictamen(
            guardado=True,
            ya_existia=True,
            clave_idempotencia=clave,
            ruta_archivo=ARCHIVO_DICTAMENES.as_posix(),
            mensaje=f"El dictamen con clave '{clave}' ya existía; no se duplicó.",
        )
        return salida.model_dump()

    cliente_limpio = str(entrada.cliente).lower().strip()
    actividad_limpia = str(entrada.actividad).lower().strip()
    titulo_limpio = str(entrada.titulo).strip()

    datos[clave] = {
        "clave_idempotencia": clave,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "cliente": cliente_limpio,
        "actividad": actividad_limpia,
        "titulo": titulo_limpio,
        "fuentes": entrada.fuentes,
        "contenido": entrada.contenido,
    }
    ARCHIVO_DICTAMENES.write_text(json.dumps(
        datos, indent=2, ensure_ascii=False), encoding="utf-8")

    salida = SalidaGuardarDictamen(
        guardado=True,
        ya_existia=False,
        clave_idempotencia=clave,
        ruta_archivo=ARCHIVO_DICTAMENES.as_posix(),
        mensaje=f"Dictamen guardado correctamente con clave '{clave}'.",
    )
    return salida.model_dump()
