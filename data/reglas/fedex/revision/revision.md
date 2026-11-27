====================================================================
NORMATIVA Y REGLAS DE AUDITORÍA T-SQL (EVALUACIÓN DE CODE REVIEW)
====================================================================

1. ENCABEZADO Y BASE DE DATOS ACTIVA
   - Todo script T-SQL debe incluir al inicio la instrucción explícita de uso de base de datos: USE [NOMBRE_BD] seguido de GO.
   - En caso de consultas a múltiples BDs en el mismo script, se debe declarar la instrucción USE [NOMBRE_BD] correspondiente antes de cada bloque.
   - Queda prohibido anteponer el nombre de la base de datos dentro de las consultas si la tabla o vista pertenece a la BD en ejecución (ejemplo prohibido: 'documentacion.dbo.ClienteExcepcion'; utilizar únicamente 'dbo.ClienteExcepcion').

2. NOMENCLATURA DE STORED PROCEDURES
   - Deben escribirse en notación camelCase y llevar nombres descriptivos de su contenido.
   - Es OBLIGATORIO iniciar el nombre con alguno de los siguientes verbos en minúscula seguidos de guion bajo (_):
     * add_   -> Para inserción de registros (ej. add_informacionFacturaCliente).
     * get_   -> Para consultar o devolver información (ej. get_informacionFacturaCliente).
     * set_   -> Para actualizar información (ej. set_informacionFacturaCliente).
     * delete_ -> Para eliminar información (ej. delete_informacionFacturaCliente).

3. NOMENCLATURA DE VARIABLES, PARÁMETROS Y TABLAS
   - Propiedades / Variables / Parámetros: Notación camelCase con nombres descriptivos (ej. @areaCalculada, @totalAportaciones).
   - Tablas Temporales (Variables de Tabla): Notación PascalCase identificadas con frases o verbos (ej. @RegistrosClientes).
   - Tablas y Columnas Físicas: Notación PascalCase sin abreviaturas (ej. RegistrosClientes).

4. USO OBLIGATORIO DE WITH (NOLOCK)
   - Todas las consultas de lectura mediante la instrucción SELECT deben incluir obligatoriamente el hint WITH (NOLOCK) en las tablas consultadas.

5. PROHIBICIÓN DE IF EXISTS
   - Queda PROHIBIDO el uso de la sentencia IF EXISTS(SELECT ... FROM ...) para realizar búsquedas o validación de existencia.
   - REGLA DE REEMPLAZO: Se debe declarar una variable numérica (ej. DECLARE @countRegistros INT = 0), ejecutar la suma/conteo mediante SELECT @countRegistros = COUNT(...) y posteriormente validar la condición evaluando dicha variable (ej. IF (@countRegistros > 0)).

6. ORDENAMIENTO DE RESULTADOS (ORDER BY)
   - Queda PROHIBIDO utilizar el índice o posición numérica de la columna en la cláusula ORDER BY (ejemplo prohibido: ORDER BY 1).
   - Debe especificarse siempre el nombre explícito de la columna (ej. ORDER BY NombreCliente ASC).

7. CRUCES EXPLÍCITOS ENTRE TABLAS (JOINS)
   - Queda PROHIBIDO realizar cruces de tablas utilizando comas en el FROM y condicionando el join dentro del WHERE.
   - Todos los cruces se deben realizar explícitamente con las cláusulas INNER JOIN, LEFT OUTER JOIN o RIGHT OUTER JOIN especificando sus condiciones en el ON.

8. CONTROL DE CURSORES Y TABLAS TEMPORALES FÍSICAS
   - Queda PROHIBIDO el uso de tablas temporales físicas o locales que inicien con signo de numeral (#TablaTemporales o ##TablaTemporales).
   - Queda PROHIBIDO el uso de CURSORES (CURSOR / FETCH NEXT / @@fetch_status).
   - Solución obligatoria: Utilizar siempre Variables de Tabla (@TablaTemporal).

9. PROHIBICIÓN DE CONSULTAS EMBEDDAS
   - No se deben utilizar ni permitir sentencias SQL embebidas dinámicamente en el código fuente.