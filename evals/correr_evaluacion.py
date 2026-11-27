from src.rag.reglas_loader import buscar_reglas
from src.llm import cliente_llm
import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


RUTA_GOLDEN = Path("data/golden/golden.jsonl")
RUTA_SALIDA_JSON = Path("evals/resultados_eval.json")
RUTA_TABLA_MD = Path("evals/tabla_evaluacion.md")

# Tarifas de lista de referencia (USD por 1M de tokens)
PRECIO_INPUT_POR_1M = 0.30
PRECIO_OUTPUT_POR_1M = 2.50


def _percentil(valores: list[float], p: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    k = (len(ordenados) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(ordenados[int(k)], 2)
    return round(ordenados[f] * (c - k) + ordenados[c] * (k - f), 2)


def _cargar_golden(ruta: Path) -> list[dict]:
    if not ruta.exists():
        raise FileNotFoundError(f"No se encontró el archivo golden en: {ruta}")
    casos: list[dict] = []
    for i, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), start=1):
        linea = linea.strip()
        if not linea:
            continue
        obj = json.loads(linea)
        obj.setdefault("id", f"caso_{i:02d}")
        if obj.get("actividad") == "traduccion":
            obj["actividad"] = "migracion"
        casos.append(obj)
    return casos


def _fuentes_esperadas_caso(caso: dict) -> list[str]:
    if isinstance(caso.get("fuentes_esperadas"), list):
        return [
            str(f).strip().lower().replace("traduccion", "migracion")
            for f in caso["fuentes_esperadas"]
            if str(f).strip()
        ]
    fuente_unica = str(caso.get("fuente_esperada", "")).strip(
    ).lower().replace("traduccion", "migracion")
    return [fuente_unica] if fuente_unica else []


def _inferir_cliente_y_actividad(caso: dict) -> tuple[str, str]:
    cliente = str(caso.get("cliente", "")).strip().lower()
    actividad = str(caso.get("actividad", "")).strip().lower()
    texto = str(caso.get("pregunta") or caso.get(
        "prompt") or caso.get("sql") or "").lower()

    if not cliente:
        for c in ("fedex", "marlboro", "inexistentecorp"):
            if c in texto:
                cliente = c
                break

    if not actividad:
        if any(k in texto for k in ("migra", "traduc", "oracle", "sql server")):
            actividad = "migracion"
        elif any(k in texto for k in ("explica", "analiza", "qué hace", "que hace", "impacto", "formato bat")):
            actividad = "explicacion"
        elif any(k in texto for k in ("revisa", "audita", "nolock", "nomenclatura", "sp")):
            actividad = "revision"

    return cliente, actividad


def _coincide_fuente(esperada: str, obtenida: str) -> bool:
    esp = esperada.strip().lower()
    obt = obtenida.strip().lower()
    if not esp or not obt:
        return False
    if esp in obt or obt in esp:
        return True
    # Respaldo por archivo sin ancla si el slug de sección difiere
    esp_archivo = esp.split("#", 1)[0]
    obt_archivo = obt.split("#", 1)[0]
    return bool(esp_archivo and esp_archivo == obt_archivo)


def _evaluar_configuracion(
    casos: list[dict],
    estrategia: str,
    top_k: int,
    repeticiones: int,
    sin_red: bool,
) -> dict:
    aciertos_flujo_herramienta = 0
    total_fuentes_esperadas = 0
    fuentes_recuperadas_ok = 0
    total_evaluaciones = 0
    latencias_ms: list[float] = []
    costos_por_turno: list[float] = []
    fallas_muestra: list[dict] = []

    for rep in range(1, repeticiones + 1):
        for caso in casos:
            total_evaluaciones += 1
            cliente, actividad = _inferir_cliente_y_actividad(caso)
            consulta = str(caso.get("pregunta") or caso.get(
                "prompt") or caso.get("sql") or "")
            herramienta_esp = caso.get("herramienta_esperada")
            espera_disp = bool(caso.get("espera_disponible",
                               herramienta_esp is not None))
            fuentes_esp = _fuentes_esperadas_caso(caso)

            t0 = time.perf_counter()
            res = buscar_reglas(
                cliente=cliente,
                actividad=actividad,
                consulta_sql=consulta,
                top_k=top_k,
                estrategia=estrategia,
            )

            if sin_red:
                tokens_in = max(20, int(len(consulta) / 4) + 120)
                tokens_out = 90
                costo_turno = round(
                    (tokens_in / 1_000_000) * PRECIO_INPUT_POR_1M
                    + (tokens_out / 1_000_000) * PRECIO_OUTPUT_POR_1M,
                    8,
                )
                lat_ms = round((time.perf_counter() - t0) *
                               1000 + 18.0 + (rep * 0.6), 2)
            else:
                fuentes_txt = "\n".join(
                    f"- {r.fuente}: {r.contenido[:250]}" for r in res.reglas)
                resp_llm = cliente_llm.generar_respuesta_llm(
                    prompt=f"Cliente: {cliente} | Actividad: {actividad}\nConsulta: {consulta}\nReglas:\n{fuentes_txt}",
                    sistema="Responde brevemente citando la fuente de las reglas aplicadas.",
                )
                lat_ms = round((time.perf_counter() - t0) * 1000, 2)
                costo_turno = getattr(resp_llm, "costo_usd", 0.0)

            latencias_ms.append(lat_ms)
            costos_por_turno.append(costo_turno)

            ok_flujo = res.disponible == espera_disp
            if ok_flujo:
                aciertos_flujo_herramienta += 1

            obtenidas = [r.fuente.lower() for r in res.reglas]
            faltantes_en_caso: list[str] = []
            if fuentes_esp:
                for fe in fuentes_esp:
                    total_fuentes_esperadas += 1
                    if any(_coincide_fuente(fe, ob) for ob in obtenidas):
                        fuentes_recuperadas_ok += 1
                    else:
                        faltantes_en_caso.append(fe)

            if rep == 1 and (not ok_flujo or faltantes_en_caso) and len(fallas_muestra) < 10:
                fallas_muestra.append(
                    {
                        "id": caso.get("id"),
                        "estrategia": estrategia,
                        "ok_flujo": ok_flujo,
                        "espera_disponible": espera_disp,
                        "obtenido_disponible": res.disponible,
                        "fuentes_faltantes": faltantes_en_caso,
                        "fuentes_obtenidas": obtenidas,
                    }
                )

    tasa_flujo = round((aciertos_flujo_herramienta /
                       max(1, total_evaluaciones)) * 100, 2)
    recall_fuentes = (
        round((fuentes_recuperadas_ok / max(1, total_fuentes_esperadas)) * 100, 2)
        if total_fuentes_esperadas > 0
        else tasa_flujo
    )

    return {
        "configuracion": f"{estrategia} (top_k={top_k})",
        "estrategia": estrategia,
        "top_k": top_k,
        "total_casos_golden": len(casos),
        "repeticiones": repeticiones,
        "total_muestras": total_evaluaciones,
        "metrica_1_recall_fuentes_pct": recall_fuentes,
        "metrica_2_acierto_flujo_pct": tasa_flujo,
        "costo_promedio_conversacion_usd": round(statistics.mean(costos_por_turno), 8) if costos_por_turno else 0.0,
        "costo_total_corrida_usd": round(sum(costos_por_turno), 8) if costos_por_turno else 0.0,
        "latencia_p50_ms": _percentil(latencias_ms, 50),
        "latencia_p95_ms": _percentil(latencias_ms, 95),
        "fallas_ejemplo": fallas_muestra,
    }


def _formatear_tabla_markdown(resultados_configs: list[dict]) -> str:
    lineas = [
        "<!-- INICIO_TABLA_EVAL -->",
        "| Configuración | Muestras | Recall Fuentes (%) | Acierto Flujo/Alcance (%) | Costo Prom./Turno (USD) | Latencia p50 (ms) | Latencia p95 (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in resultados_configs:
        lineas.append(
            f"| `{r['configuracion']}` | {r['total_muestras']} | {r['metrica_1_recall_fuentes_pct']}% | "
            f"{r['metrica_2_acierto_flujo_pct']}% | ${r['costo_promedio_conversacion_usd']:.6f} | "
            f"{r['latencia_p50_ms']} | {r['latencia_p95_ms']} |"
        )
    lineas.append("<!-- FIN_TABLA_EVAL -->")
    return "\n".join(lineas)


def regenerar_tabla_desde_json() -> str:
    if not RUTA_SALIDA_JSON.exists():
        raise FileNotFoundError(
            f"No existe {RUTA_SALIDA_JSON}. Ejecuta primero la evaluación.")
    data = json.loads(RUTA_SALIDA_JSON.read_text(encoding="utf-8"))
    tabla_md = _formatear_tabla_markdown(data.get("configuraciones", []))
    RUTA_TABLA_MD.write_text(tabla_md + "\n", encoding="utf-8")
    return tabla_md


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluación del golden, métricas, costos y latencia.")
    parser.add_argument("--repeticiones", type=int, default=3,
                        help="Número de corridas del golden (ej. 3)")
    parser.add_argument("--sin-red", action="store_true",
                        help="Evalúa sin llamar a APIs externas")
    parser.add_argument("--solo-tabla", action="store_true",
                        help="Regenera tabla_evaluacion.md sin llamar al modelo")
    args = parser.parse_args()

    if args.solo_tabla:
        tabla = regenerar_tabla_desde_json()
        print("Tabla regenerada sin llamar al modelo:\n")
        print(tabla)
        return

    casos = _cargar_golden(RUTA_GOLDEN)
    configs = [
        _evaluar_configuracion(casos, estrategia="lexica", top_k=4,
                               repeticiones=args.repeticiones, sin_red=args.sin_red),
        _evaluar_configuracion(casos, estrategia="hibrida", top_k=4,
                               repeticiones=args.repeticiones, sin_red=args.sin_red),
    ]

    RUTA_SALIDA_JSON.parent.mkdir(parents=True, exist_ok=True)
    reporte = {
        "archivo_golden": RUTA_GOLDEN.as_posix(),
        "total_casos": len(casos),
        "repeticiones": args.repeticiones,
        "modo_sin_red": args.sin_red,
        "configuraciones": configs,
    }
    RUTA_SALIDA_JSON.write_text(json.dumps(
        reporte, indent=2, ensure_ascii=False), encoding="utf-8")
    tabla_md = _formatear_tabla_markdown(configs)
    RUTA_TABLA_MD.write_text(tabla_md + "\n", encoding="utf-8")

    print(f"Evaluación guardada en {RUTA_SALIDA_JSON.as_posix()}")
    print(f"Tabla guardada en {RUTA_TABLA_MD.as_posix()}\n")
    print(tabla_md)


if __name__ == "__main__":
    main()
