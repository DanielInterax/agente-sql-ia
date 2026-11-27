from pydantic import BaseModel, Field


class ReglaRecuperada(BaseModel):
    """Representa un fragmento de regla recuperado con su cita."""

    fuente: str = Field(...,
                        description="Ruta del archivo y sección/regla citada")
    contenido: str = Field(...,
                           description="Texto de la regla o sección recuperada")
    puntaje: float = Field(
        default=0.0, ge=0.0, description="Relevancia calculada por coincidencia léxica o híbrida")


class ResultadoConsultaReglas(BaseModel):
    """Contrato de salida al consultar reglas para un cliente y actividad."""

    cliente: str
    actividad: str
    disponible: bool
    mensaje: str
    actividades_disponibles_cliente: list[str] = Field(default_factory=list)
    reglas: list[ReglaRecuperada] = Field(default_factory=list)
