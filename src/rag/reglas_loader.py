import math
import re
from collections import Counter
from pathlib import Path
from src.core.contratos import ReglaRecuperada, ResultadoConsultaReglas

BASE_REGLAS = Path("data/reglas")

ARCHIVO_POR_ACTIVIDAD = {
    "revision": "revision.md",
    "migracion": "migracion.md",
    "explicacion": "explicacion.md",
}


def _slug_seccion(titulo: str) -> str:
    """Convierte un título de sección en ancla tipo #titulo-en-minusculas."""
    limpio = re.sub(r"[^a-zA-Z0-9áéíóúÁÉÍÓÚñÑ\s-]", "", titulo.lower().strip())
    limpio = re.sub(r"\s+", "-", limpio)
    return limpio or "general"


def listar_capacidades_por_cliente(base_dir: Path = BASE_REGLAS) -> dict[str, list[str]]:
    """Devuelve {cliente: [actividades_con_archivo_existente]}."""
    capacidades: dict[str, list[str]] = {}
    if not base_dir.exists():
        return capacidades

    for carpeta_cliente in sorted(base_dir.iterdir()):
        if not carpeta_cliente.is_dir():
            continue
        cliente = carpeta_cliente.name.lower()
        actividades_validas: list[str] = []

        for carpeta_actividad in sorted(carpeta_cliente.iterdir()):
            if not carpeta_actividad.is_dir():
                continue
            actividad = carpeta_actividad.name.lower()
            nombre_esperado = ARCHIVO_POR_ACTIVIDAD.get(actividad)

            if nombre_esperado:
                archivo_regla = carpeta_actividad / nombre_esperado
                if archivo_regla.is_file() and archivo_regla.stat().st_size > 0:
                    actividades_validas.append(actividad)
            else:
                # Si en el futuro agregas otro archivo .md dentro de una actividad
                if any(f.is_file() for f in carpeta_actividad.iterdir()):
                    actividades_validas.append(actividad)

        if actividades_validas:
            capacidades[cliente] = actividades_validas

    return capacidades


def _dividir_en_secciones(texto: str, ruta_relativa: str) -> list[tuple[str, str]]:
    """Divide el archivo en bloques por encabezados (# / ## / ===) con su cita."""
    lineas = texto.splitlines()
    secciones: list[tuple[str, str]] = []
    titulo_actual = "General"
    buffer: list[str] = []

    for i, linea in enumerate(lineas):
        es_encabezado_md = bool(re.match(r"^#{1,4}\s+", linea.strip()))
        es_separador_igual = (
            linea.strip().startswith("===")
            and i + 1 < len(lineas)
            and lineas[i + 1].strip() != ""
        )

        if es_encabezado_md:
            if buffer:
                secciones.append(
                    (f"{ruta_relativa}#{_slug_seccion(titulo_actual)}", "\n".join(buffer).strip()))
                buffer = []
            titulo_actual = re.sub(r"^#{1,4}\s+", "", linea.strip())
        elif es_separador_igual and i > 0 and lineas[i - 1].strip():
            if buffer:
                secciones.append(
                    (f"{ruta_relativa}#{_slug_seccion(titulo_actual)}", "\n".join(buffer).strip()))
                buffer = []
            titulo_actual = lineas[i - 1].strip()
        else:
            buffer.append(linea)

    if buffer:
        secciones.append(
            (f"{ruta_relativa}#{_slug_seccion(titulo_actual)}", "\n".join(buffer).strip()))

    return [(cita, cuerpo) for cita, cuerpo in secciones if cuerpo]


def _similitud_trigramas(a: str, b: str) -> float:
    def trigramas(s: str) -> Counter:
        limpio = f"  {re.sub(r'\s+', ' ', s.lower().strip())}  "
        return Counter(limpio[i: i + 3] for i in range(max(0, len(limpio) - 2)))

    ca, cb = trigramas(a), trigramas(b)
    if not ca or not cb:
        return 0.0
    inter = sum(min(ca[k], cb[k]) for k in ca.keys() & cb.keys())
    norm = math.sqrt(sum(v * v for v in ca.values())) * \
        math.sqrt(sum(v * v for v in cb.values()))
    return inter / norm if norm else 0.0


def _puntuar_seccion(consulta: str, cita: str, cuerpo: str, estrategia: str) -> float:
    palabras = {
        p.lower()
        for p in re.findall(r"[a-zA-Z0-9_áéíóúÁÉÍÓÚñÑ]+", consulta)
        if len(p) >= 3
    }
    if not palabras:
        return 0.0

    titulo_ancla = cita.split("#", 1)[-1].replace("-", " ")
    cuerpo_lower = cuerpo.lower()
    titulo_lower = titulo_ancla.lower()

    score_lexico = (
        sum(2.0 for p in palabras if p in titulo_lower)
        + sum(1.0 for p in palabras if p in cuerpo_lower)
    ) / len(palabras)

    if estrategia == "lexica":
        return round(score_lexico, 4)

    sim_titulo = _similitud_trigramas(consulta, titulo_ancla)
    sim_cuerpo = _similitud_trigramas(consulta, cuerpo[:1500])
    return round(0.65 * score_lexico + 0.25 * sim_titulo + 0.10 * sim_cuerpo, 4)


def buscar_reglas(
    cliente: str,
    actividad: str,
    consulta_sql: str,
    top_k: int = 4,
    estrategia: str = "hibrida",
    base_dir: Path = BASE_REGLAS,
) -> ResultadoConsultaReglas:
    cliente_norm = cliente.strip().lower()
    actividad_norm = actividad.strip().lower()
    estrategia_norm = (estrategia or "hibrida").strip().lower()
    capacidades = listar_capacidades_por_cliente(base_dir)

    if cliente_norm not in capacidades:
        return ResultadoConsultaReglas(
            cliente=cliente_norm,
            actividad=actividad_norm,
            disponible=False,
            mensaje=f"El cliente '{cliente_norm}' no está configurado. Disponibles: {list(capacidades.keys())}.",
            actividades_disponibles_cliente=[],
            reglas=[],
        )

    acts_cliente = capacidades[cliente_norm]
    if actividad_norm not in acts_cliente:
        return ResultadoConsultaReglas(
            cliente=cliente_norm,
            actividad=actividad_norm,
            disponible=False,
            mensaje=(
                f"La actividad '{actividad_norm}' no aplica o no tiene reglas configuradas para '{cliente_norm}'. "
                f"Actividades disponibles para {cliente_norm}: {acts_cliente}."
            ),
            actividades_disponibles_cliente=acts_cliente,
            reglas=[],
        )

    nombre_archivo = ARCHIVO_POR_ACTIVIDAD.get(
        actividad_norm, f"{actividad_norm}.md")
    ruta_archivo = base_dir / cliente_norm / actividad_norm / nombre_archivo
    texto = ruta_archivo.read_text(encoding="utf-8")
    secciones = _dividir_en_secciones(texto, ruta_archivo.as_posix())

    puntuadas: list[ReglaRecuperada] = []
    for cita, cuerpo in secciones:
        puntaje = _puntuar_seccion(consulta_sql, cita, cuerpo, estrategia_norm)
        puntuadas.append(ReglaRecuperada(
            fuente=cita, contenido=cuerpo[:1500], puntaje=puntaje))

    puntuadas.sort(key=lambda r: r.puntaje, reverse=True)
    mejores = [r for r in puntuadas[:top_k] if r.puntaje >
               0] or puntuadas[: min(2, len(puntuadas))]

    return ResultadoConsultaReglas(
        cliente=cliente_norm,
        actividad=actividad_norm,
        disponible=True,
        mensaje=f"Reglas cargadas desde {ruta_archivo.as_posix()} ({estrategia_norm}).",
        actividades_disponibles_cliente=acts_cliente,
        reglas=mejores,
    )
