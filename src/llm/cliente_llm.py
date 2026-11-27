import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
import httpx
from dotenv import load_dotenv
from src.core.respuesta_llm import RespuestaLLM

load_dotenv()

# Tarifas aproximadas de referencia (USD por 1 millón de tokens) para estimar costo
# Si cambias de modelo en .env, puedes ajustar estos valores de referencia
PRECIOS_POR_MILLON = {
    "gemini-3.5-flash-lite": {"input": 0.10, "output": 0.40},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "openai/gpt-oss-120b": {"input": 0.15, "output": 0.60},
    "llama-3.3-70b-versatile": {"input": 0.59, "output": 0.79},
}


def _estimar_costo_usd(modelo: str, tokens_in: int, tokens_out: int) -> float:
    """Calcula el costo estimado en USD a partir de tokens y tarifas de referencia."""
    tarifas = PRECIOS_POR_MILLON.get(modelo, {"input": 0.15, "output": 0.60})
    costo = (tokens_in / 1_000_000) * \
        tarifas["input"] + (tokens_out / 1_000_000) * tarifas["output"]
    return round(costo, 8)


def _registrar_log_llamada(registro: dict) -> None:
    """Guarda un evento en formato JSONL en LOG_PATH."""
    ruta_log = Path(os.getenv("LOG_PATH", "logs/llm_calls.jsonl"))
    ruta_log.parent.mkdir(parents=True, exist_ok=True)
    with ruta_log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def _llamar_gemini(prompt: str, sistema: str, timeout_s: float) -> tuple[str, str, int, int]:
    """Llama a la API REST de Gemini y devuelve (texto, modelo, tokens_in, tokens_out)."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Falta GEMINI_API_KEY en el entorno.")

    modelo = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

    payload: dict = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
    }
    if sistema:
        payload["systemInstruction"] = {"parts": [{"text": sistema}]}

    with httpx.Client(timeout=timeout_s) as client:
        resp = client.post(url, params={"key": api_key}, json=payload)
        if resp.status_code in (429, 500, 502, 503, 504):
            raise httpx.HTTPStatusError(
                f"Error transitorio Gemini ({resp.status_code})",
                request=resp.request,
                response=resp,
            )
        resp.raise_for_status()
        data = resp.json()

    candidatos = data.get("candidates", [])
    if not candidatos:
        raise RuntimeError("Gemini no devolvió candidatos en la respuesta.")

    partes = candidatos[0].get("content", {}).get("parts", [])
    texto = "".join(p.get("text", "") for p in partes if "text" in p).strip()
    if not texto:
        raise RuntimeError("Gemini devolvió una respuesta vacía.")

    uso = data.get("usageMetadata", {})
    tokens_in = int(uso.get("promptTokenCount", 0))
    tokens_out = int(uso.get("candidatesTokenCount", 0))
    return texto, modelo, tokens_in, tokens_out


def _llamar_groq(prompt: str, sistema: str, timeout_s: float) -> tuple[str, str, int, int]:
    """Llama a la API compatible con OpenAI de Groq y devuelve (texto, modelo, tokens_in, tokens_out)."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Falta GROQ_API_KEY en el entorno.")

    modelo = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
    url = "https://api.groq.com/openai/v1/chat/completions"

    mensajes = []
    if sistema:
        mensajes.append({"role": "system", "content": sistema})
    mensajes.append({"role": "user", "content": prompt})

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": modelo,
        "messages": mensajes,
        "temperature": 0.2,
    }

    with httpx.Client(timeout=timeout_s) as client:
        resp = client.post(url, headers=headers, json=payload)
        if resp.status_code in (429, 500, 502, 503, 504):
            raise httpx.HTTPStatusError(
                f"Error transitorio Groq ({resp.status_code})",
                request=resp.request,
                response=resp,
            )
        resp.raise_for_status()
        data = resp.json()

    opciones = data.get("choices", [])
    if not opciones:
        raise RuntimeError("Groq no devolvió opciones en la respuesta.")

    texto = opciones[0].get("message", {}).get("content", "").strip()
    if not texto:
        raise RuntimeError("Groq devolvió una respuesta vacía.")

    uso = data.get("usage", {})
    tokens_in = int(uso.get("prompt_tokens", 0))
    tokens_out = int(uso.get("completion_tokens", 0))
    return texto, modelo, tokens_in, tokens_out


PROVEEDORES = {
    "gemini": _llamar_gemini,
    "groq": _llamar_groq,
}


def generar_respuesta_llm(prompt: str, sistema: str = "") -> RespuestaLLM:
    """Ejecuta el prompt con reintentos y proveedores de respaldo, registrando logs."""
    primary = os.getenv("PRIMARY", "gemini").strip().lower()
    fallbacks_raw = os.getenv("FALLBACKS", '["groq"]').strip()
    timeout_s = float(os.getenv("TIMEOUT_S", "30"))
    max_retries = int(os.getenv("MAX_RETRIES", "3"))

    try:
        fallbacks = json.loads(fallbacks_raw)
        if not isinstance(fallbacks, list):
            fallbacks = ["groq"]
    except Exception:
        fallbacks = ["groq"]

    cadena_proveedores = [primary] + [p.strip().lower()
                                      for p in fallbacks if p.strip().lower() != primary]
    ultimo_error: Exception | None = None

    for proveedor in cadena_proveedores:
        fn_proveedor = PROVEEDORES.get(proveedor)
        if not fn_proveedor:
            continue

        for intento in range(1, max_retries + 1):
            inicio = time.perf_counter()
            try:
                texto, modelo, t_in, t_out = fn_proveedor(
                    prompt, sistema, timeout_s)
                latencia_ms = round((time.perf_counter() - inicio) * 1000, 2)
                costo = _estimar_costo_usd(modelo, t_in, t_out)

                _registrar_log_llamada(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "proveedor": proveedor,
                        "modelo": modelo,
                        "intento": intento,
                        "estado": "ok",
                        "tokens_entrada": t_in,
                        "tokens_salida": t_out,
                        "latencia_ms": latencia_ms,
                        "costo_usd": costo,
                    }
                )

                return RespuestaLLM(
                    texto=texto,
                    proveedor=proveedor,
                    modelo=modelo,
                    tokens_entrada=t_in,
                    tokens_salida=t_out,
                    latencia_ms=latencia_ms,
                    costo_usd=costo,
                )
            except Exception as exc:
                ultimo_error = exc
                latencia_ms = round((time.perf_counter() - inicio) * 1000, 2)
                _registrar_log_llamada(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "proveedor": proveedor,
                        "intento": intento,
                        "estado": "error",
                        "error": str(exc),
                        "latencia_ms": latencia_ms,
                        "costo_usd": 0.0,
                    }
                )
                # Pausa corta antes de reintentar (1s, 2s, etc.)
                if intento < max_retries:
                    time.sleep(min(2.0 * intento, 5.0))

    raise RuntimeError(
        f"Todos los proveedores fallaron. Último error: {ultimo_error}")
