# Notas de comportamiento

## Transiciones

| Estado | Se entra cuando | Se sale hacia | Qué se puede hacer |
|---|---|---|---|
| 1. En reposo | Abres la página y no hay nada en curso. | «Grabar» lleva a Preparando. «Revisar ahora» lleva a Kira trabajando. | Grabar, usar una guía, abrir la última nota, revisar ahora. |
| 2. Preparando el micrófono | Pulsas «Grabar», «Grabar otra» o «Probar de nuevo». | Con la primera señal de audio pasa a Grabando. Si el permiso está negado, a Micrófono bloqueado. | Nada: el botón queda desactivado. |
| 3. Grabando | Llega señal del micrófono. Recién ahí parte el reloj, desde 00:00. | «Detener» o los 30 minutos llevan a Guardando. | Solo detener. Se esconde todo lo secundario. |
| 3b. Queda poco | El reloj llega a 25:00. | Igual que Grabando. | Solo detener. El aviso aparece una vez y se queda. |
| 4. Guardando | Termina la toma. El reloj desaparece de inmediato. | Audio guardado: Transcribiendo. | Nada. «Grabar» se ve desactivado. |
| 5. Transcribiendo | El audio quedó guardado. | Nota creada: Nota lista. Si falla: Transcripción pendiente. | Grabar otra. |
| 6. Nota lista | Termina la transcripción. | Se mantiene hasta que grabes, revises o vuelvas a abrir la página. | Abrir en Obsidian (principal), grabar otra, revisar ahora, usar una guía. |
| 7. Kira trabajando | Pulsas «Revisar ahora» o Kira parte sola. | Con lecturas: Listo en Coppermind. Sin nada nuevo: Todas integradas. Si falla: Kira no pudo terminar. | Grabar otra. «Revisar ahora» no aparece. |
| 8. Kira terminó | Kira integró la última lectura. | Se mantiene hasta que grabes, revises o vuelvas a abrir la página. | Abrir en Obsidian, grabar otra, revisar ahora, usar una guía. |
| 9. Errores | Falla la transcripción, Kira, el micrófono o la conexión. | La acción del mensaje retoma desde la etapa que falló. La conexión también se reintenta sola. | La acción del error. «Grabar otra», salvo en micrófono y conexión. |
| 10. Audio interrumpido | En reposo, si hay una toma que se cortó. | «Recuperar» lleva a Guardando. «Descartar» pide confirmar y luego quita el aviso. | Todo lo del reposo, más recuperar o descartar. |

## Un solo estado

- La pantalla sale de una sola variable de estado. Cada cambio reemplaza el mensaje anterior, nunca agrega otro.
- Si pasan dos cosas a la vez, gana la tuya: grabar está primero, luego guardar, luego el error, luego la transcripción y al final Kira.
- Si grabas otra toma mientras Kira trabaja, Kira sigue por detrás. Su avance vuelve a mostrarse cuando la nota nueva está lista.
- El audio interrumpido solo aparece en reposo. Nunca compite con una toma o un proceso.

## Tiempos

- El reloj se calcula con el audio realmente grabado, no con la hora en que pulsaste el botón. Así coincide con la duración guardada.
- La estimación de la transcripción se redondea a minutos. Bajo 45 segundos dice «faltan unos segundos».
- Sin estimación, se muestra cuánto llevas esperando. Si se pasa de lo estimado, dice «está tardando más de lo estimado» y no vuelve a contar hacia atrás.
- Las fechas se escriben «lunes 7 de diciembre, 01:02». En la última nota basta «lunes 7, 03:17».

## Movimiento

- El contenido cambia con un fundido de 220 ms. Nada se desliza ni rebota.
- Solo se mueve lo que está pasando: el punto mientras grabas y la barra o el giro mientras se espera sin estimación.
- Con «reducir movimiento» activado en Windows, todo cambia sin animación.

## Teclado y lector de pantalla

- Una zona fija con role="status" anuncia cada cambio de estado. El reloj no se anuncia segundo a segundo.
- Al pasar a Grabando, el foco va a «Detener». Al terminar, va a la acción principal del estado nuevo.
- «Descartar» exige confirmar, y el foco parte en «Conservar».

## Guías

- La guía es opcional. Sin guía, el diario funciona igual que antes.
- Al agregar un archivo se guarda una copia del original en Coppermind, en una carpeta de guías. Quitar una guía no toca las grabaciones hechas con ella.
- De HTML, Word, Markdown y texto se leen el título, las preguntas, las pistas y la frase para empezar. Antes de guardar, tú revisas cómo quedó.
- Solo HTML y PDF se pueden mostrar tal cual. El PDF siempre va así, igual que un HTML donde no se encuentre texto. Un Word, Markdown o texto vacío no se puede mostrar y se avisa.
- Un HTML agregado se trata como documento: nunca se ejecutan sus scripts ni carga nada de internet.
- Si agregas un archivo con el mismo nombre, el diario pregunta si reemplaza la guía o guarda las dos. Si agregas varios a la vez, los guarda todos sin preguntar.
- Mientras grabas, «Detener», el reloj y el trazo quedan fijos arriba. Las preguntas corren debajo y no se marcan ni se cuentan.
- La nota guarda qué guía usaste. Kira la recibe como contexto separado: nada de la guía se escribe como algo que tú dijiste.
