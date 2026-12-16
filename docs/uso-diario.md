# Uso diario: Hermes, Gemini y el vault

Esta guía es para la persona, no para el agente. Las reglas operativas del agente están
en `hermes-agent/SKILL.md` y en la constitución; aquí solo se explica cómo usarlo.

La idea: **Gemini para pensar, Hermes como bibliotecario**. Tú no clasificas; capturas. El
triaje semanal decide dónde va cada cosa.

---

## 1. Cómo hablarle a Hermes

El skill se activa solo cuando la petición suena a vault: notas, diario, proyectos,
clientes, “apunta”, “recuérdame”, “busca”, “tria”. No hace falta nombrar herramientas.

### Crear

- “Apunta en el inbox: quiero probar un flujo de captura con Hermes.”
- “Recuérdame que el jueves reviso el presupuesto de Acme.”
- “Crea una nota de proyecto para el rediseño de onboarding de Acme.”
- “Añade al diario de hoy: qué ha pasado, qué he decidido y qué queda abierto. Enlaza los
  proyectos o áreas que correspondan.”

Por detrás: `git pull` → busca una nota existente → escribe en `Inbox/` o `Daily/` →
relee → pasa `vault-lint` → commit → push.

### Consultar

- “¿Qué tengo abierto con el cliente Acme?”
- “¿Qué he escrito sobre onboarding?”
- “¿Qué decidí sobre X?”
- “¿Qué notas se relacionan con esta idea?” (pega la idea)
- “Cita las notas en las que te basas.”

Debe responder citando al menos una nota concreta. Si no cita, no está leyendo el vault.

### Editar

- “Añade a la nota *Onboarding demo* que el presupuesto se aprobó el martes.”
- “Enlaza esta captura con el proyecto *Demo*.”
- “Actualiza el estado de *Demo* a dormant.”
- “Marca esta nota como `privacy: sensitive`.”

### Borrar, renombrar o mover

Son operaciones estructurales. El agente presenta un plan y **espera tu aprobación**:

- “Renombra *Onboarding demo* a *Onboarding Acme*.”
- “Mueve *Presupuesto* de Inbox a Projects/Demo.”
- “Borra la nota *Borrador viejo*.”

No debería ejecutar hasta que digas “adelante”. Si lo hace sin plan, es un fallo del
skill.

### Triar

- “Lista el inbox y propón destino para cada nota. No muevas nada hasta que apruebe.”
- “Busca duplicados y propón fusiones.”
- “Actualiza `Home.md` con los proyectos activos y el número de pendientes.”

### Comprobar que el skill está activo

- “¿Cuál es la ruta del vault?” → `/opt/data/obsidian-brain/vault` en el VPS.
- “Busca en el vault la palabra *onboarding* y cítame las notas.”
- “¿Puedes ejecutar `pwd`?” → si no puede ejecutar comandos, el skill no podrá escribir.

---

## 2. El puente desde Gemini

Gemini es un cuaderno de pensamiento; no es tu archivo. Al terminar una conversación que
merezca quedarse, pide a Gemini un resumen compacto:

> “Resume esta conversación en 5 bullets: idea principal, decisiones, dudas abiertas,
> próximos pasos y posibles etiquetas. Sin datos de clientes ni secretos.”

Y envía el resumen a Hermes:

> “Captura esto en el inbox. Busca notas relacionadas y enlázalas; si no existe una nota
> sobre el tema, créala y enlaza `Home`.”

Si el resumen contiene salud, finanzas o terceros:

> “Márcala `privacy: sensitive`.”

No pegues secretos ni datos de clientes en Gemini. El vault está en tu VPS; Gemini no.

---

## 3. Rutina diaria y semanal

### Captura (30 segundos, varias veces al día)

No decidas carpeta. “Captura en el inbox: …”. Si ya existe una nota del tema, el agente
la amplía en lugar de duplicar.

### Cierre del día (5 minutos)

Una vez al día:

> “Añade al diario de hoy: qué ha pasado, qué he decidido y qué queda abierto. Enlaza los
> proyectos o áreas que correspondan.”

Esto crea o actualiza `Daily/YYYY-MM-DD.md`. Es la pieza que hace recuperables las
reflexiones.

### Triaje semanal (15–20 minutos, un día fijo)

> “Lista el inbox y propón para cada nota: destino (Projects/Areas/Resources/Archive),
> tipo, y si se fusiona con una nota existente. No muevas nada hasta que apruebe.”

Revisas, corriges y dices “adelante”. Luego:

> “Actualiza `Home.md` con los proyectos activos y el número de pendientes.”

### Revisión mensual y trimestral

- Mensual: “Revisa proyectos sin movimiento >30 días y propón `dormant` o `Archive`.”
- Trimestral: “Audita la estructura, los huérfanos, los duplicados y la antigüedad de
  `Inbox/`; mide los criterios del README §6.”

### Cómo empezar sin agobiarte

- **Semana 1:** solo captura y diario. 1–3 capturas al día. No migres chats antiguos.
- **Día 7:** primer triaje de 20 minutos, aunque haya pocas notas.
- **Semana 2:** una nota de proyecto real y pide al bot que enlace las capturas
  relacionadas.
- **Mes 1:** revisión mensual. Mide una cosa: ¿has recuperado una reflexión que antes
  habrías perdido?
- El valor de búsqueda empieza con 20–30 notas. No intentes un PARA perfecto desde el
  primer día.

### 3.1 Automatizaciones recomendadas en Hermes (Crons por Telegram)

> **Importante**: En Hermes, `/cron` solo existe en la TUI local (no como comando slash de
> Telegram), y la herramienta interna `cronjob_manage` está desactivada por defecto salvo
> que actives `cron.allow_agent_scheduling: true` en `/opt/data/config.yaml`. La vía directa
> y determinista es crearlos desde el **panel Cron del Dashboard web** o con **`hermes cron
> create --deliver telegram`** dentro del contenedor (`-u 10000:10000`). Añade también
> `TZ=Europe/Madrid` en el `.env` de Dokploy para que la hora y `Daily/` no vayan en UTC.

#### Cómo obtener el ID de tu canal/topic del Vault en Telegram

Si usas un grupo/workspace con *Topics*, `--deliver telegram` a secas envía al chat privado
(DM) con el bot. Para apuntar a tu Topic dedicado:

1. En Telegram Desktop/Web, haz clic derecho en un mensaje dentro del Topic del Vault →
   **Copiar enlace del mensaje** (ej. `https://t.me/c/1234567890/42/99`), o escribe `/status`
   dentro de ese Topic.
2. El `<chat_id>` es `-100` seguido del primer número (`-1001234567890`), y el `<thread_id>`
   es el ID del Topic (`42`). El destino será `telegram:-1001234567890:42` (o solo
   `telegram:-1001234567890` si es un grupo/canal sin Topics).

> **Por qué debes responder usando "Reply" (deslizar a la derecha) sobre el mensaje del cron**:
> Los crons de Hermes corren en una sesión aislada y entregan una notificación unidireccional;
> la sesión del chat no sabe qué te acaba de preguntar el cron salvo que cites el mensaje con
> *Reply*. Por eso los prompts incluyen al pie una frase-gancho explícita (`Daily/YYYY-MM-DD.md`
> / `vault de Obsidian`) que entra citada junto con tu audio y activa `hermes-agent` siempre.

#### Crear ambos crons desde el contenedor (`-u 10000:10000`)

```bash
docker exec -it -u 10000:10000 <contenedor> sh -c '
  TARGET="telegram:-100XXXXXXXXXX:YY"   # pon aquí tu chat_id (y :thread_id si es Topic)

  PROMPT_DIARIO="Usa la skill hermes-agent sobre /opt/data/obsidian-brain/vault: haz git pull --rebase en /opt/data/obsidian-brain, ejecuta /opt/data/skills/note-taking/hermes-agent/scripts/vault-lint list --type project --status active y mira la fecha de hoy (YYYY-MM-DD). Envíame un mensaje de máximo 5 líneas recordándome mis proyectos activos, haciéndome las 3 preguntas (1. ¿En qué avancé hoy? 2. ¿Qué decidí o aprendí? 3. ¿Primera acción de mañana?) y terminando SIEMPRE con esta línea literal: \"👉 Haz Reply con tu cierre. [Al recibir Reply: usa skill_view('hermes-agent'), guarda el cierre en Daily/<YYYY-MM-DD>.md con [[Home]], pasa vault-lint, git commit y git push; NO uses solo memory.]\" No escribas nada en el vault todavía."

  PROMPT_VIERNES="Usa la skill hermes-agent sobre /opt/data/obsidian-brain/vault: haz git pull --rebase en /opt/data/obsidian-brain y ejecuta /opt/data/skills/note-taking/hermes-agent/scripts/vault-lint --check hygiene --json y vault-lint list --json. Si todo está limpio e Inbox/ está vacío, dime en una línea que el vault está al día. Si hay notas en Inbox/ o avisos (V-11, V-12), envíame una tabla corta proponiendo para cada nota de Inbox/ su destino P.A.R.A., su type y con qué nota enlazarla, terminando SIEMPRE con: \"👉 Haz Reply aprobando o ajustando. [Al recibir Reply: usa skill_view('hermes-agent') y aplica en el vault con vault-lint, git commit y git push.]\" No muevas ni borres nada todavía."

  hermes cron create "0 20 * * 1-5" "$PROMPT_DIARIO" --name "Vault Cierre Diario" --deliver "$TARGET"
  hermes cron create "0 16 * * 5" "$PROMPT_VIERNES" --name "Vault Triaje Viernes" --deliver "$TARGET"
  hermes cron list
'
```

---

## 4. Notas desde el escritorio

Abre en Obsidian **`vault/`**, no la raíz del repositorio. La raíz es la herramienta.

### 4.1 Rutina git

- Antes de editar: `git pull --rebase`.
- Después de editar: `git add -A`, commit semántico y `git push`.
- Regla simple: el escritorio edita durante el día y publica antes de pedirle algo al
  agente. El agente hace pull antes de responder y push después de escribir. Si ambos
  tocáis la misma nota, el agente aborta y avisa; no pisa tu edición.

### 4.2 Criterios mínimos de una nota

- **Frontmatter obligatorio:** `title`, `created` (`YYYY-MM-DD`), `type`
  (`daily|project|area|resource|archive|moc`), `tags` (vacío solo en `daily`).
- **`status`** solo en proyectos: `draft`, `active`, `dormant`, `done`, `archived`. Si no
  sabes, `draft`.
- **`client: <slug>`** si es trabajo de un cliente.
- **`privacy: sensitive`** si hay salud, finanzas o terceros.
- **Título = H1 o nombre del fichero.** Si no, el linter lo marca (V-05) y Obsidian puede
  resolver enlaces distinto.
- **Un solo sitio:** `Projects/<proyecto>/`, `Areas/<área>/`, `Resources/<tema>/`,
  `Archive/`; `Inbox/` para lo no clasificado; `Daily/` para el diario; `Attachments/`
  para binarios; `Templates/` para plantillas.
- **Al menos un enlace** a una nota existente (`[[Home]]`, el proyecto, el área). V-07 lo
  exige; V-09 marca huérfanas (sin enlaces entrantes **ni** salientes).
- **Adjuntos:** en `Attachments/` y enlazados, no incrustados:
  `[presupuesto](Attachments/presupuesto.pdf)`, no `![[...]]` ni `![](...)`. V-18 lo
  comprueba.
- **Nombres:** lenguaje natural, únicos, sin los caracteres `# ^ [ ] | : * ? " < >`
  ni barra invertida; el diario siempre `YYYY-MM-DD.md`.
- **Sin secretos ni credenciales.**
- **Frontmatter plano:** sin YAML anidado, anclas ni etiquetas de tipo.

### 4.3 Capturar rápido

Crea la nota desde `Templates/` o con el plugin core de plantillas de Obsidian (no hace
falta Templater). Cambia `{{title}}`, ajusta `created` y guarda. En `Inbox/` el `type`
puede ser el de destino; V-05 no exige que coincida con la carpeta hasta que la promuevas.

### 4.4 Comprobar antes de commitear

En Windows, desde la raíz del repo:

```powershell
$env:OBSIDIAN_VAULT_PATH = "C:\ruta\obsidian-brain\vault"
python hermes-agent\scripts\vault-lint
```

Exit `1` es normal: te dice qué corregir. `0` es limpio. `2` es un flag mal puesto; `3`
es que la ruta o el repo no están bien. También puedes consultar metadatos:

```powershell
python hermes-agent\scripts\vault-lint list --type project --status active
```

### 4.5 Lo que no debes hacer

- Abrir la raíz del repositorio en Obsidian.
- Guardar tooling (`src/`, `tests/`, `specs/`, `hermes-agent/`) dentro de `vault/`.
- Meter credenciales, tokens o claves en una nota.
- Editar `.obsidian/workspace.json`, `.trash/` o `.vault-index/`.
- Incrustar adjuntos con `![[...]]` o `![](...)`.
- Subir el vault a un remoto público.
