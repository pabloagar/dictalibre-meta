# Diario de Coppermind

El diario permite grabar en el PC y recibir grabaciones desde el celular. La captura y la transcripción se ejecutan en Windows. La bóveda recibe el audio en su formato original y una nota Markdown con el reproductor de Obsidian. En la instalación personal, Kira integra cada transcripción completa en la semana correspondiente.

## Uso en el equipo configurado

Para probar el diario, grabar unos 30 segundos sobre algo aprendido hoy. Después de detener, la pantalla actualiza cada segundo cuánto falta para la nota a partir de las mediciones del PC. Si falta una referencia para esa duración o se supera el tiempo estimado, muestra cuánto llevas esperando. Cuando la nota está guardada, **Abrir en Obsidian** lleva al audio y al texto. El diario avisa a Kira en segundo plano.

- **PC.** Abrir el acceso directo **Diario Coppermind**, pulsar **Grabar** y esperar el indicador de grabación. Al pulsar **Detener**, esperar la confirmación de guardado. La toma admite hasta 30 minutos. El servidor continúa transcribiendo si se cierra la pestaña después de la confirmación. [Abrir el diario con el servidor iniciado](http://127.0.0.1:8791/)
- **Celular.** Grabar con la aplicación del teléfono y compartir el archivo a la carpeta privada de Google Drive **Coppermind - Entrada**. Drive para escritorio debe poder leer los archivos cuando se pida la importación. El cliente los descarga al abrirlos si usa transmisión y hay conexión. Para trabajar posteriormente sin red, se puede marcar la carpeta como disponible sin conexión. [Acceso local en Google Drive](https://support.google.com/drive/answer/2375012)
- **Revisar ahora.** Adelanta la revisión de Drive, procesa los audios pendientes y muestra la etapa actual y el resumen por grabación. Un ciclo vacío termina antes de llamar al modelo. Tras incorporar entradas, Windows recibe un aviso con la cantidad. Mientras trabaja puedes cerrar la ventana y volver a abrirla para ver el resultado, siempre que el servidor siga activo. Por defecto, Kira usa Codex con GPT-6.2 Astra, razonamiento alto y la sesión de ChatGPT. El análisis del texto requiere conexión y consume la cuota del plan. [Modelos en Codex](https://learn.chatgpt.com/docs/models)
- **Guías.** **Usar una guía** abre **Mis guías**. Se agregan archivos HTML, Word, PDF, Markdown o texto; el diario muestra cómo quedó antes de guardar. Cada guía queda en `Diario/Guías/<id>/` con el original y `guia.json`. Al grabar con una guía, «Detener», el reloj y el trazo quedan fijos arriba y las preguntas corren debajo. La nota anota `guia` y `guia_id`; Kira recibe la guía como contexto separado y nada de ella se escribe como algo que dijiste. Quitar una guía la mueve a `Diario/.trabajo/guias-quitadas` y no toca las grabaciones.
- **Reintento.** El botón **Reintentar transcripción** vuelve a intentar los originales pendientes del PC. Una captura interrumpida puede recuperarse desde la pantalla después de diez segundos de inactividad. El archivo recuperado se identifica en el nombre. Pulsa **Revisar ahora** para volver a examinar la entrada móvil.

## Arquitectura implementada

El servidor local sirve la pantalla en loopback y valida el origen de cada escritura. La pantalla (`apps/diary/vista.js`) recibe un estado completo desde `conexion.js`; el reloj de la toma es el audio recibido, no la hora del sistema. Cada toma guarda una medición de tiempos en `Diario/.trabajo/mediciones/` (ver METRICS.md, diario-reloj-v1). Un audio interrumpido se puede recuperar o, tras confirmar, descartar. El navegador envía PCM mono en lotes de aproximadamente un segundo con su posición en bytes. El worklet del diario se detiene a los 30 minutos y el dictado clínico conserva el valor predeterminado de tres minutos. El servidor comprueba la longitud recibida, acepta una retransmisión idéntica y guarda el PCM parcial en disco. Al detener, arma un WAV a la frecuencia efectiva del navegador y lo publica mediante renombrado dentro del mismo volumen. El alcance de la recuperación son los bloques que llegaron al disco.

El diario inicia una revisión de Drive al arrancar si aún no hay una revisión correcta ese día. Si el PC sigue encendido los días siguientes, la solicita desde las 09:00 locales. Al reanudarse el equipo, la comprueba en el siguiente ciclo del reloj. Durante el arranque espera hasta cinco minutos a que aparezca la carpeta de Drive. Guarda la fecha de revisión en Diario/.trabajo; **Revisar ahora** puede adelantarla o repetirla. Copia cada archivo móvil a un temporal, comprueba longitud y metadatos de la fuente, calcula SHA-256 y valida la decodificación con FFmpeg antes de archivar. Conserva nombre de base generado, contenido original y extensión. Usa la fecha de creación presente en el contenedor o, en su ausencia, la de modificación del archivo. Esta última puede reflejar una transferencia. La configuración de la bóveda, los audios y la cola se guardan localmente. Drive conserva los archivos que el usuario comparte desde el teléfono.

La cola se reconstruye con los originales que todavía carecen de su Markdown. Un bloqueo de Windows serializa las ejecuciones. FFmpeg prepara una copia mono PCM16 de 16 kHz y el worker de Dicta Libre ejecuta Whisper large-v3 FP16 en la GPU con OpenVINO, español y un beam. En el diario se omiten los intervalos de al menos dos segundos formados por ceros digitales y se conserva un margen alrededor de la voz. El reconocedor también admite audio continuo. Publica la nota completa con ID, duración, tiempos y enlace al original. El material del diario es personal y debe respetar las reglas de privacidad de la bóveda.

Al terminar una tanda de transcripciones, el diario busca reflexiones que aún carezcan de enlace en Semanas. Una sola cola reúne las solicitudes que llegan juntas y recoge nuevas grabaciones si llegan durante el análisis. Para cada grabación, Kira escribe una lectura con la guía editorial y hasta tres ejemplos. Una revisión compara citas, cifras y contenido con la transcripción. Si encuentra problemas, corrige una vez y revisa de nuevo. La integración propone líneas y párrafos para la semana, las creaciones, la biblioteca y la portada. El programa comprueba las versiones de las notas y guarda al final el enlace semanal. Una integración pendiente puede reutilizar una lectura ya publicada.

La propiedad `revision_kira` indica `ok` o `con observaciones`. Puedes editar el relato y la lectura en Obsidian. En el siguiente ciclo sus correcciones alimentan los ejemplos y se propagan a las piezas que conservan el texto original. Con `ejemplo: true` puedes señalar otras lecturas de referencia. Con `rehacer: true` pides regenerar una ficha conservando el título y una copia de la versión anterior.

En la configuración local del diario, `kira_modelos` permite elegir `codex` o `claude` por cada etapa (`escribir`, `revisar`, `integrar`). El valor predeterminado es `codex`. Claude requiere la CLI de Claude Code en PATH y una sesión propia. Para una evaluación ciega, `scripts/compare-kira.py <diario_id> [<diario_id> ...]` genera dos lecturas por grabación bajo `data/local/kira/comparacion/`. Evalúa A y B antes de consultar `clave.json`. Las observaciones por motor se guardan en `resumen.json`.

## Configuración en otro PC Windows

Se necesitan el entorno Python y el modelo local del laboratorio, FFmpeg y FFprobe en PATH, una bóveda con su AGENTS.md y una carpeta de entrada de Drive accesible desde Windows. Configurar en data/local/diary.json las claves vault e inbox con las rutas absolutas locales. Ejemplo de estructura con rutas ficticias:

~~~json
{"vault":"C:/Bovedas/Coppermind","inbox":"G:/Mi unidad/Coppermind - Entrada"}
~~~

Desde la raíz del repositorio, `pnpm diary` inicia el servidor y abre la ventana. Para activar Kira, la revisión diaria y el aviso de Windows en la bóveda configurada, ejecuta `scripts/Enable-DiaryAutomation.ps1` y arranca el diario de nuevo cuando esté libre. El instalador configura un acceso de inicio de sesión sin ventana. Una configuración anterior conserva el análisis manual hasta que se active la opción. Para pedir una revisión desde un chat, inicia el servidor y usa la misma operación que **Revisar ahora**.

~~~powershell
& ./scripts/Start-Diary.ps1 -NoBrowser
$origin = 'http://127.0.0.1:8791'
Invoke-RestMethod "$origin/week" -Method Post -Headers @{ Origin = $origin }
Invoke-RestMethod "$origin/state" | Select-Object -ExpandProperty week
~~~

La implementación está en backend/diary.py, backend/diary-server.py, apps/diary/ y los scripts Start-Diary.ps1 y Start-DiaryWeek.ps1. [Instalación del motor](../LABORATORY.md) · [Experimentos y límites](../EXPERIMENTS.md)
