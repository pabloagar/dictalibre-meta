# Kira por etapas: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** reemplazar la llamada única de Kira por tres etapas: escribir una grabación, revisarla e integrarla en piezas pequeñas. Las correcciones de Pablo pasan a ser ejemplos y se propagan, y cualquier lectura se puede rehacer.

**Arquitectura:** módulos planos en `backend/`, como el resto del proyecto:

- un motor intercambiable (Codex o Claude) que recibe un prompt y un esquema y devuelve un dict;
- funciones puras sobre texto Markdown (bóveda, calidad, piezas);
- un registro local en `data/local/kira/`;
- `diary_week.organize`, que orquesta todo.

Los modelos nunca escriben archivos. Devuelven JSON y el programa aplica los cambios.

**Tecnología:** Python 3 (stdlib + PyYAML, ya instalado en `.venv`) y `unittest`. Codex CLI mediante `scripts/Start-DiaryWeek.ps1`, y la CLI de Claude Code en modo `-p`.

**Spec:** `docs/superpowers/specs/2026-12-07-kira-por-etapas-design.md`. Léelo antes de cada tarea: el plan argumenta desde él.

## Restricciones globales

- Repositorio público. Ningún texto personal entra en el código, en las pruebas ni en los commits. Las pruebas usan textos inventados. El estado vive en `ROOT / 'data/local/kira'`, que está excluido de Git.
- `AGENTS.md` de la bóveda es la única fuente de reglas. Los prompts del repositorio solo dicen la tarea y el formato, y adjuntan secciones extraídas por encabezado.
- Los modelos devuelven JSON. El programa valida cada destino con la expresión de `diary_week.py`: `(Semanas|Conocimientos|Proyectos)/….md`.
- Se mantienen las garantías actuales:
  - abortar con `RuntimeError('Una nota cambió durante el análisis…')` si una nota cambia entre la lectura y la escritura;
  - escribir con archivo temporal y `os.replace`;
  - escribir el enlace `[[Diario/<id>|Transcripción]]` de la semana al final.
- Una fuente está pendiente mientras ninguna nota de `Semanas/` la enlace (`source_links`, sin cambios).
- Cada grabación hace de 3 a 5 llamadas al modelo. Hay como máximo una corrección, y el texto corregido se vuelve a revisar.
- Motor por etapa en `data/local/diary.json`, clave `kira_modelos`. Si falta, se usa `codex`.
- Las propiedades nuevas de la lectura son `diario_id`, `revision_kira` (`ok` o `con observaciones`), `ejemplo: true` y `rehacer: true`.
- Textos visibles en español de Chile.
- La transcripción (`Diario/*.md`) nunca se modifica.
- Trabaja en la rama `feat/kira-etapas`, creada desde `feat/diary-paragraphs`. En cada commit agrega solo los archivos de la tarea, con `git add <rutas>`. Nunca incluyas los cambios ajenos de `EXPERIMENTS.md`, `HACKATHON_LOG.md` ni `docs/proposals/`, ni los de `backend/lab-worker.py`, `backend/diary.py` y `tests/test_diary.py`, que son de la otra rama. Pide permiso al responsable antes del primer commit.
- Pruebas: `.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"`, `node scripts/check.mjs` y `node --test tests/*.test.mjs`.

## Riesgos a vigilar en la revisión

1. **Una grabación que ya tiene su lectura escrita, pero cuya integración falló.** El ciclo siguiente debe encontrarla por `diario_id` y saltar directo a integrar, sin escribir otra lectura ni cambiar su título. Prueba en la Tarea 7: `test_resume_after_failed_integration`.
2. **Dos grabaciones de la misma semana en un ciclo.** La segunda debe integrarse sobre el texto que dejó la primera, no sobre una copia vieja, sin falsos conflictos ni pérdidas. Prueba en la Tarea 7: `test_two_sources_same_week`.
3. **La lectura de una semana nueva sin nota.** Hay que crear `Semanas/AAAA-MM-DD.md` con el lunes en `America/Santiago`, incluso para una grabación del domingo a las 23:30. Prueba en la Tarea 2: `test_week_of_sunday_night`.
4. **Una cita con «…» o […] en el relato, y cifras escritas con coma decimal o con «%».** Las comprobaciones no deben rechazar lo que está bien citado. Prueba en la Tarea 3: `test_quote_with_ellipsis_and_percent`.
5. **Pablo corrige la lectura y, en el mismo ciclo, llega una grabación nueva.** Primero se propaga la corrección y después se procesa la nueva, y ambas terminan aplicadas. Prueba en la Tarea 7: `test_correction_then_new_source`.

---

### Tarea 1: Motor intercambiable

**Archivos:**
- Crear: `backend/kira_motor.py`
- Crear: `backend/kira-esquemas/escribir.json`, `backend/kira-esquemas/revisar.json`, `backend/kira-esquemas/integrar.json`
- Modificar: `scripts/Start-DiaryWeek.ps1` (nuevo parámetro `-Schema`; si falta, usa `backend/diary-week-schema.json` como hoy)
- Prueba: `tests/test_kira_motor.py`

**Interfaces:**
- Produce:
  - `class MotorError(RuntimeError)`
  - `ESQUEMAS: dict[str, dict]`, con las claves `'escribir'`, `'revisar'` e `'integrar'`, cargadas desde `backend/kira-esquemas/`.
  - `validar(respuesta: object, esquema: dict) -> list[str]`: lista de errores; una lista vacía significa que es válida. Cubre `type` (incluida la lista `["string","null"]`), `required`, `properties`, `items`, `enum` y `additionalProperties: false`.
  - `ejecutar(etapa: str, prompt: str, config: dict, tmp: Path, correr=subprocess.run) -> dict`. El motor se toma de `config.get('kira_modelos', {}).get(etapa, 'codex')`. Si la respuesta no es JSON válido según `ESQUEMAS[etapa]`, reintenta una vez y después lanza `MotorError('Kira no devolvió una respuesta válida en la etapa <etapa>.')`.

**Esquemas.** Todos son estrictos (`additionalProperties: false`, todas las propiedades en `required`), porque Codex lo exige. Lo opcional se expresa como `["tipo","null"]`.

- `escribir`:
  - `titulo`: string
  - `relato`: string|null
  - `lectura_kira`: string
  - `temas`: string
  - `cita_destacada`: string
  - `relacionadas`: `[{ruta: string, aporte: string}]`
  - `nuevas`: `[{nombre: string, tipo: enum["creacion","conocimiento"], aporte: string}]`
- `revisar`:
  - `sin_respaldo`: [string]
  - `omisiones`: [string]
  - `confusas`: [string]
- `integrar`:
  - `semana`: `{resumen: string, hilo: string, linea: string}`
  - `creaciones`: `[{ruta, nueva: {proposito, estado, inicio}|null, hito: {texto, antes_de: string|null}|null, completa: {anterior, nueva}|null}]`
  - `conocimientos`: `[{ruta, nueva: {idea: string}|null, aparicion: string, idea_actual: string|null}]`
  - `portada`: `{destacado: string|null, fragmento: {sale: string|null, linea: string}|null}`
  - `resumen`: string

**Motor `codex`.** Escribe `prompt` en `tmp/entrada.txt` y ejecuta `powershell.exe … -File scripts/Start-DiaryWeek.ps1 -InputFile … -ResultFile … -Schema backend/kira-esquemas/<etapa>.json`, con los mismos argumentos y `creationflags` que hoy usa `diary_week.py`.
- El código de salida 7 lanza `MotorError('Inicia sesión en Codex con tu cuenta de ChatGPT y pulsa Revisar ahora.')`.
- Cualquier otro error lanza `MotorError('Codex no completó la etapa <etapa>. Comprueba internet y la sesión de ChatGPT.')`.

**Motor `claude`.** Ejecuta la CLI `claude` con `-p`, salida JSON, sin herramientas y con `cwd=tmp`, y el prompt por stdin. El prompt termina con el esquema y la instrucción de responder solo con ese JSON. Del campo `result` de la salida se extrae el primer objeto JSON.
- Si `claude` no está en PATH, lanza `MotorError('Instala Claude Code e inicia sesión para usar Claude en Kira.')`.
- Verifica las opciones exactas con `claude --help` de la versión instalada y anótalas en un comentario.

- [ ] **Paso 1: escribir las pruebas que fallan**

```python
class MotorTests(unittest.TestCase):
    def test_validar_detecta_errores(self):
        esquema = kira_motor.ESQUEMAS['revisar']
        self.assertEqual(kira_motor.validar(dict(sin_respaldo=[], omisiones=[], confusas=[]), esquema), [])
        self.assertTrue(kira_motor.validar(dict(sin_respaldo=[]), esquema))            # faltan claves
        self.assertTrue(kira_motor.validar(dict(sin_respaldo=[1], omisiones=[], confusas=[]), esquema))
        self.assertTrue(kira_motor.validar(dict(sin_respaldo=[], omisiones=[], confusas=[], extra=1), esquema))

    def test_codex_reintenta_una_vez_y_falla(self):
        llamadas = []
        def correr(cmd, **kw):
            llamadas.append(cmd)
            Path(cmd[cmd.index('-ResultFile') + 1]).write_text('{"mal": 1}', encoding='utf-8')
            return subprocess.CompletedProcess(cmd, 0)
        with tempfile.TemporaryDirectory() as t, self.assertRaisesRegex(kira_motor.MotorError, 'revisar'):
            kira_motor.ejecutar('revisar', 'texto', {}, Path(t), correr)
        self.assertEqual(len(llamadas), 2)
        self.assertIn('revisar.json', llamadas[0][llamadas[0].index('-Schema') + 1])

    def test_codex_sin_sesion(self):
        correr = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 7)
        with tempfile.TemporaryDirectory() as t, self.assertRaisesRegex(kira_motor.MotorError, 'Inicia sesión'):
            kira_motor.ejecutar('escribir', 'x', {}, Path(t), correr)

    def test_claude_extrae_json_de_result(self):
        valido = dict(sin_respaldo=[], omisiones=['una'], confusas=[])
        def correr(cmd, **kw):
            salida = json.dumps(dict(result='Aquí va:\n' + json.dumps(valido)))
            return subprocess.CompletedProcess(cmd, 0, stdout=salida.encode())
        config = dict(kira_modelos=dict(revisar='claude'))
        with tempfile.TemporaryDirectory() as t, patch('kira_motor.shutil.which', return_value='claude'):
            self.assertEqual(kira_motor.ejecutar('revisar', 'x', config, Path(t), correr), valido)
```

- [ ] **Paso 2:** `.venv/Scripts/python.exe -m unittest tests.test_kira_motor -v`. Resultado esperado: FAIL (`No module named 'kira_motor'`).
- [ ] **Paso 3:** implementar `kira_motor.py`, los tres esquemas y el parámetro `-Schema` de `Start-DiaryWeek.ps1`.
- [ ] **Paso 4:** volver a correr las pruebas. Resultado esperado: PASS. Correr también `tests.test_diary_week`, que debe seguir pasando sin cambios.
- [ ] **Paso 5:** commit `feat(kira): motor intercambiable y esquemas por etapa`.

---

### Tarea 2: Lectura y escritura de notas de la bóveda

**Archivos:**
- Crear: `backend/kira_boveda.py`
- Prueba: `tests/test_kira_boveda.py`

**Interfaces:**
- Produce:
  - `leer_nota(texto: str) -> tuple[dict, str]`: propiedades (con PyYAML) y cuerpo. Sin frontmatter devuelve `({}, texto)`.
  - `escribir_nota(props: dict, cuerpo: str) -> str`: conserva el orden de las propiedades y escribe `cssclasses` en una línea, como `[coppermind, coppermind-portada, coppermind-lectura]`.
  - `seccion(texto: str, encabezado: str) -> str`: el contenido bajo `## <encabezado>` hasta el siguiente `##` del mismo nivel o superior. Si no existe, devuelve `''`.
  - `reglas(agents: str, etapa: str) -> str`: las secciones de `AGENTS.md` de cada etapa.
    - `escribir` y `revisar`: «Criterio para leer una grabación», «Cómo escribir el relato y la lectura» y «Presentación del archivo».
    - `integrar`: «La lógica del archivo», «Las cuatro áreas de Inicio» y «Presentación del archivo».
  - `indice(notas: dict[str, str]) -> str`: una línea por cada nota de `Proyectos/` y `Conocimientos/` con `ruta · titulo · aliases · resumen`, más el `resumen` de las dos semanas (`Semanas/AAAA-MM-DD.md`) más recientes.
  - `lunes(fecha: datetime) -> str`: `'AAAA-MM-DD'`, el lunes de la semana en `America/Santiago` (`zoneinfo`).
  - `fuente(nombre: str, texto: str) -> dict`: a partir de la nota de `Diario/` devuelve:
    - `diario_id`;
    - `fecha` (datetime local deducido del nombre `AAAA-MM-DD_HH-MM-SS_…`);
    - `duracion_segundos`;
    - `origen`: `'PC'` si el id coincide con `diary.CAPTURE_ID` (sin `_recuperado`), si no `'celular'`;
    - `audio` (el embed `![[Diario/…]]` exacto);
    - `transcripcion` (texto bajo `## Transcripción`, sin los `> `).
  - `buscar_lectura(notas: dict[str, str], diario_id: str) -> str | None`: ruta de la lectura que tiene `diario_id` en sus propiedades o, en las antiguas, que incrusta el audio de ese id.
  - `armar_lectura(fuente: dict, escrito: dict, conexiones: list[tuple[str, str]], revision: str) -> str`: la ficha completa con el esqueleto de `AGENTS.md` («Presentación del archivo»), en este orden:
    - propiedades;
    - `[!miga]` con `[[Mi diario]]`;
    - `# título`;
    - la línea de contexto, como en «7 de diciembre de 2026 · 01:39 · 10 min 22 s · grabado en el celular»;
    - el audio;
    - `## Relato`, la línea `[!fuente]` y el relato, o «Mis palabras» abierta si `relato` es `None`;
    - `[!kira] Lectura de Kira`;
    - `[!conexiones] Conectado con`;
    - `[!palabras]- Mis palabras`, con `![[Diario/<id>#Transcripción]]`.
  - `contexto_lectura(fuente: dict) -> str`: solo esa línea de contexto. Usa los meses en español y omite los segundos si la duración es menor de un minuto («29 s»).

- [ ] **Paso 1: escribir las pruebas que fallan**

```python
class BovedaTests(unittest.TestCase):
    def test_week_of_sunday_night(self):
        self.assertEqual(kira_boveda.lunes(datetime(2026, 12, 13, 23, 30)), '2026-12-07')
        self.assertEqual(kira_boveda.lunes(datetime(2026, 12, 7, 0, 5)), '2026-12-07')

    def test_contexto_lectura(self):
        f = dict(fecha=datetime(2026, 12, 7, 1, 39), duracion_segundos=622.293, origen='celular')
        self.assertEqual(kira_boveda.contexto_lectura(f), '7 de diciembre de 2026 · 01:39 · 10 min 22 s · grabado en el celular')
        f.update(duracion_segundos=28.5, origen='PC')
        self.assertTrue(kira_boveda.contexto_lectura(f).endswith('· 29 s · grabado en el PC'))

    def test_reglas_por_etapa(self):
        agents = '# X\n\n## La lógica del archivo\nL\n\n## Cómo escribir el relato y la lectura\nE\n\n## Otra\nO\n'
        self.assertIn('E', kira_boveda.reglas(agents, 'escribir'))
        self.assertNotIn('O', kira_boveda.reglas(agents, 'escribir'))
        self.assertIn('L', kira_boveda.reglas(agents, 'integrar'))

    def test_buscar_lectura_antigua_por_audio(self):
        notas = {'Semanas/Vieja.md': '---\ntipo: lectura\n---\n![[Diario/2026-12-07_01-00-00_abc.m4a]]\n'}
        self.assertEqual(kira_boveda.buscar_lectura(notas, '2026-12-07_01-00-00_abc'), 'Semanas/Vieja.md')

    def test_armar_lectura_sin_relato(self):
        ...  # fuente de prueba de 30 s y escrito con relato=None:
        # assert '> [!palabras] Mis palabras' antes de '> [!kira]', y sin '## Relato'

    def test_armar_lectura_con_relato(self):
        ...  # assert, en orden: '[[Mi diario]]', '# Título', contexto, '![[Diario/', '## Relato',
        # '[!fuente]', '[!kira] Lectura de Kira', '[!conexiones] Conectado con', '[!palabras]- Mis palabras',
        # y que leer_nota() del resultado devuelve diario_id, revision_kira y cssclasses
```

- [ ] **Paso 2:** `.venv/Scripts/python.exe -m unittest tests.test_kira_boveda -v`. Resultado esperado: FAIL.
- [ ] **Paso 3:** implementar `kira_boveda.py`.
- [ ] **Paso 4:** volver a correr las pruebas. Resultado esperado: PASS.
- [ ] **Paso 5:** commit `feat(kira): utilidades de notas de la bóveda`.

---

### Tarea 3: Comprobaciones de calidad sin modelo

**Archivos:**
- Crear: `backend/kira_calidad.py`
- Prueba: `tests/test_kira_calidad.py`

**Interfaces:**
- Produce: `comprobar(transcripcion: str, escrito: dict) -> list[str]`. Devuelve observaciones en español, o una lista vacía si todo está bien. Comprueba:
  1. Cada texto entre « » del relato y de `lectura_kira` existe en la transcripción. Cada trozo separado por `[…]` o `[...]` se busca por separado y en orden.
  2. `cita_destacada` existe del mismo modo.
  3. Cada cifra del relato (`\d+(?:[.,]\d+)?`) aparece en la transcripción, comparando solo los dígitos (`40 %` = `40%`).
  4. El relato, si no es `None`, no está vacío y no repite un párrafo.

  La comparación de textos normaliza a minúsculas, une los espacios y quita los signos de puntuación de los bordes y las comillas, pero no cambia las palabras.

- [ ] **Paso 1: escribir las pruebas que fallan**

```python
T = 'Comprobé que casi el 40% de las cajas eran azules. Y era como, wow, tiene toda la razón.'

class CalidadTests(unittest.TestCase):
    def test_todo_bien(self):
        e = dict(relato='Pablo comprobó que casi el 40 % … «Tiene toda la razón.»', lectura_kira='Sí.', cita_destacada='Tiene toda la razón.')
        self.assertEqual(kira_calidad.comprobar(T, e), [])

    def test_quote_with_ellipsis_and_percent(self):
        e = dict(relato='«Comprobé que casi el 40% […] azules.»', lectura_kira='', cita_destacada='Y era como, wow […] razón.')
        self.assertEqual(kira_calidad.comprobar(T, e), [])

    def test_cita_inventada_y_cifra_ajena(self):
        e = dict(relato='«Nunca usé Excel.» Fue el 55 %.', lectura_kira='', cita_destacada='Algo que no dijo.')
        obs = kira_calidad.comprobar(T, e)
        self.assertEqual(len(obs), 3)
        self.assertTrue(any('55' in o for o in obs))

    def test_parrafo_repetido(self):
        e = dict(relato='Uno.\n\nUno.', lectura_kira='', cita_destacada='Tiene toda la razón.')
        self.assertTrue(kira_calidad.comprobar(T, e))
```

- [ ] **Paso 2:** `.venv/Scripts/python.exe -m unittest tests.test_kira_calidad -v`. Resultado esperado: FAIL.
- [ ] **Paso 3:** implementar `kira_calidad.py`.
- [ ] **Paso 4:** volver a correr las pruebas. Resultado esperado: PASS.
- [ ] **Paso 5:** commit `feat(kira): comprobaciones de citas y cifras`.

---

### Tarea 4: Registro local, correcciones y ejemplos

**Archivos:**
- Crear: `backend/kira_registro.py`
- Prueba: `tests/test_kira_registro.py`

**Interfaces:**
- Consume: `kira_boveda.leer_nota` y `kira_boveda.seccion` (Tarea 2).
- Produce, con `class Registro` (`Registro(carpeta: Path)`, que crea la carpeta si falta):
  - `textos_kira(cuerpo: str) -> dict`: `{'relato': …, 'lectura_kira': …}` extraídos de una lectura. El relato es el texto bajo `## Relato` sin la línea `[!fuente]`; la lectura es el contenido del callout `[!kira]`, sin los `> `.
  - `publicar(diario_id: str, ruta: str, textos: dict) -> None`: guarda `lecturas/<id>.json` con:
    - `ruta`;
    - `kira`: los textos;
    - `hash`: SHA-256 del JSON de los textos;
    - `piezas`: se conservan si ya existían;
    - `correcciones`: la lista de correcciones anteriores `{fecha, kira, pablo}`, que también se conserva. Así, una corrección de Pablo sigue siendo ejemplo aunque la lectura se rehaga.
  - `guardar_piezas(diario_id: str, piezas: list[dict]) -> None`. Cada pieza es `{'nota': ruta, 'tipo': 'semana_linea'|'semana_hilo'|'semana_resumen'|'hito'|'aparicion'|'idea'|'destacado'|'fragmento', 'texto': str}`.
  - `piezas(diario_id: str) -> list[dict]`.
  - `corregidas(notas: dict[str, str]) -> list[str]`: los `diario_id` cuyas secciones actuales difieren del hash guardado.
    - A cada uno le agrega `{fecha, kira, pablo}` a `correcciones` y actualiza `hash` al texto de Pablo, para que la misma corrección no se detecte dos veces.
    - Si solo cambió una conexión, no hay corrección.
  - `ejemplos(notas: dict[str, str], excluir: str | None, limite: int = 15000) -> tuple[list[str], dict | None]`:
    - Devuelve hasta tres ejemplos: primero los textos de Pablo de las correcciones, de la más reciente a la más antigua, armados como `## Relato` + `[!kira]`; después las lecturas completas con `ejemplo: true`. No incluye `excluir` y se corta al pasar `limite` caracteres.
    - También devuelve el par `{'antes': kira, 'despues': pablo}` de la corrección más reciente, o `None`.
  - `guardar_anterior(diario_id: str, texto: str) -> None`: escribe `anteriores/<id>-<AAAAMMDD-HHMMSS>.md`.
  - `anotar(evento: dict) -> None`: agrega una línea a `revisiones.jsonl` con `fecha` incluida.

- [ ] **Paso 1: escribir las pruebas que fallan**

```python
class RegistroTests(unittest.TestCase):
    # setUp: Registro(tmp/'kira') y lectura() que arma una lectura mínima con
    # '## Relato', '> [!kira] Lectura de Kira' y '> [!conexiones] Conectado con'
    def test_correccion_detectada_una_vez(self):
        r.publicar('id1', 'Semanas/L.md', r.textos_kira(lectura('Relato A', 'Kira A')))
        notas = {'Semanas/L.md': lectura('Relato A', 'Kira A', conexion='[[Otra]]')}
        self.assertEqual(r.corregidas(notas), [])                      # solo cambió una conexión
        notas = {'Semanas/L.md': lectura('Relato de Pablo', 'Kira A')}
        self.assertEqual(r.corregidas(notas), ['id1'])
        self.assertEqual(r.corregidas(notas), [])                      # no se repite

    def test_ejemplos_prioriza_correcciones_y_respeta_limite(self):
        # id1 corregida y dos lecturas con ejemplo: true (una de 20.000 caracteres)
        textos, par = r.ejemplos(notas, excluir=None)
        self.assertIn('Relato de Pablo', textos[0])
        self.assertEqual(par, {'antes': {'relato': 'Relato A', 'lectura_kira': 'Kira A'},
                               'despues': {'relato': 'Relato de Pablo', 'lectura_kira': 'Kira A'}})
        self.assertLessEqual(sum(map(len, textos)), 15000)
        self.assertFalse(any('Relato de Pablo' in t for t in r.ejemplos(notas, excluir='id1')[0]))

    def test_piezas_se_conservan_al_republicar(self):
        r.guardar_piezas('id1', [dict(nota='Proyectos/P.md', tipo='hito', texto='- **2021.** X.')])
        r.publicar('id1', 'Semanas/L.md', dict(relato='B', lectura_kira='B'))
        self.assertEqual(len(r.piezas('id1')), 1)

    def test_correccion_sigue_siendo_ejemplo_tras_rehacer(self):
        # id1 corregida → publicar('id1', …, textos nuevos de Kira)
        # assert: ejemplos(notas, None)[0][0] contiene 'Relato de Pablo'
```

- [ ] **Paso 2:** `.venv/Scripts/python.exe -m unittest tests.test_kira_registro -v`. Resultado esperado: FAIL.
- [ ] **Paso 3:** implementar `kira_registro.py`.
- [ ] **Paso 4:** volver a correr las pruebas. Resultado esperado: PASS.
- [ ] **Paso 5:** commit `feat(kira): registro local de lecturas, correcciones y ejemplos`.

---

### Tarea 5: Aplicar piezas a las notas

**Archivos:**
- Crear: `backend/kira_piezas.py`
- Prueba: `tests/test_kira_piezas.py`

**Interfaces:**
- Consume: `kira_boveda` (Tarea 2).
- Produce:
  - `class PiezaInvalida(ValueError)`.
  - `aplicar(notas: dict[str, str], lectura: str, fuente: dict, ops: dict, previas: list[dict], vigentes: set[str]) -> tuple[dict[str, str], list[dict]]`. Recibe las notas actuales, la ruta de la lectura, la fuente (Tarea 2), las operaciones del esquema `integrar`, las piezas que dejó antes esta misma lectura (Tarea 4) y los textos de esas piezas que siguen intactos en la bóveda. Devuelve las notas cambiadas (solo las que cambian, con su contenido final) y las piezas nuevas que se deben registrar.

  Reglas, en este orden:
  1. **Reemplazo.** Una pieza previa cuyo texto sigue en su nota y está en `vigentes` se reemplaza por la nueva del mismo tipo y nota. Si la nueva versión no produce esa pieza, se borra.
     - Una pieza previa que Pablo editó (su texto ya no está) se deja y se informa como `{'tipo': 'respetada', …}` en la lista devuelta.
     - Las piezas de otras lecturas nunca se tocan.
  2. **Semana** `Semanas/<lunes>.md`, creada con el esqueleto de semana de «La lógica del archivo» si no existe:
     - `resumen` reemplaza la propiedad;
     - `hilo` reemplaza los párrafos entre la línea de contexto y `## Grabaciones`;
     - `linea` va en `> [!grabaciones]` ordenada por hora, y el programa le agrega al final ` [[Diario/<id>|Transcripción]]` si falta;
     - la línea de contexto se recalcula: «Del 7 al 13 de diciembre de 2026 · N grabaciones».
  3. **Creación.**
     - Si es `nueva`, se crea `Proyectos/<nombre>.md` con el esqueleto de creación (propiedades `tipo: proyecto`, `titulo`, `resumen`, `estado` y `cssclasses`; miga `[[Mis creaciones]]`; contexto «Creación · <inicio> · <estado>»; propósito; `## Historia`; conexiones).
     - `hito` se inserta como línea en `## Historia`, antes de la línea que empieza con `antes_de` o al final.
     - `completa` reemplaza la línea exacta `anterior`. Si no la encuentra, o si `nueva` pierde algún `[[enlace]]` de `anterior`, lanza `PiezaInvalida`.
  4. **Biblioteca.**
     - Si es `nueva`, se crea con el esqueleto de biblioteca.
     - `aparicion` se inserta en `## Cómo fue apareciendo`, ordenada por la fecha con que empieza cada párrafo.
     - `idea_actual` reemplaza el primer párrafo.
     - La línea de contexto («Biblioteca · aparece en N grabaciones, desde el …») se recalcula.
  5. **Portada** (`Semanas/Cuaderno de portada.md`).
     - `destacado` reemplaza el callout bajo `## Destacado` solo si `fuente['fecha']` es más reciente que la fecha del destacado actual.
     - `fragmento.linea` reemplaza la línea cuyo rótulo es `sale`, o se agrega si hay menos de cuatro.
  6. **Conexiones.** Se agregan en ambos sentidos, sin duplicar: lectura ↔ semana, lectura ↔ cada creación y tema tocado, semana → cada creación y tema.
  7. **Seguridad.**
     - Si falta un encabezado esperado, se crea en su lugar.
     - Antes de devolver, verifica que toda línea `- **` de `## Historia`, todo párrafo de `## Cómo fue apareciendo` y todo `[[enlace]]` de cada nota cambiada sigan presentes, salvo los que la regla 1 reemplazó o borró. Si falta alguno, lanza `PiezaInvalida`.
     - Las rutas nuevas deben pasar la expresión de destinos de las restricciones globales.

- [ ] **Paso 1: escribir las pruebas que fallan** (con notas sintéticas mínimas que siguen el esqueleto)

```python
class PiezasTests(unittest.TestCase):
    def test_inserta_sin_duplicar_y_es_idempotente(self):
        cambiadas, piezas = kira_piezas.aplicar(notas, L, fuente, ops, [], set())
        notas2 = {**notas, **cambiadas}
        vig = {p['texto'] for p in piezas}
        cambiadas2, _ = kira_piezas.aplicar(notas2, L, fuente, ops, piezas, vig)
        final = {**notas2, **cambiadas2}
        self.assertEqual(final['Proyectos/P.md'].count(ops['creaciones'][0]['hito']['texto']), 1)
        self.assertEqual(final['Semanas/2026-12-07.md'].count('[[Diario/ID|Transcripción]]'), 1)

    def test_rehacer_borra_solo_piezas_propias(self):
        # P.md tiene un hito de otra lectura y uno de esta; las nuevas ops no traen hito
        # assert: el de otra lectura sigue y el propio desaparece

    def test_pieza_editada_por_pablo_se_respeta(self):
        # vigentes vacío para el hito propio → el hito editado sigue y aparece {'tipo': 'respetada'}

    def test_rechaza_borrar_historia(self):
        ops_malas = ...  # completa.anterior existe, pero nueva pierde un [[enlace]]
        with self.assertRaises(kira_piezas.PiezaInvalida):
            kira_piezas.aplicar(notas, L, fuente, ops_malas, [], set())

    def test_grabaciones_en_orden_y_contexto_recalculado(self):
        # semana con 00:07 y 03:17; la nueva es 01:39 → queda al medio y el contexto dice '3 grabaciones'

    def test_crea_semana_y_encabezado_faltante(self):
        # sin Semanas/2026-12-14.md y con P.md sin '## Historia' → ambos se crean y no hay error

    def test_destacado_solo_si_es_mas_reciente(self):
        # portada con destacado del 7 de diciembre; fuente del 6 → la portada no cambia
```

- [ ] **Paso 2:** `.venv/Scripts/python.exe -m unittest tests.test_kira_piezas -v`. Resultado esperado: FAIL.
- [ ] **Paso 3:** implementar `kira_piezas.py`.
- [ ] **Paso 4:** volver a correr las pruebas. Resultado esperado: PASS.
- [ ] **Paso 5:** commit `feat(kira): integración por piezas sin reescribir notas`.

---

### Tarea 6: Etapas con el modelo (escribir, revisar, integrar)

**Archivos:**
- Crear: `backend/kira_etapas.py`
- Prueba: `tests/test_kira_etapas.py`

**Interfaces:**
- Consume: `kira_motor.ejecutar`, `kira_boveda.reglas/indice`, `kira_calidad.comprobar` y `Registro.ejemplos`.
- Produce:
  - `escribir(fuente: dict, agents: str, notas: dict, ejemplos: tuple, ejecutar, observaciones: list[str] | None = None, titulo: str | None = None) -> dict`: respuesta del esquema `escribir`. Si llega `titulo`, se conserva aunque el modelo proponga otro.
  - `revisar(fuente: dict, escrito: dict, agents: str, ejecutar) -> list[str]`: junta `kira_calidad.comprobar` con `sin_respaldo`, `omisiones` y `confusas` del modelo, cada uno con su prefijo («Sin respaldo: …»).
  - `escribir_y_revisar(fuente, agents, notas, ejemplos, ejecutar, titulo=None) -> tuple[dict, list[str], list[str]]`: escribe y revisa. Si hay observaciones, escribe una sola vez más con ellas y vuelve a revisar. Devuelve `(escrito_final, observaciones_iniciales, observaciones_finales)`.
  - `integrar(fuente: dict, lectura: str, escrito: dict, agents: str, notas: dict, ejecutar) -> dict`: respuesta del esquema `integrar`. Al modelo se le envía solo:
    - la semana del lunes de la fuente, si existe;
    - las notas de `escrito['relacionadas']` que existen;
    - el Cuaderno de portada;
    - la lectura ya armada;
    - `reglas(agents, 'integrar')`.

  `ejecutar` es `functools.partial(kira_motor.ejecutar, config=…, tmp=…)`, con la firma `ejecutar(etapa, prompt) -> dict`.

  **Prompts.** Son constantes del módulo, genéricas y en español, sin texto personal. Cada uno dice la tarea en dos o tres frases, adjunta la guía, los ejemplos («Lecturas aprobadas por Pablo; imita su manera de narrar, no su contenido»), el par «antes y después» si existe («Así corrigió Pablo una lectura tuya»), el índice o las notas, y los datos de la grabación como JSON. Para `revisar`: «Compara el relato con la transcripción. Señala solo problemas reales; listas vacías si no hay».

- [ ] **Paso 1: escribir las pruebas que fallan**, con un `ejecutar` falso que responde por etapa y guarda los prompts.

```python
class EtapasTests(unittest.TestCase):
    def test_una_sola_correccion_y_segunda_revision(self):
        # escribir devuelve primero una cita inventada y después una correcta; revisar del modelo devuelve listas vacías
        escrito, antes, despues = kira_etapas.escribir_y_revisar(fuente, AGENTS, notas, ([], None), falso)
        self.assertTrue(antes)
        self.assertEqual(despues, [])
        self.assertEqual([e for e, _ in falso.llamadas], ['escribir', 'revisar', 'escribir', 'revisar'])

    def test_sin_observaciones_no_corrige(self):
        # llamadas == ['escribir', 'revisar']

    def test_prompt_escribir_no_carga_la_boveda(self):
        # notas incluye un Proyecto cuyo cuerpo tiene 'CONTENIDO-PRIVADO' y un resumen 'Resumen breve'
        prompt = falso.llamadas[0][1]
        self.assertIn('Resumen breve', prompt)
        self.assertNotIn('CONTENIDO-PRIVADO', prompt)

    def test_integrar_solo_notas_relacionadas(self):
        # relacionadas=['Proyectos/A.md']; existe también Proyectos/B.md
        # assert: el contenido de A está en el prompt y el de B no

    def test_titulo_se_conserva_al_rehacer(self):
        # titulo='Título elegido' → escrito['titulo'] == 'Título elegido'
```

- [ ] **Paso 2:** `.venv/Scripts/python.exe -m unittest tests.test_kira_etapas -v`. Resultado esperado: FAIL.
- [ ] **Paso 3:** implementar `kira_etapas.py`.
- [ ] **Paso 4:** volver a correr las pruebas. Resultado esperado: PASS.
- [ ] **Paso 5:** commit `feat(kira): etapas de escritura, revisión e integración`.

---

### Tarea 7: Orquestación en `organize` y estado en el diario

**Archivos:**
- Modificar: `backend/diary_week.py` (reemplazar el cuerpo de `organize`; conservar `source_links`)
- Modificar: `backend/diary-server.py:127-128` (pasar `avisar` para el estado por etapa)
- Modificar: `tests/test_diary_week.py` (las pruebas pasan a simular `ejecutar` en vez de `subprocess.run`, y se conservan sus tres casos)
- Borrar: `backend/diary-week-schema.json` cuando nada lo use (`Start-DiaryWeek.ps1` exige `-Schema`)

**Interfaces:**
- Consume: todo lo anterior.
- Produce: `organize(diary: Path, work: Path, estado: Path | None = None, ejecutar=None, avisar=None) -> tuple[int, str]`.
  - Por defecto, `estado = ROOT / 'data/local/kira'`. `ejecutar` es `partial(kira_motor.ejecutar, config=configuration(), tmp=…)`. `avisar(texto)` actualiza el mensaje del diario y es opcional.
  - Devuelve la cantidad de grabaciones integradas y un resumen para el diario.

**Orden de un ciclo:**
1. Leer las notas de Semanas, Proyectos y Conocimientos con la misma validación de rutas que hoy, y `AGENTS.md`.
2. **Correcciones.** Para cada `Registro.corregidas(notas)`:
   - volver a integrar a partir de los textos de Pablo (sin escribir ni revisar), pasando como `vigentes` las piezas registradas cuyo texto sigue en su nota;
   - anotar las piezas respetadas.
3. **Rehacer.** Para cada lectura con `rehacer: true`:
   - `guardar_anterior`;
   - `escribir_y_revisar` con su título;
   - volver a armar la lectura conservando `diario_id`, el audio y las conexiones;
   - integrar;
   - quitar `rehacer`.
4. **Pendientes.** Las fuentes sin enlace en Semanas, ordenadas por fecha. Para cada una:
   - Si `buscar_lectura` ya la encuentra (la integración había fallado), saltar a integrar.
   - Si no:
     - `escribir_y_revisar`;
     - armar la lectura en `Semanas/<titulo>.md`; si ya existe otra con ese nombre, agregar ` (2)`;
     - escribirla;
     - `Registro.publicar`.
   - Después:
     - integrar;
     - comprobar, igual que hoy, que ninguna nota cambió desde que se leyó;
     - escribir primero las notas que no son semanas y al final la semana;
     - `guardar_piezas`;
     - anotar en `revisiones.jsonl`: `diario_id`, motores, observaciones iniciales y finales, y piezas respetadas.
   - Si una fuente falla con `MotorError`, `PiezaInvalida` o un conflicto:
     - anotar el error;
     - seguir con la siguiente;
     - esa fuente queda pendiente.
5. Actualizar `notas` en memoria después de cada escritura, para que la siguiente grabación parta del texto nuevo.
6. **Mensajes de estado:**
   - «Kira está escribiendo la lectura i de n…»;
   - «Kira está revisando la lectura i de n…»;
   - «Kira está integrando la lectura i de n…».

   Resumen final: «Semana guardada en Coppermind.» más una línea por grabación con su título y, si corresponde, «(con observaciones)». Si alguna falló: «N grabaciones quedaron pendientes: <etapa> — <mensaje>.»

- [ ] **Paso 1: escribir las pruebas que fallan** (bóveda temporal sintética y `ejecutar` falso)

```python
class OrganizeTests(unittest.TestCase):
    def test_flujo_completo_publica_lectura_y_enlace(self):
        count, msg = organize(diary, work, estado, falso)
        self.assertEqual(count, 1)
        semana = (vault / 'Semanas/2026-12-07.md').read_text(encoding='utf-8')
        self.assertIn('[[Diario/2026-12-07_01-00-00_abc|Transcripción]]', semana)
        lectura = next(p for p in (vault / 'Semanas').glob('*.md') if 'tipo: lectura' in p.read_text(encoding='utf-8'))
        self.assertIn('revision_kira: ok', lectura.read_text(encoding='utf-8'))

    def test_resume_after_failed_integration(self):
        # primer organize: integrar lanza MotorError → la lectura existe y la semana no enlaza la fuente
        # segundo organize: assert sin llamadas a 'escribir', una a 'integrar', y la lectura conserva su título

    def test_two_sources_same_week(self):
        # dos fuentes del mismo lunes → la semana termina con ambas líneas en orden y sin RuntimeError

    def test_correction_then_new_source(self):
        # lectura publicada e integrada; Pablo cambia el relato; además llega una fuente nueva
        # assert, en orden: 'integrar' (propagación) y luego 'escribir', 'revisar', 'integrar';
        # el hito de la creación refleja el texto propagado

    def test_rehacer_quita_la_marca_y_guarda_anterior(self):
        # lectura con rehacer: true → después ya no tiene 'rehacer', conserva el título y existe anteriores/<id>-*.md

    def test_conflicting_edit_retained(self):        # conservada: una nota cambia durante el análisis
    def test_already_linked_skips_model(self):       # conservada: sin pendientes no se llama al modelo
    def test_falla_una_fuente_sigue_la_otra(self):
        # la primera falla en 'escribir' y la segunda se integra; count == 1 y el mensaje dice '1 grabación quedó pendiente'
```

- [ ] **Paso 2:** `.venv/Scripts/python.exe -m unittest tests.test_diary_week -v`. Resultado esperado: FAIL.
- [ ] **Paso 3:** implementar `organize` y pasar `avisar=lambda t: week_status('organizing', t + warning, start)` desde `diary-server.py`.
- [ ] **Paso 4:** correr todas las pruebas de Python, `node scripts/check.mjs` y `node --test tests/*.test.mjs`. Resultado esperado: todo PASS.
- [ ] **Paso 5:** commit `feat(kira): organizar por etapas, correcciones y rehacer`.

---

### Tarea 8: Comparación de modelos, ejemplos iniciales y documentación

**Archivos:**
- Crear: `scripts/compare-kira.py`
- Modificar: `docs/DIARIO_COPPERMIND.md`, en el párrafo de Kira y en «Revisar ahora»
- Modificar en la bóveda (fuera del repositorio, sin commit):
  - `AGENTS.md`, sección «Cómo trabaja Kira»;
  - `ejemplo: true` en las dos lecturas que el responsable ya reescribió.
- Prueba: `tests/test_kira_comparacion.py`

**Interfaces:**
- Consume: `kira_etapas.escribir_y_revisar`, `kira_motor.ejecutar`, `kira_boveda.fuente` y `armar_lectura`.
- Produce: `scripts/compare-kira.py <diario_id> [<diario_id> …]`.
  - Para cada id, ejecuta `escribir_y_revisar` con `kira_modelos` igual a `codex` y luego a `claude`, excluyendo esa lectura de los ejemplos.
  - Escribe `data/local/kira/comparacion/<id>-A.md` y `-B.md`, con la asignación al azar guardada en `clave.json`.
  - Escribe `comparacion/resumen.json` con las observaciones por motor.
  - No toca la bóveda.

- [ ] **Paso 1: escribir la prueba que falla.** Con un `ejecutar` falso por motor, comprueba que:
  - se crean `A.md`, `B.md` y `clave.json` por id;
  - `clave.json` tiene ambos motores;
  - la bóveda no cambió (hash de los archivos antes y después).
- [ ] **Paso 2:** `.venv/Scripts/python.exe -m unittest tests.test_kira_comparacion -v`. Resultado esperado: FAIL.
- [ ] **Paso 3:** implementar el script y actualizar `docs/DIARIO_COPPERMIND.md` con:
  - las etapas;
  - `rehacer`, `ejemplo` y `revision_kira`;
  - `kira_modelos`;
  - la comparación.
- [ ] **Paso 4:** volver a correr las pruebas. Resultado esperado: PASS.
- [ ] **Paso 5:** con permiso del responsable, editar `AGENTS.md` de la bóveda («Cómo trabaja Kira»: las tres etapas, que las correcciones se propagan, `rehacer`) y marcar los dos ejemplos iniciales. Antes, hacer un respaldo en `C:\Users\pablo\AppData\Local\Coppermind\Respaldos\antes-kira-etapas-<fecha>`.
- [ ] **Paso 6:** registrar en `EXPERIMENTS.md` el protocolo de la comparación antes de ejecutarla:
  - hipótesis;
  - las tres grabaciones del 7 de diciembre (01:39, 02:40 y 03:17);
  - lectura a ciegas;
  - criterio: gana el motor preferido en al menos dos de tres y, a igualdad, el que tenga menos observaciones.

  Hacer el commit solo de la entrada nueva: con `git add -p`, porque el archivo tiene cambios ajenos.
- [ ] **Paso 7:** commit `feat(kira): comparación de modelos y documentación`.
