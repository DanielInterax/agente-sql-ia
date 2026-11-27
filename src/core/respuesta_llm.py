from pydantic import BaseModel, Field


class RespuestaLLM(BaseModel):
    """Contrato estandarizado de una respuesta generada por el LLM."""

    texto: str = Field(..., description="Respuesta generada por el modelo")
    proveedor: str = Field(...,
                           description="Proveedor que respondió: gemini o groq")
    modelo: str = Field(..., description="Nombre del modelo utilizado")
    tokens_entrada: int = Field(default=0, ge=0)
    tokens_salida: int = Field(default=0, ge=0)
    latencia_ms: float = Field(default=0.0, ge=0.0)
    costo_usd: float = Field(default=0.0, ge=0.0)
