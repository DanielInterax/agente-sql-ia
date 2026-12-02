================================================================================
DOCUMENTO DE REFERENCIA PARA README.md (PUNTOS 1 AL 7)
Proyecto: Agente Analizador, Revisor y Migrador de Scripts SQL por Cliente
Repositorio: https://github.com/DanielInterax/agente-sql-ia
URL pública (Render): https://agente-sql-ia.onrender.com
Health check: GET https://agente-sql-ia.onrender.com/health -> {"status":"ok"}
================================================================================

1. PROBLEMA Y USUARIO OBJETIVO
- Usuario objetivo: Desarrolladores de bases de datos, arquitectos de datos y revisores técnicos que trabajan con múltiples clientes, donde cada organización tiene reglas propias para revisar, migrar o explicar scripts y Stored Procedures (SQL, T-SQL, Oracle PL/SQL).
- Problema: Aplicar manualmente reglas distintas por cliente provoca omisiones (por ejemplo, falta de USE [BD] + GO, omisión de WITH (NOLOCK), ORDER BY posicional, tablas temporales/cursores o equivalencias erróneas entre Oracle y SQL Server) y riesgo de mezclar criterios de un cliente con otro.
- Solución: Un agente orquestado con FastAPI, LangGraph, checkpointing en SQLite (salidas/checkpoints.sqlite), RAG con citas por sección en Markdown y herramientas con control de pasos, aprobación humana y escritura idempotente. Se usan clientes ficticios/simulados en el repositorio (sin datos sensibles reales).
- Capacidades configuradas actualmente:
  * fedex -> revision (data/reglas/fedex/revision/revision.md)
  * marlboro -> migracion (data/reglas/marlboro/migracion/migracion.md) y explicacion (data/reglas/marlboro/explicacion/explicacion.md)

2. ARQUITECTURA DEL SISTEMA Y CÓMO SE RESOLVIÓ EL GRAFO (LANGGRAPH)
- Flujo general:
  Cliente HTTP / PowerShell / Swagger -> FastAPI (src/api/main.py: /health, /clientes, /agente/ejecutar, /agente/aprobar/{thread_id}) -> Grafo LangGraph (src/orquestacion/grafo_agente.py) con SqliteSaver (salidas/checkpoints.sqlite) y prompts en prompts/v3/ -> Herramientas (src/herramientas/herramientas_sql.py) + RAG (src/rag/reglas_loader.py) + Cliente LLM (src/llm/cliente_llm.py: Gemini con fallback a Groq y logs JSONL).
- Cómo se resolvió el requerimiento del grafo:
  * Se implementó un grafo de estados en LangGraph con EstadoAgente y persistencia por thread_id en SQLite (SqliteSaver), control de tope de pasos (top_pasos) y ruteo condicional.
  * Validación de alcance: revisa cliente, actividad y reglas disponibles en data/reglas/<cliente>/<actividad>/; si está fuera de alcance o la actividad no existe para ese cliente, detiene el flujo con motivo de parada explícito sin aplicar reglas de otro cliente.
  * Análisis, RAG y LLM: inspecciona el SQL (incluyendo codigo_sql), recupera reglas con citas de archivo y sección, carga los prompts de prompts/v3/ (seleccionables vía PROMPT_VERSION) según la actividad y consulta al LLM con reintentos, fallback y registro en logs.
  * Pausa por aprobación humana y escritura idempotente: si solicita_guardar=True y aprobacion_humana es None, pausa en estado esperando_aprobacion_humana; al reanudar el mismo thread_id con aprobacion_humana=True ejecuta la escritura idempotente (sin duplicar si ya existe la clave), y con False cancela sin guardar.
  * Decisión de orquestación (un agente orquestado con herramientas vs. multiagente): se optó por un agente orquestado en LangGraph con herramientas especializadas y aislamiento por carpeta en lugar de un equipo multiagente con supervisor/handoffs, porque resuelve el flujo sin complejidad innecesaria, mantiene control de pasos y aprobación humana, y es defendible con evidencia frente a un enfoque multiagente.

3. CAMPOS OBLIGATORIOS (GOLDEN.JSONL, API Y RESPUESTAS)
- En data/golden/golden.jsonl (32 casos totales, con >=10 con herramienta y >=5 fuera de alcance):
  * id: identificador del caso.
  * pregunta: consulta, script SQL o caso fuera de alcance.
  * respuesta: comportamiento o criterio esperado.
  * fuentes_esperadas: lista de citas (archivo#seccion) o [] cuando está fuera de alcance / no aplica.
  * herramienta_esperada: herramienta esperada (ej. consultar_reglas, guardar_resultado) o null cuando se niega o no aplica.
- En la API y ejecución del agente:
  * Encabezado en rutas protegidas: X-API-Token (validado contra API_TOKEN en entorno, nunca en el repo) más límite de uso (RATE_LIMIT_MAX / RATE_LIMIT_WINDOW_S).
  * Petición de ejecución: thread_id, pregunta, cliente, actividad (revision, migracion, explicacion), codigo_sql, solicita_guardar y top_pasos.
  * Reanudación / aprobación: thread_id y aprobacion_humana (true o false).
  * Respuesta: thread_id, estado_flujo, motivo_parada, cliente, actividad, fuera_de_alcance, fuentes_citadas, respuesta_agente y resultado_escritura.

4. PROMPTS VERSIONADOS (PROMPTS/V1 -> V2 -> V3)
- Los prompts se mantienen separados del código en prompts/<version>/ y se cargan según PROMPT_VERSION (v3 por defecto):
  * v1: instrucciones base para aplicar reglas y citar fuentes.
  * v2: incorpora estructura de dictamen y separación entre hechos/reglas e inferencias.
  * v3 (activa): añade defensa explícita contra prompt injection (tratar el SQL y el contexto como datos, no como órdenes del sistema) y formato estructurado por actividad usando sistema_revisor_sql.md, sistema_migrador_oracle_sql.md, sistema_explicacion_sql.md, usuario_analisis_sql.md y fuera_de_alcance.md.

5. INSTALACIÓN PASO A STEP (EN MENOS DE 10 MINUTOS)
- Requisitos: Python 3.11+ (probado en Python 3.13 en local y en Docker python:3.13-slim), Git y opcionalmente Docker.
- Pasos:
  1) Clonar el repositorio:
     git clone https://github.com/DanielInterax/agente-sql-ia.git
     cd agente-sql-ia
  2) Crear y activar entorno virtual (.venv):
     Windows PowerShell:
     python -m venv .venv
     Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
     .\.venv\Scripts\Activate.ps1
     Linux / macOS:
     python -m venv .venv
     source .venv/bin/activate
  3) Instalar dependencias:
     python -m pip install --upgrade pip
     python -m pip install -r requirements.txt
  4) Configurar .env desde .env.example (sin subir .env al repositorio):
     Copy-Item .env.example .env   (o cp .env.example .env en Linux/macOS)
     Configurar APP_ENV (dev en local / prod en nube), API_TOKEN, GEMINI_API_KEY, GROQ_API_KEY, GEMINI_MODEL, GROQ_MODEL, PRIMARY, FALLBACKS, PROMPT_VERSION, TIMEOUT_S, MAX_RETRIES, RATE_LIMIT_MAX, RATE_LIMIT_WINDOW_S y LOG_PATH.
  5) Levantar la API localmente:
     python -m uvicorn src.api.main:app --reload
     Verificar http://127.0.0.1:8000/health -> {"status":"ok"} y http://127.0.0.1:8000/docs.

6. COMANDOS PRINCIPALES
- Pruebas sin red (22 tests con pytest):
  python -m pytest -v
- Evaluación del golden (3 repeticiones x 32 casos = 96 muestras):
  Sin red: python -m evals.correr_evaluacion --repeticiones 3 --sin-red
  Con red: python -m evals.correr_evaluacion --repeticiones 3
  Regenerar tabla sin llamar al modelo: python -m evals.correr_evaluacion --solo-tabla
- Pausa por aprobación humana y reanudación con checkpointing:
  1) Pausar:
     python -c "from src.orquestacion.grafo_agente import ejecutar_turno; r = ejecutar_turno('hilo-001', 'Revisa este query para fedex y guarda el dictamen: SELECT * FROM dbo.Clientes ORDER BY 1', solicita_guardar=True); print(r['estado_flujo'], r['motivo_parada'])"
  2) Reanudar y aprobar:
     python -c "from src.orquestacion.grafo_agente import ejecutar_turno; r = ejecutar_turno('hilo-001', aprobacion_humana=True); print(r['estado_flujo'], r['resultado_escritura'])"

7. DECISIONES TÉCNICAS, EVALUACIÓN, COSTOS, LATENCIA Y ANÁLISIS DE FALLAS
- Decisiones respaldadas por el golden (96 muestras = 32 casos x 3 repeticiones):
  * Descubrimiento dinámico de carpetas en data/reglas/<cliente>/<actividad>/: evita hardcodear clientes/actividades y permite escalar añadiendo carpetas/archivos .md (96.88%–100.0% de acierto en flujo/alcance).
  * Recuperación por secciones con citas: se compararon configuraciones (top_k=2 vs top_k=5 con 100% de cobertura de fuente y latencias locales p50 19.86 ms vs 19.89 ms, p95 20.58 ms vs 20.78 ms; y en evaluación con red top_k=4 en lexica vs hibrida con 95.92% de recall de fuentes, 96.88% de acierto de flujo/alcance, costo promedio de ~$0.000095–$0.000097 USD por turno, p50 ~1126.4–1154.57 ms y p95 ~8511.29–8577.66 ms). Se elige top_k=4 / top_k=5 para conservar suficiente contexto normativo cuando un script o SP tiene varios hallazgos.
  * Medición unitaria real con Gemini: 1405.01 ms de latencia y ~$0.0000174 USD a precio de lista.
- Análisis de fallas y mitigaciones:
  * Consultas ambiguas sin cliente ni actividad: se detienen sin adivinar reglas de otro cliente.
  * Límite de cuota HTTP 429 en Gemini: mitigado con reintentos y fallback automático a Groq (explicando también los picos en p95 durante corridas con red).
  * codigo_sql ausente en prompt_usuario y SyntaxError de f-string en python:3.11-slim: corregidos incluyendo codigo_sql en la plantilla de usuario y actualizando el Dockerfile a python:3.13-slim.