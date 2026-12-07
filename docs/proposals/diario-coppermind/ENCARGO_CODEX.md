# Encargo para Codex: nueva pantalla del Diario Coppermind

## Qué es esto

El Diario Coppermind es una página web local (`http://127.0.0.1:8791`) para grabar reflexiones en voz alta. El audio se guarda en la bóveda de Obsidian «Coppermind», se transcribe localmente y Kira lo convierte en un relato.

Esta carpeta trae la pantalla nueva terminada: HTML, CSS y JS simples, sin dependencias. Hoy funciona con un servidor simulado (`demo.js`). **Tu trabajo es conectarla al diario que ya existe y agregar el guardado de guías.**

## Antes de escribir código

1. Lee el código actual del diario: cómo graba, guarda, recupera audio cortado, transcribe y consulta a Kira.
2. Abre `index.html` y recorre la demo. `index.html?estado=kira` muestra un estado fijo; la lista está en `ESTADOS`, dentro de `demo.js`. En `capturas/` están todos.
3. Lee `COMPORTAMIENTO.md`.
4. Cuéntale a Pablo, en pocas líneas, qué vas a cambiar y qué datos le faltan al servidor actual. Espera su visto bueno.

## Qué conservar

- La grabación, el guardado, la recuperación, la transcripción y Kira funcionan. No los reescribas: conéctalos.
- No cambies la estructura de la bóveda ni las notas existentes.
- No agregues frameworks, fuentes descargadas ni nada que se cargue de internet.
- No cambies textos, colores ni medidas sin preguntar.

## Archivos

| Archivo | Qué hace | ¿Se toca? |
|---|---|---|
| `index.html` | La página. Incluye una política que bloquea internet. | Solo para cambiar `demo.js` por `conexion.js` |
| `tokens.css`, `diario.css` | Colores, medidas y estilos | No |
| `vista.js` | Dibuja la pantalla según el estado | No debería hacer falta |
| `fechas.js` | «lunes 7 de diciembre, 01:02», «14 min 17 s» | No |
| `lector.js` | Lee guías en HTML, Word, Markdown y texto | No |
| `trazo.js` | Dibuja la voz como letra manuscrita | No |
| `medidor.js` | Mide el volumen del micrófono para el trazo. No graba. | Se usa desde `conexion.js` |
| `demo.js` | Servidor simulado | Se deja fuera de la versión real |
| `conexion.js` | **No existe: es lo que tienes que escribir** | Sí |

## Cómo se conecta

`vista.js` no sabe nada del servidor. Recibe un estado completo y avisa lo que Pablo pulsa.

```js
// conexion.js
const vista = Diario.crearVista(document.getElementById('diario'), acciones);
vista.mostrar({ etapa: 'reposo', ultimaNota: { fecha, enlace }, interrumpida: null });
```

Llama a `mostrar` cada vez que algo cambie; varias veces por segundo mientras se graba está bien. Entrega siempre el estado completo, no solo lo que cambió.

### Estado

Todas las etapas aceptan `guia` (la guía en uso, o nada). Las fechas pueden ser `Date`, ISO o el nombre de archivo actual (`2026-12-07 01-02-03`). Los enlaces deben empezar con `obsidian:`; si falta el enlace, el botón no aparece.

| `etapa` | Datos que necesita |
|---|---|
| `reposo` | `ultimaNota: { fecha, enlace }` o `null`; `interrumpida: { id, fecha }` o `null` |
| `preparando` | Ninguno |
| `grabando` | `toma: { segundos, niveles }` |
| `guardando` | `toma` |
| `transcribiendo` | `toma`; `transcripcion: { avance, faltan, espera, demorada }` |
| `nota` | `nota: { fecha, segundos, enlace }` |
| `kira` | `kira: { fase: 'drive' }` o `kira: { fase, lectura, total }`, con `fase` en `escribiendo`, `revisando` o `integrando` |
| `listo` | `integradas: [{ titulo, observaciones }]` (vacío: «Todas las reflexiones ya están integradas»); `enlace` |
| `error` | `error: { tipo, detalle }`, con `tipo` en `transcripcion`, `kira`, `microfono` o `conexion`. Agrega `toma` en transcripción y `kira` en Kira, si los tienes |

- `toma.segundos`: duración del **audio grabado**, no la hora del reloj. Ver «Errores conocidos».
- `toma.niveles`: volumen de 0 a 1, un número cada 2 segundos. Lo entrega `medidor.js`. Si falta, la pantalla dibuja un trazo de relleno.
- `transcripcion.avance`: de 0 a 1, o `null` si no se sabe. `faltan` y `espera` van en segundos; `faltan: null` significa sin estimación. `demorada: true` cuando se pasó de lo estimado.
- `error.detalle`: una frase corta para Pablo («Falta iniciar sesión.»), nunca un mensaje técnico.

### Acciones

```js
const acciones = {
  grabar(guia) {},      // guia puede ser null
  detener() {},
  revisar() {},         // «Revisar ahora»: despierta a Kira
  reintentar() {},      // reintentar la transcripción pendiente
  reconectar() {},      // probar la conexión de inmediato
  recuperar(id) {},     // audio interrumpido
  descartar(id) {},     // NUEVO: hoy no existe. La pantalla ya pidió confirmar
  guias: {
    async listar() {},                          // → [guia, ...], la más reciente primero
    async agregar(guia, archivo, reemplazaA) {}, // archivo es un File; reemplazaA es un id o null
    async quitar(id) {},
    async original(id) {},                      // → dirección para mostrar el archivo tal cual (solo HTML y PDF)
  },
};
```

La pantalla no se detiene sola: a los 1800 segundos, `conexion.js` tiene que terminar la toma y guardarla.

### Preparando → grabando

Pasa a `grabando` recién cuando llega señal. `medidor.haySenal` sirve para eso. Si `getUserMedia` falla con `NotAllowedError`, muestra `error` de tipo `microfono`.

## Guías: lo nuevo en el servidor

- Guarda cada guía en una carpeta propia de la bóveda: el archivo original y, al lado, los datos que entrega `lector.js` (objeto `guia`, en JSON) con un `id` y `usada`. Propón la ubicación a Pablo antes de crearla.
- Limpia el nombre del archivo y no permitas salir de esa carpeta (`..`, rutas absolutas).
- Marca `usada: true` cuando se guarde una grabación hecha con esa guía.
- Anota en la nota de la grabación qué guía se usó.
- **Kira recibe la guía como contexto separado.** Nada de la guía se puede escribir como algo que Pablo dijo. Las pistas marcadas «por corroborar» siguen así.
- Si `original(id)` entrega una dirección del servidor, responde con `X-Content-Type-Options: nosniff` y, para los HTML, con `Content-Security-Policy: sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:`. Si en cambio entregas una dirección `blob:`, hereda la política de la página.

## Cuidado con otras páginas

El servidor escucha en `127.0.0.1`, pero cualquier sitio abierto en el navegador puede intentar mandarle pedidos. En toda acción que cambie algo (grabar, descartar, agregar o quitar guías), revisa que `Host` y `Origin` sean los del diario. Comprueba si el servidor actual ya lo hace.

## Errores conocidos que hay que revisar

1. **El reloj y el audio no coinciden.** En una captura del 7 de diciembre, el reloj marcaba 16:13 y la nota decía 14 min 17 s. Averigua la causa antes de ocultarla: puede ser que el reloj siguiera corriendo, o que se hayan perdido casi 2 minutos de audio. Cuéntale a Pablo lo que encuentres.
2. **El día de la semana.** El 7 de diciembre de 2026 es lunes. Si el diario actual dice domingo, revisa la zona horaria. Usa `fechas.js` para todo.

## Está listo cuando

- [ ] El flujo completo funciona con el micrófono real: grabar, guardar, transcribir, nota lista, Kira, listo.
- [ ] La duración del reloj al detener coincide con la del audio guardado (±1 s).
- [ ] Al recargar la página en plena transcripción o con Kira trabajando, se retoma el estado correcto.
- [ ] Con el servidor apagado aparece «Esperando conexión con el diario…» y se recupera solo.
- [ ] «Descartar» borra solo la grabación elegida, después de confirmar.
- [ ] Una guía agregada sigue ahí al reiniciar el PC.
- [ ] `Coppermind_Sesion_04_PC.html` se lee con 8 preguntas, 3 opcionales, 4 pistas y frase para empezar.
- [ ] Una guía en PDF se ve dentro del diario en el navegador que usa Pablo.
- [ ] Una nota hecha con guía no contiene frases de la guía como si fueran de Pablo.
- [ ] Se ve bien a 420 px de ancho y en escritorio.
- [ ] Se puede usar solo con el teclado.
- [ ] `demo.js` no se carga en la versión real.

Al terminar, separa lo que probaste de verdad de lo que falta probar.
