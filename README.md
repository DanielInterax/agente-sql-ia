# Agente Analizador y Migrador de Scripts SQL por Cliente

Sistema de ingeniería de IA basado en **FastAPI**, **LangGraph** y **RAG sobre reglas en Markdown** que revisa, migra y explica scripts o procedimientos almacenados (`SQL` / `T-SQL` / `Oracle PL/SQL`) aplicando exclusivamente los estándares configurados por cliente y actividad.

---

## 1. Problema y usuario objetivo

* **Usuario:** Desarrolladores de bases de datos, arquitectos de datos y revisores técnicos que trabajan con múltiples clientes, donde cada organización exige convenciones distintas de desarrollo, revisión o migración de SQL.
* **Problema:** Aplicar manualmente decenas de reglas específicas por cliente propicia omisiones (ej. falta de `WITH (NOLOCK)`, uso de `ORDER BY` posicional, equivalencias erróneas de tipos entre Oracle y SQL Server) o confusión entre estándares de distintos clientes.
* **Solución:** Un agente orquestado que descubre dinámicamente qué actividades tiene habilitadas cada cliente según sus carpetas en `data/reglas/<cliente>/<actividad>/`, recupera las reglas aplicables con citas exactas, valida límites de alcance y solicita **aprobación humana** antes de persistir cualquier dictamen.

### Capacidades actuales configuradas
* **`fedex`**: `revision` (`data/reglas/fedex/revision/revision.md`)
* **`marlboro`**: `migracion` (`data/reglas/marlboro/migracion/migracion.md`) y `explicacion` (`data/reglas/marlboro/explicacion/explicacion.md`)

---

## 2. Arquitectura del sistema

```text
Usuario / Cliente HTTP (FastAPI: /health, /clientes, /agente/ejecutar, /agente/aprobar/{thread_id})
        │
        ▼
[Orquestación LangGraph + Checkpointing SQLite (salidas/checkpoints.sqlite)]
        │
        ├──► 1. Validar Alcance y Capacidades (data/reglas/<cliente>/<actividad>/*.md)
        │         └── Si no aplica o está fuera de alcance ──► Detiene con explicación clara
        │
        ├──► 2. Herramientas + RAG con Citas + Cliente LLM
        │         ├── herramienta_consultar_reglas (lectura y citas por sección)
        │         ├── herramienta_inspeccionar_sql (detección de motor y señales SQL)
        │         └── Cliente LLM (Primary: Gemini -> Fallback: Groq, reintentos y logs JSONL)
        │
        └──► 3. Pausa por Aprobación Humana (si solicita guardar dictamen)
                  ├── Aprobado (True)  ──► herramienta_guardar_dictamen (escritura idempotente)
                  └── Rechazado (False) ──► Cancela escritura sin modificar archivos

```

## 3. Instalación paso a paso (desde cero)

### Requisitos previos
* **Python 3.11+** instalado en el sistema (se recomienda usar entorno virtual).
* **Git** para clonar el repositorio.
* *(Opcional)* **Docker** si deseas construir y correr el contenedor con el `Dockerfile`.

### 1. Clonar el repositorio
```bash
git clone <URL_DE_TU_REPOSITORIO>
cd <NOMBRE_DE_TU_CARPETA>