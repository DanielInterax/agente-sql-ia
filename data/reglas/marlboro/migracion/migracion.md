========================================
========== Listado de reglas ===========
========================================

Documento: Reglas generales para migracion de Oracle a SQL Server
Alcance: SP, funciones, queries, DDL, indices, constraints, jobs y validacion.
Objetivo: establecer criterios reutilizables para cualquier base de datos o
schema que requiera una migracion empresarial de Oracle a SQL Server.


========================================
1. Principios generales de fidelidad
========================================

1.- La prioridad principal debe ser conservar el comportamiento funcional de
Oracle, no producir el SQL Server mas corto o mas "moderno".

2.- La migracion debe permitir que un humano compare el objeto Oracle original
contra el objeto SQL Server y reconozca el mismo flujo logico.

3.- Mantener el orden general de procesos, validaciones, cursores, queries,
inserts, updates, deletes y manejo de errores cuando ese orden ayude a entender
o preservar el comportamiento.

4.- No simplificar logica rara, redundante o aparentemente innecesaria sin
confirmar que no tiene efecto observable.

5.- No convertir automaticamente codigo procedural Oracle a codigo set-based si
la logica depende de estado por fila, orden de ejecucion, errores por fila o
efectos secundarios intermedios.

6.- Si se cambia la forma tecnica de una implementacion por limitacion de SQL
Server, documentar la razon en un comentario breve y cercano a la decision.

7.- Copiar los comentarios Oracle relevantes cuando expliquen reglas de negocio,
filtros, codigos de proceso, decisiones fiscales, auditoria o validaciones.

8.- No saturar el SQL Server con comentarios nuevos. Agregar comentarios solo
cuando aclaren una decision de migracion o una diferencia real entre motores.

9.- Evitar comentarios nuevos dentro de zonas donde puedan mezclarse o
confundirse con comentarios de negocio heredados de Oracle.

10.- Separar claramente reglas de negocio de ajustes tecnicos de migracion.

11.- No cambiar nombres funcionales de parametros, variables importantes o
columnas si eso dificulta comparar Oracle contra SQL Server.

12.- Usar nombres claros para objetos migrados. Evitar prefijos internos de
bloque, lote o archivo en el nombre final del objeto.

13.- Para ejemplos genericos de nombres, preferir formas como:
procedure_NOMBRE_PROCESO, function_NOMBRE_FUNCION, job_NOMBRE_JOB.

14.- Si Oracle tiene paquetes, conservar el nombre del paquete en el nombre del
objeto SQL Server cuando sea necesario para evitar ambiguedad.

15.- Si Oracle tiene sobrecarga de procedimientos o funciones, SQL Server debe
usar nombres distintos, explicitos y documentados.

16.- Distinguir siempre entre equivalencia sintactica, equivalencia de metadata
y equivalencia funcional. Que compile no significa que sea equivalente.

17.- En cada migracion, identificar entradas, salidas, efectos secundarios,
tablas afectadas, logs, excepciones y comportamiento transaccional.

18.- No asumir que una diferencia de motor es inofensiva. Revisar especialmente
fechas, NULL, cadenas vacias, conversiones, redondeos, ordenamiento y errores.

19.- Cuando una rutina devuelva resultados a una aplicacion, conservar forma,
orden y significado de columnas tanto como sea posible.

20.- Cuando no sea posible conservar una superficie exactamente igual, crear una
convencion estable y documentada para que las aplicaciones sepan como consumirla.


========================================
2. Tabla general de equivalencias de tipos
========================================

21.- Usar la siguiente tabla como punto de partida. Ajustar solo cuando el dato
real, la aplicacion o una regla de negocio justifiquen otra decision.

Oracle                         SQL Server recomendado
-----------------------------  ---------------------------------------------
NUMBER(p,s)                    numeric(p,s)
NUMBER(p,0)                    numeric(p,0)
NUMBER sin precision           revisar caso por caso
FLOAT                          float, revisando precision esperada
BINARY_FLOAT                   real
BINARY_DOUBLE                  float
VARCHAR2(n CHAR)               nvarchar(n), opcion conservadora
VARCHAR2(n BYTE)               varchar(n), si contenido/collation lo permite
NVARCHAR2(n)                   nvarchar(n)
CHAR(n CHAR)                   nchar(n), si se requiere Unicode
CHAR(n BYTE)                   char(n), si son codigos fijos no Unicode
CLOB                           nvarchar(max)
NCLOB                          nvarchar(max)
BLOB                           varbinary(max)
RAW(n)                         varbinary(n)
LONG                           nvarchar(max), si es texto
LONG RAW                       varbinary(max)
DATE                           datetime2(0)
TIMESTAMP(n)                   datetime2(n)
TIMESTAMP WITH TIME ZONE       datetimeoffset(n)
XMLTYPE                        xml, si el contenido es XML valido
ROWID                          no tiene equivalente directo

22.- NUMBER(p,s) debe conservar precision y escala con numeric(p,s), salvo que
exista una razon explicita para cambiarlo.

23.- NUMBER(p,0) no debe convertirse automaticamente a int, bigint o bit. Primero
confirmar rango, uso y valores reales.

24.- NUMBER(1,0) no debe convertirse automaticamente a bit, porque muchas bases
usan 0/1/2 u otros codigos numericos.

25.- NUMBER sin precision debe revisarse caso por caso. No inferir a ciegas una
precision por comodidad.

26.- Oracle DATE guarda fecha y hora hasta segundos; por eso la equivalencia
conservadora es datetime2(0), no date.

27.- Oracle TIMESTAMP(n) debe mapearse a datetime2(n) cuando no hay zona horaria.

28.- TIMESTAMP WITH TIME ZONE debe mapearse a datetimeoffset(n) si la zona horaria
es parte del contrato.

29.- Para VARCHAR2(n CHAR), nvarchar(n) es la opcion conservadora si se requiere
preservar Unicode sin depender de collation UTF-8.

30.- Para VARCHAR2(n BYTE), varchar(n) puede ser correcto si el contenido real y
la collation de SQL Server lo permiten.

31.- CHAR fijo debe revisarse con cuidado porque los espacios de relleno pueden
afectar comparaciones, reportes y llaves.

32.- CLOB y NCLOB deben mapearse a nvarchar(max) cuando contienen texto.

33.- BLOB debe mapearse a varbinary(max), salvo que la logica lo convierta a XML
o texto de forma explicita.

34.- RAW(n) debe mapearse a varbinary(n).

35.- XMLTYPE puede mapearse a xml, pero solo si el contenido es XML valido y las
queries pueden adaptarse a XQuery de SQL Server.

36.- ROWID no se debe "inventar". Si Oracle lo usa para actualizar una fila exacta,
SQL Server necesita una llave real, una llave natural, una tabla temporal con
RowId, o una estrategia documentada.


========================================
3. Reglas para DDL, tablas y metadata
========================================

37.- Crear primero schemas, tablas, columnas, tipos, NULL/NOT NULL y defaults
basicos.

38.- Crear foreign keys, indices, triggers y jobs despues de tener la estructura
base.

39.- Preservar nullability original de Oracle, salvo ajuste aprobado.

40.- Preservar defaults simples, incluyendo numericos, cadenas y fechas.

41.- Traducir defaults de fecha de Oracle a expresiones SQL Server equivalentes,
por ejemplo SYSDATE a SYSDATETIME() o GETDATE() segun precision requerida.

42.- No convertir automaticamente secuencias Oracle a identity. Si el codigo
Oracle usa SEQ.NEXTVAL de forma visible, preferir SQL Server SEQUENCE.

43.- Preservar primary keys y unique constraints.

44.- Revisar unique constraints con columnas nullable, porque Oracle y SQL Server
no tratan NULL igual.

45.- Para imitar unique nullable de Oracle, usar indices unicos filtrados cuando
sea necesario.

46.- Preservar ON DELETE CASCADE cuando sea parte del DDL Oracle.

47.- No activar constraints que estaban deshabilitados en Oracle sin aprobacion.

48.- Si una foreign key se crea deshabilitada o no confiable, documentar el motivo
y no tratarla como validacion completa de integridad.

49.- Crear indices no constraint despues de las llaves principales y unicas para
evitar duplicidades.

50.- No crear indices por reflejo si ya existe una PK, UK o indice equivalente.

51.- Revisar indices function-based de Oracle. En SQL Server pueden requerir
columna computada, indice filtrado o reescritura sargable de la query.

52.- Preservar comentarios de negocio de tablas y columnas mediante extended
properties o una estrategia documental equivalente.

53.- No dejar comentarios de Oracle perdidos en archivos externos si SQL Server
puede conservarlos como metadata util.

54.- Si el DDL Oracle contiene grants, no copiarlos literalmente sin revisar el
modelo de seguridad destino.

55.- Si existen synonyms, database links o referencias externas, definir una
estrategia explicita: tabla local, vista, synonym, linked server, ETL o exclusion.

56.- Si existen tipos especiales, triggers, materialized views o objetos no
equivalentes, tratarlos como decisiones separadas, no como conversion automatica.


========================================
4. Reglas para queries
========================================

57.- Traducir NVL(expr, valor) a ISNULL(expr, valor) cuando hay dos argumentos y
se acepta la precedencia de tipos de ISNULL.

58.- Traducir NVL o expresiones con mas flexibilidad de tipos a COALESCE cuando
convenga preservar evaluacion multiargumento o estandar SQL.

59.- Traducir DECODE a CASE.

60.- Traducir CASE Oracle a CASE SQL Server conservando orden de condiciones.

61.- Traducir ROWNUM segun el caso: TOP, ROW_NUMBER() u OFFSET/FETCH.

62.- No usar TOP sin ORDER BY cuando el orden afecte resultados esperados.

63.- Preservar ORDER BY cuando alimenta cursores, paginacion, TOP, reportes o
cualquier salida visible.

64.- Traducir TO_CHAR(fecha, formato) a CONVERT/FORMAT solo si se requiere salida
formateada.

65.- Para filtros por fecha, evitar funciones sobre la columna si se puede usar
rango: fecha >= inicio AND fecha < fin.

66.- Traducir TO_DATE(cadena, formato) a TRY_CONVERT o CONVERT con estilo cuando
el formato sea claro.

67.- Usar CONVERT estricto si Oracle hubiera fallado ante un dato invalido.

68.- Usar TRY_CONVERT solo si se desea conservar un flujo tolerante o filtrar
valores invalidos sin abortar.

69.- REGEXP_LIKE debe traducirse con LIKE, PATINDEX, CHARINDEX, TRY_CONVERT,
XQuery, CLR o validacion externa segun el patron real.

70.- No reemplazar expresiones regulares complejas por LIKE si cambia el conjunto
de filas.

71.- Traducir LTRIM/RTRIM/TRIM revisando diferencias de caracteres eliminados.

72.- Si Oracle elimina ceros a la izquierda con LTRIM(campo,'0'), reproducirlo
explicitamente; SQL Server LTRIM no recibe el mismo segundo argumento en todas las
versiones.

73.- Recordar que Oracle trata '' como NULL; SQL Server distingue cadena vacia de
NULL.

74.- Usar NULLIF(campo, '') cuando una cadena vacia deba comportarse como NULL.

75.- Revisar comparaciones de texto por espacios finales. Oracle y SQL Server
pueden comportarse diferente segun tipo y collation.

76.- Revisar sensibilidad a mayusculas, acentos y ancho de caracteres segun la
collation destino.

77.- Evitar conversiones implicitas en joins y filtros. Hacer conversiones
explicitas para que el comportamiento sea visible.

78.- Cuando se compare numero contra texto porque Oracle lo hacia implicitamente,
definir si SQL Server debe fallar, filtrar o convertir de forma tolerante.

79.- Preservar DISTINCT, GROUP BY, HAVING y agregados con cuidado. Cambiar un
GROUP BY puede cambiar el comportamiento de no filas.

80.- En SUM, COUNT, AVG y otros agregados, revisar el resultado cuando no hay
filas. NULL y 0 no son intercambiables.

81.- Si Oracle usa SELECT INTO y espera error con cero o muchas filas, SQL Server
debe reproducir ese comportamiento cuando sea observable.

82.- Si Oracle ignora NO_DATA_FOUND o TOO_MANY_ROWS, SQL Server debe reproducir
esa tolerancia, no convertirla automaticamente en error fatal.

83.- Para XML, preservar namespaces, orden y limite de nodos cuando el resultado
sea visible.

84.- No cambiar UNION por UNION ALL, ni UNION ALL por UNION, sin confirmar efecto
en duplicados.

85.- Cuidar NOT IN con NULL. Puede comportarse de forma distinta o sorpresiva; a
menudo NOT EXISTS es mas explicito.


========================================
5. Reglas para stored procedures
========================================

86.- Preservar la firma logica: parametros IN, OUT, IN OUT, defaults y tipos.

87.- Parametros OUT de Oracle deben migrarse a parametros OUTPUT cuando el caller
necesite recibir esos valores.

88.- Si Oracle devuelve SYS_REFCURSOR, SQL Server puede devolver un resultset
directo, pero la decision debe ser estable para la aplicacion consumidora.

89.- Preservar codigos de estado, contadores, mensajes, logs y salidas visibles.

90.- Traducir EXCEPTION WHEN a TRY...CATCH.

91.- En CATCH, conservar si Oracle tragaba el error, lo registraba, hacia rollback,
hacia commit o lo propagaba.

92.- No agregar THROW al final si Oracle no propagaba el error, salvo decision
explicita.

93.- No ocultar errores si Oracle los propagaba.

94.- Revisar COMMIT y ROLLBACK internos de Oracle antes de eliminarlos o
normalizarlos.

95.- Si SQL Server no reproduce COMMIT interno por seguridad transaccional,
documentar esa diferencia.

96.- SET XACT_ABORT debe elegirse por comportamiento deseado. No usarlo como
plantilla ciega.

97.- Si se requiere continuar despues de errores por fila, XACT_ABORT normalmente
debe permitir TRY...CATCH granular.

98.- BULK COLLECT puede traducirse a lotes, tablas temporales, cursores o queries
set-based segun el comportamiento requerido.

99.- FORALL SAVE EXCEPTIONS debe traducirse a procesamiento por fila o por lote
con captura de error individual cuando los errores por fila sean observables.

100.- Si Oracle continua tras errores parciales, SQL Server tambien debe continuar
cuando esa continuidad sea parte del negocio.

101.- Si Oracle registra errores individuales, conservar tabla, mensaje,
identificador y granularidad tanto como sea viable.

102.- Si Oracle usa cursores por una razon de estado acumulado, no reemplazar por
un solo UPDATE/INSERT set-based sin probar equivalencia.

103.- Usar cursores LOCAL FAST_FORWARD cuando se requiera recorrer filas sin
actualizar por cursor.

104.- Usar cursores STATIC o materializar datos si Oracle trabajaba sobre una
fotografia estable mientras el procedimiento insertaba o actualizaba tablas.

105.- Si Oracle usa variables de package, decidir como migrarlas: constantes
locales, tablas de configuracion, parametros o estado persistente.

106.- Conservar constantes de negocio del package como variables o constantes
locales claramente nombradas.

107.- Si un procedure privado de package debe existir en SQL Server, nombrarlo de
forma clara y limitar su uso por convencion.

108.- Si una rutina Java o externa llama objetos por nombre, preservar nombres o
crear wrappers compatibles.

109.- Evitar MERGE si la logica Oracle tiene ramas con efectos secundarios
distintos o si se requiere captura de errores por fila.

110.- Si se usa MERGE, validar concurrencia, duplicados y comportamiento ante
multiples coincidencias.

111.- Mantener las validaciones de parametros de Oracle. Si Oracle aceptaba
valores raros, documentar si SQL Server los conserva o los restringe.

112.- No truncar mensajes de error con LEFT/SUBSTRING salvo que Oracle tambien lo
haga o que la columna destino lo requiera.

113.- Si Oracle usaba SUBSTR con longitud especifica para logs, usar la misma
longitud en SQL Server cuando se busque fidelidad.

114.- Preservar orden de llamadas entre subprocedimientos.

115.- Preservar side effects intermedios si otros procesos pueden observarlos.


========================================
6. Reglas para funciones
========================================

116.- Separar funciones puras de rutinas con efectos secundarios.

117.- No migrar como scalar UDF una funcion Oracle que haga INSERT, UPDATE,
DELETE, MERGE, COMMIT o ROLLBACK.

118.- Si una funcion Oracle modifica datos o controla transacciones, migrarla a
stored procedure con parametros OUTPUT o resultset.

119.- Preservar el valor de retorno exacto, incluyendo NULL, 0, cadena vacia y
valores default.

120.- En funciones de limpieza de texto, aplicar NULLIF(resultado, '') si Oracle
hubiera terminado en NULL por cadena vacia.

121.- En funciones de agregacion, revisar cuidadosamente si no filas devuelve
NULL o 0.

122.- SUM sin GROUP BY normalmente devuelve una fila con NULL si no hay datos.

123.- Una consulta agrupada puede devolver cero filas; si Oracle manejaba eso con
excepcion o default, SQL Server debe reproducirlo.

124.- No marcar una funcion SQL Server como deterministica o usar computed columns
sin validar que realmente lo sea.

125.- Evitar funciones escalares costosas en filtros masivos si se puede usar una
forma set-based equivalente sin cambiar resultados.

126.- Si se migra una funcion usada por muchas queries, validar rendimiento ademas
de equivalencia.

127.- Si la funcion Oracle dependia de NLS settings, formato de fecha, idioma o
separadores decimales, fijar explicitamente la equivalencia en SQL Server.

128.- Si una funcion Oracle usaba paquetes internos del motor, crear una funcion
equivalente solo para el comportamiento realmente usado.


========================================
7. Reglas para secuencias e identificadores
========================================

129.- SEQ.NEXTVAL debe migrarse normalmente a NEXT VALUE FOR nombre_secuencia.

130.- Preservar START WITH, INCREMENT BY, MINVALUE, MAXVALUE y CYCLE cuando sean
compatibles.

131.- CACHE/NO CACHE debe revisarse por rendimiento y riesgo de gaps.

132.- No prometer ausencia de gaps en secuencias si Oracle tampoco la garantizaba.

133.- Si el identificador se arma concatenando fecha + secuencia + padding,
reproducir el formato exacto.

134.- Para LPAD(numero,n,'0'), usar RIGHT(REPLICATE('0',n) + valor, n) o funcion
equivalente.

135.- Tras carga de datos, validar que secuencias nuevas no colisionen con MAX(id)
existente.

136.- Si se decide usar identity en vez de sequence, documentar por que no cambia
el contrato de negocio ni la aplicacion.


========================================
8. Reglas para tablas temporales y staging
========================================

137.- Global temporary tables de Oracle no tienen equivalencia unica en SQL
Server; elegir segun alcance de sesion, transaccion y concurrencia.

138.- Para aislamiento por ejecucion, considerar tablas temporales locales (#).

139.- Para datos que deben sobrevivir o compartirse controladamente, considerar
staging permanente con una columna de aislamiento.

140.- Si se usa staging permanente, agregar llave de aislamiento como usuario,
session id, execution id o process id.

141.- Toda consulta, insert, update, delete o limpieza sobre staging compartido
debe filtrar por la llave de aislamiento.

142.- TRUNCATE sobre una GTT de Oracle no debe convertirse ciegamente a TRUNCATE
sobre tabla permanente de SQL Server.

143.- Cuando la tabla sea compartida, convertir TRUNCATE a DELETE filtrado por la
llave de aislamiento y por llaves de proceso cuando aplique.

144.- Crear indices sobre staging que empiecen por la llave de aislamiento si los
procesos siempre filtran por ella.

145.- Limpiar staging al inicio o final del proceso segun el comportamiento de
Oracle: ON COMMIT DELETE ROWS u ON COMMIT PRESERVE ROWS.


========================================
9. Reglas para jobs y schedulers
========================================

146.- DBMS_SCHEDULER debe migrarse a SQL Server Agent cuando la automatizacion
deba vivir dentro de SQL Server.

147.- Respetar estado habilitado/deshabilitado del job original.

148.- No activar jobs deshabilitados en Oracle sin aprobacion.

149.- Si Oracle tiene multiples fechas o reglas de calendario en un scheduler,
crear uno o varios schedules equivalentes en SQL Server Agent.

150.- El step del job debe ejecutar el procedure equivalente, no duplicar logica
del procedure dentro del job.

151.- Validar propietario, permisos, database context y credenciales del job.

152.- Si el job depende de paquetes, tablas externas o linked servers, documentar
esas dependencias antes de activarlo.

153.- Crear jobs de forma idempotente o con una politica clara de reemplazo.

154.- No ejecutar jobs automaticamente durante instalacion si eso puede modificar
datos antes de la validacion.


========================================
10. Reglas para XML, texto y binarios
========================================

155.- BLOB que Oracle convierte a XML debe migrarse con una conversion explicita a
xml solo si el contenido lo permite.

156.- Al migrar XML, preservar namespaces.

157.- Si Oracle buscaba texto dentro de XML como cadena, SQL Server puede requerir
CONVERT a texto o XQuery. Elegir segun equivalencia esperada.

158.- Si Oracle solo inspeccionaba una porcion del texto, reproducir ese limite si
puede afectar resultados.

159.- Para CLOB largos, revisar si la aplicacion espera Unicode completo.

160.- No convertir binarios a texto sin conocer encoding.

161.- Al migrar funciones de parsing, conservar errores esperados ante XML mal
formado o decidir explicitamente tolerancia.


========================================
11. Reglas para errores, logs y auditoria
========================================

162.- Preservar tablas de log y auditoria cuando formen parte del comportamiento
observable.

163.- Preservar codigos de proceso, modulos, estados y mensajes de negocio.

164.- ERROR_MESSAGE() y ERROR_LINE() pueden reemplazar parte de la informacion de
Oracle, pero no son identicos a FORMAT_ERROR_STACK.

165.- Si el texto exacto del error no es contrato, priorizar diagnostico util en
SQL Server.

166.- Si el texto exacto del log si es contrato, replicar longitud, prefijos,
orden y truncamiento del Oracle original.

167.- Si Oracle ignora errores de logging para devolver un estado controlado,
SQL Server debe hacer lo mismo cuando esa sea la regla del negocio.

168.- Si Oracle registra errores y continua, no abortar todo el proceso en SQL
Server salvo cambio aprobado.

169.- Si Oracle aborta con error, SQL Server debe propagar error de forma clara.

170.- Elegir numeros de error THROW/RAISERROR en un rango controlado y documentado.


========================================
12. Reglas para validacion
========================================

171.- Separar validacion sintactica, validacion de metadata, validacion de datos y
validacion funcional.

172.- Validacion sintactica: confirmar que scripts compilan o parsean.

173.- Validacion de metadata: comparar tablas, columnas, tipos, nullability,
defaults, PK, UK, FK, indices, constraints, sequences y comentarios.

174.- Validacion de datos: comparar conteos, NULL en columnas criticas, min/max,
sumas de importes y muestras por llaves.

175.- Validacion funcional: ejecutar procesos representativos y comparar salidas,
logs y side effects.

176.- No presentar una validacion sintactica como prueba de equivalencia
funcional.

177.- Para objetos dependientes, refrescar metadata del modulo cuando SQL Server
lo requiera.

178.- Validar idempotencia si los scripts pueden ejecutarse mas de una vez.

179.- Validar secuencias despues de cargar datos.

180.- Validar performance solo despues de confirmar equivalencia funcional basica.

181.- Para migraciones grandes, hacer entregas por bloques revisables.

182.- En cada bloque, registrar objetos incluidos, objetos excluidos y razones de
exclusion.

183.- Si una prueba no se pudo ejecutar por falta de datos, permisos o ambiente,
marcarla explicitamente como no ejecutada.

184.- No ocultar brechas conocidas bajo frases como "validado" o "listo" si solo
se comprobo una parte.


========================================
13. Reglas no convencionales recomendadas
========================================

185.- Ser fiel a Oracle puede ser mas importante que escribir SQL Server idiomatico
cuando la migracion busca continuidad operacional.

186.- Una rutina SQL Server mas larga puede ser mejor que una corta si preserva
errores, logs, orden y comportamiento por fila.

187.- No asumir que una "mejora" de performance es aceptable si cambia mensajes,
conteos, side effects o errores.

188.- Cuando exista duda entre equivalencia estricta y simplificacion, elegir
equivalencia estricta y dejar la optimizacion para una fase posterior.

189.- Si una regla rara de Oracle parece bug pero puede afectar datos, preservarla
o documentar explicitamente que se corrige.

190.- No fusionar funciones parecidas sin comparar no filas, NULL, defaults y
excepciones.

191.- No usar un unico patron de conversion para todas las rutinas. Cada objeto
debe clasificarse por comportamiento: lectura, escritura, reporte, carga, log,
job, funcion pura o rutina con side effects.

192.- Cuando SQL Server no puede reproducir una caracteristica de Oracle, usar una
alternativa clara y estable en lugar de una emulacion fragil.

193.- Los nombres finales deben ser legibles para operacion y soporte, no para el
orden interno de construccion de la migracion.

194.- Si se requiere apartarse de Oracle, la decision debe quedar cerca del codigo
o en una bitacora tecnica reusable.

195.- Las reglas de esta lista deben aplicarse con criterio: la equivalencia manda,
pero la seguridad operacional y la claridad para soporte tambien importan.

196.- Todas las variables y cursores deben ser declarados al inicio.

197.- No se deben cambiar nombres de variables a menos de que sea extrictamente necesario.
