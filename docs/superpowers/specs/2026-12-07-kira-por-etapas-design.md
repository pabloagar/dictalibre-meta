# Kira por etapas: escribir, revisar e integrar

Estado: diseño propuesto, no implementado. Fecha: 7 de diciembre de 2026.

## Intención

Hoy cada lectura que escribe Kira tiene que rehacerse a mano. Los relatos son fieles en general, pero oscurecen hechos, pierden la voz de Pablo y se leen como listas de datos. Por ejemplo, un hallazgo que Pablo dijo haber comprobado quedó como una atribución vaga, y un detalle que explicaba toda la anécdota se diluyó en una paráfrasis. (Los casos concretos están en el archivo privado.)

La causa principal es la forma de trabajo:

- Kira hace todo en una sola llamada. Recibe todas las reglas, toda la bóveda (Semanas, Proyectos, Conocimientos) y todas las transcripciones pendientes, y devuelve en un JSON el contenido completo de cada archivo que toca.
- Escribir el relato compite con copiar y reescribir notas enteras, y el contexto crece cada semana.
- Nunca ve un buen ejemplo.
- Las correcciones de Pablo se pierden.

El objetivo es que cada grabación llegue sola a Coppermind, bien narrada, sin pasos manuales, y que el sistema aprenda de lo que Pablo corrige.

## Objetivos

- Separar tres etapas: captura y transcripción (ya existe), elaboración del relato e integración en la bóveda.
- La etapa editorial se concentra en una sola grabación. Usa ejemplos aprobados y un contexto histórico breve y pertinente, sin cargar toda la bóveda.
- La integración hace cambios pequeños: inserta líneas, hitos y párrafos. No duplica ni borra historia.
- Se puede regenerar una lectura sola, sin tocar el resto.
- Las correcciones de Pablo se detectan solas y sirven de ejemplo para las siguientes grabaciones.
- Un control de calidad sencillo comprueba la fidelidad del relato y que no se pierda nada importante.
- Cada etapa puede usar un modelo distinto, elegido con una comparación medida.

## No objetivos

- No cambia la captura, la transcripción ni el texto de las transcripciones.
- No hay aprobación manual obligatoria: las lecturas llegan directo al archivo.
- No se regeneran automáticamente las lecturas antiguas.
- No cambia la pantalla del diario, salvo los mensajes de estado.

## Anti-objetivos (fracaso aunque funcione)

- Una plantilla narrativa rígida. Los subtítulos nacen del relato y la extensión depende de la grabación.
- Reescribir notas completas o perder hitos, párrafos o enlaces anteriores.
- Duplicar piezas al regenerar una lectura.
- Afirmar hechos, motivos o cifras que no están en la transcripción.
- Guardar texto personal de Pablo en el repositorio, que es público.

## Restricciones

- Repositorio público: el código y los prompts son genéricos. Ejemplos, correcciones, registros y comparaciones se leen o escriben en la bóveda o en `data/local/`, que está excluido de Git. Las pruebas usan textos sintéticos.
- Las reglas viven en `AGENTS.md` de la bóveda, que sigue siendo la fuente única. Cada etapa recibe solo las secciones que necesita, extraídas por encabezado.
- Se mantienen las garantías actuales de `diary_week.py`:
  - Validar destinos dentro de Semanas, Proyectos y Conocimientos.
  - Abortar si una nota cambió durante el análisis.
  - Escribir el enlace `[[Diario/nombre|Transcripción]]` de la semana al final, para que un trabajo interrumpido siga pendiente.
  - Una fuente es pendiente mientras ninguna semana la enlace.
- Kira no ejecuta herramientas ni lee archivos. Recibe texto y devuelve JSON, y el programa aplica los cambios.
- Cada grabación hace de 3 a 5 llamadas al modelo: escribir, revisar, integrar y, si hace falta, corregir y volver a revisar. Hoy se hace una por tanda. El costo sale de la cuota del plan de cada proveedor.

## Enfoques considerados

- **A. Dos etapas separadas dentro de Dicta Libre (elegido por Pablo).** Escritura enfocada por grabación, revisión automática y una integración que devuelve piezas pequeñas que el programa inserta. Es más código que hoy, pero cada pieza es simple, se puede probar sola y separa la calidad de la escritura de la mecánica del archivo.
- **B. Una sola llamada por grabación** que devuelva la lectura y las piezas. Requiere menos código, pero la escritura vuelve a competir con la integración, que es el problema actual.
- **C. Agente libre en la bóveda** (Codex o Claude con el conector de Obsidian, editando directamente). Requiere poco código, pero no garantiza cambios incrementales, ausencia de duplicados ni que la revisión se haga siempre.

## Diseño

### Flujo

```
Diario/<id>.md (transcripción, ya existe)
   │
   ▼
1. Escribir        una grabación → relato, lectura de Kira, título, temas y notas relacionadas
   │
   ▼
2. Revisar         comprobaciones del programa + revisión del modelo → como máximo una corrección
   │
   ▼
   Semanas/<Título>.md   (el programa arma la ficha de lectura con su esqueleto)
   │
   ▼
3. Integrar        lectura + notas relacionadas → piezas pequeñas → el programa las inserta
   │
   ▼
   Semana, Proyectos, Conocimientos, Cuaderno de portada
   (el enlace [[Diario/…|Transcripción]] de la semana se escribe al final)
```

`diary-server.py` sigue llamando a `organize(diary, work)`, que ahora recorre las fuentes pendientes una por una y aplica las tres etapas a cada una. Si una fuente falla, las demás siguen. La que falla queda pendiente y se reintenta en el ciclo siguiente.

### Etapa 1: escribir

Recibe:

- La transcripción completa y sus datos: fecha y hora local, duración y origen (PC si el nombre es una captura del PC, celular si no).
- La guía de escritura: las secciones «Criterio para leer una grabación», «Cómo escribir el relato y la lectura» y la parte de la lectura de «Presentación del archivo» de `AGENTS.md`.
- Ejemplos aprobados, hasta tres. Primero las lecturas que Pablo corrigió, de la más reciente a la más antigua; después las marcadas con `ejemplo: true`. Se limitan a unos 15.000 caracteres en total.
- Si existe, un par «antes y después» de la última corrección de Pablo: la versión de Kira y la de Pablo. Así ve qué cambió.
- Un índice breve del archivo, de una línea por nota: ruta, título, `aliases` y `resumen` de cada creación y tema, más el `resumen` de las dos semanas anteriores. No incluye el contenido de esas notas.

Devuelve, como JSON:

- `titulo` (de 3 a 8 palabras).
- `relato` en Markdown con subtítulos `###`, o `null` si la grabación es una prueba o algo muy breve.
- `lectura_kira`.
- `temas`: una línea, sin interpretar, para la semana y la portada.
- `cita_destacada`: literal.
- `relacionadas`: rutas existentes del índice que esta grabación toca, con una frase de qué aporta a cada una.
- `nuevas`: creaciones o temas que no existen, con nombre propuesto, tipo y una frase.

El programa arma la ficha de lectura con el esqueleto de `AGENTS.md`:

- Las propiedades: `tipo`, `titulo`, `fecha`, `duracion_segundos`, `origen`, `cssclasses` y un nuevo `diario_id`.
- La miga, el título y la línea de contexto, que calcula el programa.
- El audio.
- `## Relato` con la línea `[!fuente]`.
- `[!kira]`, las conexiones y `[!palabras]-` con la transcripción incrustada.

El modelo solo escribe el contenido. Si `relato` es `null`, se usa la forma sin relato, con «Mis palabras» abierta.

### Etapa 2: revisar

Primero, comprobaciones del programa, sin modelo:

- Cada cita entre « » del relato y la lectura existe tal cual en la transcripción, comparando sin distinguir mayúsculas ni espacios y aceptando los recortes con […].
- Cada cifra del relato (números, porcentajes, años) aparece en la transcripción.
- `cita_destacada` existe tal cual en la transcripción.
- El relato no está vacío si no es `null`, y no repite párrafos.

Después, una revisión del modelo. Recibe la transcripción, el relato y la lectura. Devuelve:

- `sin_respaldo`: afirmaciones que la transcripción no sostiene o que la deforman.
- `omisiones`: hechos, decisiones, personas, dudas o frases que Pablo destacó y que faltan.
- `confusas`: frases que no se entienden solas.

Si alguna comprobación falla o la revisión encuentra algo, la etapa 1 se repite una sola vez con las observaciones. El texto corregido pasa otra vez por las comprobaciones y por la revisión del modelo, así que `revision_kira` describe siempre el texto publicado. En el peor caso son cinco llamadas por grabación. *(Decisión del diseño.)* No hay una segunda corrección: el resultado se publica igual, porque no hay paso manual. Queda registrado:

- en la propiedad `revision_kira` de la lectura: `ok` o `con observaciones`;
- en detalle, en `data/local/kira/revisiones.jsonl`: fecha, `diario_id`, modelos, observaciones antes y después, y si se corrigió.

### Etapa 3: integrar

Recibe:

- La lectura ya escrita.
- El contenido completo solo de las notas que tocan esta grabación: la semana correspondiente, las `relacionadas` y el Cuaderno de portada.
- Las secciones «La lógica del archivo» y la parte de la portada de `AGENTS.md`.

Devuelve operaciones, no archivos:

- **Semana** (se crea si no existe, con nombre del lunes en `America/Santiago`):
  - El `resumen` actualizado.
  - Los párrafos del hilo de la semana actualizados. Es una síntesis, así que se reemplaza.
  - La línea de la grabación. El programa la inserta en `[!grabaciones]` en orden de hora y le agrega el enlace a la transcripción.
- **Creaciones:**
  - Para una ficha nueva: propósito, estado y comienzo, si constan.
  - Un hito nuevo con su texto y la posición: antes de qué hito existente, o al final.
  - O completar un hito existente: la línea exacta que reemplaza y la nueva. El programa exige que la nueva conserve los enlaces de la anterior.
- **Biblioteca:**
  - Un párrafo de aparición. El programa lo inserta por fecha en `## Cómo fue apareciendo`.
  - Opcionalmente, el primer párrafo actualizado y la nueva línea de contexto.
- **Portada:**
  - Un nuevo `[!destacado]` si esta es la grabación más reciente.
  - Opcionalmente, un fragmento que reemplaza a otro, indicando el rótulo que sale, o que se agrega si hay menos de cuatro.

El programa:

- Aplica las operaciones sobre el texto actual.
- Agrega las conexiones en ambos sentidos (lectura, semana, creaciones, temas) sin duplicarlas.
- Mantiene las líneas de contexto con el número de grabaciones.
- Valida la estructura (que sigan existiendo `## Historia`, `## Cómo fue apareciendo` y los encabezados de la portada).
- Rechaza cualquier operación que borre un hito, párrafo o enlace anterior.

**Estado actual de la bóveda.** Comprobado el 7 de diciembre de 2026:
- Las 9 creaciones tienen `## Historia` y enlazan lecturas, no archivos de `Diario/`.
- Los 2 temas de la biblioteca tienen `## Cómo fue apareciendo`, con párrafos que empiezan por su fecha.
- Las 2 semanas tienen `[!grabaciones]`.
- La portada tiene «## Destacado» y «## Fragmentos».

No hace falta convertir nada. Si a una nota le falta un encabezado esperado, el programa lo crea en su lugar en vez de fallar.

**Sin duplicados:**

- Antes de insertar una pieza, el programa busca si la nota ya tiene una pieza que enlaza esta lectura. Si la encuentra, la reemplaza en vez de agregar otra.
- Lo mismo vale para la línea de la semana, identificada por su enlace a la transcripción.

### Correcciones de Pablo como ejemplo

- Al publicar una lectura, el programa guarda en `data/local/kira/lecturas/<diario_id>.json` lo que escribió Kira (relato y lectura) y su hash.
- Al comienzo de cada ciclo compara esas secciones con la nota actual. Si cambiaron, la lectura cuenta como corregida: se registra la fecha y la versión de Pablo pasa a ser ejemplo, con su par «antes y después».
- Si Pablo cambia otra cosa, como una conexión, no cuenta como corrección.

**La corrección se propaga (decidido por Pablo).**
- Cuando detecta una corrección, el ciclo vuelve a ejecutar la etapa 3 para esa lectura a partir de la versión de Pablo, sin pasar por las etapas 1 y 2.
- Para eso, al integrar, el programa guarda en el registro de la lectura cada pieza que insertó: la nota, el tipo de pieza y el texto exacto.
- Al propagar, solo se reemplazan las piezas cuyo texto actual sigue idéntico al que guardó Kira.
- Si Pablo editó una pieza a mano en otra nota, esa pieza se respeta y se anota en `revisiones.jsonl` que no se actualizó.
- Los párrafos del hilo de la semana y el `resumen` de la semana son síntesis de varias grabaciones. Se rehacen solo si siguen tal como los dejó Kira en su última integración.
- La propagación respeta las mismas garantías de la integración: no toca piezas de otras grabaciones y aborta si una nota cambia durante el análisis.
- Para arrancar, las lecturas que Pablo ya rehízo se marcan una vez con `ejemplo: true` (dos lecturas reescritas el 7 de diciembre de 2026). Pablo puede quitar o agregar esa marca cuando quiera, pero no hace falta.

### Regenerar una lectura

- Si Pablo pone `rehacer: true` en una lectura, el ciclo siguiente la vuelve a escribir y revisar.
- Conserva `diario_id`, el título, el audio y la transcripción. Reemplaza el relato y la lectura de Kira, y vuelve a integrar reemplazando sus piezas sin duplicarlas.
- Las piezas de esta lectura que la nueva versión ya no produce se eliminan. Son la única excepción a la regla de no borrar historia, porque pertenecen a esta misma lectura. Las piezas de otras grabaciones nunca se tocan. *(Decisión del diseño.)*
- Si la lectura había sido corregida por Pablo, su versión sigue siendo ejemplo aunque se regenere. *(Decisión del diseño.)*
- Al terminar, quita `rehacer`.
- La versión anterior se guarda en `data/local/kira/anteriores/`.
- Para las lecturas antiguas sin `diario_id`, el programa lo deduce del audio incrustado.

Igual que hoy, si Pablo pide desde un chat «Kira, rehace la lectura de las 03:17», se usa este mismo mecanismo.

### Modelos

- Un módulo `kira_motor.py` expone `ejecutar(etapa, prompt, esquema) -> dict`, con dos motores:
  - **Codex:** el actual, generalizando `Start-DiaryWeek.ps1` para recibir el esquema.
  - **Claude:** Claude Code en modo sin ventana (`claude -p`), sin herramientas, en una carpeta temporal y con la sesión de Pablo.
- El motor de cada etapa se configura en `data/local/diary.json`, en `kira_modelos: {"escribir": …, "revisar": …, "integrar": …}`. Mientras no haya comparación, todas las etapas usan `codex` (gpt-6.2-astra, razonamiento alto).
- El programa valida la respuesta contra el esquema. Si no es válida, reintenta una vez y después marca la fuente como pendiente.
- **Comparación para elegir el modelo de escritura:**
  - Un script ejecuta la etapa 1 y la 2 con ambos motores sobre tres grabaciones que Pablo ya rehízo: 01:39, 02:40 y 03:17 del 7 de diciembre.
  - Guarda los resultados en `data/local/kira/comparacion/`, con las versiones etiquetadas A y B al azar.
  - Pablo las lee a ciegas, con sus versiones como referencia, y elige.
  - Criterio de aceptación definido antes: gana el motor preferido en al menos dos de tres, y a igualdad, el que tenga menos observaciones en la revisión.
  - El resultado agregado, sin texto, se anota en `EXPERIMENTS.md`.

### Mensajes y documentación

- El estado del diario muestra la etapa en curso por grabación, por ejemplo «Kira está escribiendo la lectura 2 de 3…». Los errores dicen qué etapa falló.
- Se actualizan `docs/DIARIO_COPPERMIND.md` y la sección «Cómo trabaja Kira» de `AGENTS.md` de la bóveda, para describir las etapas, `rehacer`, `ejemplo` y `revision_kira`.

## Lo que queda al criterio de quien construya

- Los nombres internos de módulos y funciones, y la forma exacta de los esquemas JSON.
- Las expresiones para extraer secciones de `AGENTS.md` y para insertar piezas por encabezado.
- Las opciones exactas de la CLI de Claude Code para modo sin herramientas y salida JSON, verificadas con la versión instalada.
- Si la etapa 1 y la 3 de varias grabaciones de la misma semana se agrupan para ahorrar llamadas, siempre que la escritura siga siendo de una grabación por llamada.
- Las pruebas: sintéticas, con el modelo simulado, cubriendo:
  - inserción sin duplicados;
  - regeneración idempotente;
  - detección de correcciones;
  - comprobaciones de citas y cifras;
  - rechazo de operaciones que borran historia;
  - conflicto si una nota cambia durante el análisis.
