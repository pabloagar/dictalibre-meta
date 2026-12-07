# Diario de Coppermind

El diario permite grabar en el PC y recibir grabaciones desde el celular. La captura y la transcripción se ejecutan en Windows. La bóveda recibe el audio en su formato original y una nota Markdown con el reproductor de Obsidian. El análisis semanal se inicia a petición del usuario.

## Uso en el equipo configurado

Para probar el diario, grabar unos 30 segundos sobre algo aprendido hoy. Después de detener, la pantalla actualiza cada segundo cuánto falta para la nota a partir de las mediciones del PC. Si falta una referencia para esa duración o se supera el tiempo estimado, muestra cuánto llevas esperando. Cuando la nota está guardada, **Abrir en Obsidian** lleva al audio y al texto. La semana puede organizarse después.

- **PC.** Abrir el acceso directo **Diario Coppermind**, pulsar **Grabar** y esperar el indicador de grabación. Al pulsar **Detener**, esperar la confirmación de guardado. La toma admite hasta 30 minutos. El servidor continúa transcribiendo si se cierra la pestaña después de la confirmación. [Abrir el diario con el servidor iniciado](http://127.0.0.1:8791/)
- **Celular.** Grabar con la aplicación del teléfono y compartir el archivo a la carpeta privada de Google Drive **Coppermind - Entrada**. Drive para escritorio debe poder leer los archivos cuando se pida la importación. El cliente los descarga al abrirlos si usa transmisión y hay conexión. Para trabajar posteriormente sin red, se puede marcar la carpeta como disponible sin conexión. [Acceso local en Google Drive](https://support.google.com/drive/answer/2375012)
- **Semana.** En la misma ventana, pulsar **Procesar mi semana**. El diario importa Drive, espera las transcripciones y muestra el resumen de Kira. Mientras trabaja puedes cerrar la ventana y volver a abrirla para ver el resultado, siempre que el servidor siga activo. Kira usa Codex con GPT-6.2 Astra, razonamiento alto y la sesión de ChatGPT. El análisis del texto requiere conexión y consume la cuota del plan. [Modelos en Codex](https://learn.chatgpt.com/docs/models)
- **Reintento.** El botón **Reintentar transcripción** vuelve a intentar los originales pendientes del PC. Una captura interrumpida puede recuperarse desde la pantalla después de diez segundos de inactividad. El archivo recuperado se identifica en el nombre. Repetir la orden semanal vuelve a examinar la entrada móvil.

## Arquitectura implementada

El servidor local sirve la pantalla en loopback y valida el origen de cada escritura. El navegador envía PCM mono en lotes de aproximadamente un segundo con su posición en bytes. El worklet del diario se detiene a los 30 minutos y el dictado clínico conserva el valor predeterminado de tres minutos. El servidor comprueba la longitud recibida, acepta una retransmisión idéntica y guarda el PCM parcial en disco. Al detener, arma un WAV a la frecuencia efectiva del navegador y lo publica mediante renombrado dentro del mismo volumen. El alcance de la recuperación son los bloques que llegaron al disco.

El importador se ejecuta una vez con la orden semanal. Copia cada archivo móvil a un temporal, comprueba longitud y metadatos de la fuente, calcula SHA-256 y valida la decodificación con FFmpeg antes de archivar. Conserva nombre de base generado, contenido original y extensión. Usa la fecha de creación presente en el contenedor o, en su ausencia, la de modificación del archivo. Esta última puede reflejar una transferencia. La configuración de la bóveda, los audios y la cola se guardan localmente. Drive conserva los archivos que el usuario comparte desde el teléfono.

La cola se reconstruye con los originales que todavía carecen de su Markdown. Un bloqueo de Windows serializa las ejecuciones. FFmpeg prepara una copia mono PCM16 de 16 kHz y el worker de Dicta Libre ejecuta Whisper large-v3 FP16 en la GPU con OpenVINO, español y un beam. En el diario se omiten los intervalos de al menos dos segundos formados por ceros digitales y se conserva un margen alrededor de la voz. El reconocedor también admite audio continuo. Publica la nota completa con ID, duración, tiempos y enlace al original. El material del diario es personal y debe respetar las reglas de privacidad de la bóveda.

Al pulsar el botón semanal, el diario ejecuta el importador una vez y busca reflexiones que aún carezcan de enlace en Semanas. Si las encuentra, envía a Kira el texto pendiente, las instrucciones de la bóveda y el Markdown de Semanas, Conocimientos y Proyectos para integrar el historial. Kira propone los archivos y un resumen. El diario valida los destinos, los enlaces a las fuentes y las versiones de las notas antes de guardarlas. Si una palabra dudosa cambia el sentido de una decisión, las reglas piden registrar la duda. Los niveles de conocimiento requieren evidencia textual.

## Configuración en otro PC Windows

Se necesitan el entorno Python y el modelo local del laboratorio, FFmpeg y FFprobe en PATH, una bóveda con su AGENTS.md y una carpeta de entrada de Drive accesible desde Windows. Configurar en data/local/diary.json las claves vault e inbox con las rutas absolutas locales. Ejemplo de estructura con rutas ficticias:

~~~json
{"vault":"C:/Bovedas/Coppermind","inbox":"G:/Mi unidad/Coppermind - Entrada"}
~~~

Desde la raíz del repositorio, pnpm diary inicia el servidor y abre el navegador. Para vincular una bóveda, incluir en sus instrucciones la orden semanal y el comando de abajo con rutas absolutas a Python y al script. El proceso devuelve un resumen JSON y un código distinto de cero si quedan errores. Las notas completas pueden organizarse aunque otra grabación siga pendiente.

~~~powershell
& .\.venv\Scripts\python.exe backend/diary.py --import-drive
~~~

La implementación está en backend/diary.py, backend/diary-server.py, apps/diary/ y los scripts Start-Diary.ps1 y Start-DiaryWeek.ps1. [Instalación del motor](../LABORATORY.md) · [Experimentos y límites](../EXPERIMENTS.md)
