![obsidian-brain — Vault P.A.R.A. en texto plano y Git custodiado por Hermes Agent](docs/assets/readme-banner.svg)

# obsidian-brain

Un vault P.A.R.A. en texto plano, versionado con git, que Hermes puede leer y
modificar desde un VPS sin poder romperlo.

Este documento es para la persona que usa el sistema. Explica cómo montarlo, cómo
usarlo a diario y qué hacer cuando algo falla. **No contiene reglas para el agente**:
esas viven en la skill (`hermes-agent/SKILL.md`) y en la constitución
(`.specify/memory/constitution.md`), y solo ahí. Cualquier regla escrita aquí sería
una instrucción dentro del camino de datos, y el vault trata su contenido como datos,
nunca como órdenes (FR-039, FR-040).

---

## 1. Qué hay en este repositorio

El repositorio tiene **dos raíces**. No es un detalle de estilo: es lo que permite que
el mapa cerrado del vault siga siendo cerrado aunque el proyecto crezca.

```text
obsidian-brain/
├── vault/                 ← EL VAULT. Es lo que abres en Obsidian.
│   ├── Home.md            panel de entrada
│   ├── Projects/  Areas/  Resources/  Archive/
│   ├── Inbox/  Daily/  Attachments/  Templates/
│   └── .obsidian/         configuración del editor (parte, excluida de git)
│
├── hermes-agent/          la skill que se instala en el VPS
│   ├── SKILL.md
│   ├── scripts/vault-lint
│   ├── scripts/vault_semantic.py
│   └── references/conventions.md
│
├── src/vault_lint/        el linter (Python, solo biblioteca estándar)
├── tests/                 sus tests (`unittest`)
├── specs/                 especificaciones de Spec Kit
├── docs/                  guías de despliegue (Dokploy) y de uso diario
├── .vault-index/          índice semántico: estado derivado, fuera del vault, no versionado
├── .env.example           variables de ejemplo para el contenedor de Hermes
├── .gitignore             exclusiones que todo clon hereda
└── .gitattributes         finales de línea y binarios
```

`src/`, `tests/`, `specs/` y `hermes-agent/` **no son parte del vault**. Obsidian abre
`vault/`, no la raíz del repositorio. Si abres la raíz, verás las carpetas de
herramientas dentro de tu vault y el chequeo de mapa cerrado (V-01) fallará — con
razón.

## 2. Requisitos

| Requisito | Versión | Para qué |
| --- | --- | --- |
| `git` | ≥ 2.30 | sincronización **y** mecanismo de deshacer. Sin git no hay vault |
| Python | ≥ 3.11 | `vault-lint` y la búsqueda semántica. Solo biblioteca estándar |
| Obsidian | cualquiera reciente | leer y editar en el escritorio |
| Un VPS | Linux, Debian/Ubuntu | donde corre Hermes y donde vive el hub de git |
| Ollama (opcional) | — | búsqueda semántica: local por defecto; remota solo con opt-in explícito |

En un contenedor (Dokploy), `git` y `python3` deben existir **dentro de la imagen**; el bind
mount conserva los datos, no los paquetes. Si faltan, añádelos al Dockerfile (ver
[`docs/dokploy-vps.md`](docs/dokploy-vps.md)).

No hace falta ningún complemento de Obsidian. Dataview y Templater no son requisitos:
las plantillas usan marcadores de texto plano (`{{title}}`, `{{date}}`) que se
sustituyen a mano o con el plugin de plantillas del núcleo.

## 3. Montarlo desde cero

### 3.1 El hub: un repositorio *bare* en el VPS

Un repositorio *bare* es solo la base de datos de git, sin árbol de trabajo: dentro no
hay ni un `.md`, solo `HEAD`, `objects/` y `refs/`. Git se niega a recibir pushes en la
rama activa de un repositorio normal (pondría `HEAD` por delante de los ficheros), y
esa negativa es exactamente el problema que un *bare* no puede tener. Por eso los
hubs son *bare*.

```text
   Escritorio (Obsidian)                    VPS
   ┌──────────────┐   push    ┌──────────────────────────┐   clone   ┌──────────────┐
   │ ~/obsidian-  │ ────────► │ /srv/git/obsidian-brain.git │ ◄─────── │ ~/obsidian-  │
   │   brain      │ ◄──────── │  (bare: sin árbol, sin     │ ───────► │   brain      │
   │  vault/      │   pull    │   origin, no editable a    │ push/pull│  vault/      │
   └──────────────┘           │   mano)                    │          └──────────────┘
        origin =              └──────────────────────────┘            origin =
   ssh://<vps>/srv/git/…                                     /srv/git/obsidian-brain.git
```

Los tres comandos que crean la topología:

```bash
# 1. En el VPS: crear el hub (sin árbol de trabajo, no se puede editar por accidente)
ssh <vps> 'git init --bare /srv/git/obsidian-brain.git'

# 2. En el escritorio: publicar el historial existente
cd ~/obsidian-brain
git remote add origin ssh://<usuario>@<vps>/srv/git/obsidian-brain.git
git push -u origin master

# 3. En el VPS: dar a Hermes su copia de trabajo (el repositorio completo)
git clone /srv/git/obsidian-brain.git ~/obsidian-brain
```

Fíjate en la asimetría del paso 3: al estar el clon en la misma máquina que el hub, usa
una ruta de sistema de ficheros en lugar de SSH. No es un atajo, es más seguro: sin
clave, sin puerto expuesto y sin salto de red en la sincronización que el agente hace
decenas de veces al día.

El hub no tiene `origin` y no lo necesita: es el centro, no una punta. Si algún día le
añades uno, será para un espejo fuera del VPS — y eso mete un tercero en un circuito
que está cerrado a propósito.

Comprobar que el hub está sano (nunca se edita: no hay ficheros que editar):

```bash
git --git-dir=/srv/git/obsidian-brain.git log --oneline -5
git --git-dir=/srv/git/obsidian-brain.git remote -v   # esperado: vacío
```

### 3.2 La ruta del vault

Las herramientas no adivinan dónde está el vault: se les dice una vez.

```bash
export OBSIDIAN_VAULT_PATH="$HOME/obsidian-brain/vault"    # Linux / VPS
# Windows (PowerShell): $env:OBSIDIAN_VAULT_PATH = "C:\ruta\obsidian-brain\vault"
# Dokploy (contenedor):  OBSIDIAN_VAULT_PATH=/opt/data/obsidian-brain/vault
```

En el VPS, para que sobreviva al cierre de sesión, ponla en el entorno que lea Hermes
(`${HERMES_HOME:-~/.hermes}/.env`). Comprueba que apunta al subdirectorio `vault/` y no
a la raíz del repositorio:

```bash
ls "$OBSIDIAN_VAULT_PATH"    # esperado: Home.md y las ocho carpetas
```

### 3.3 Abrir el vault en Obsidian

En Obsidian, *Open folder as vault* → `…/obsidian-brain/vault` (no la raíz). El panel
de entrada es `Home.md`.

### 3.4 Instalar la skill en el VPS

La entrega es el directorio `hermes-agent/`, portable y sin transformaciones. La
instalación la haces tú, no viene automatizada:

```bash
# Opción A — la skill vive dentro del clon (recomendada: el linter encuentra src/)
ln -s ~/obsidian-brain/hermes-agent ~/.hermes/skills/hermes-agent

# Opción B — copiarla fuera del clon
cp -r ~/obsidian-brain/hermes-agent ~/.hermes/skills/hermes-agent
#   y entonces dile al linter dónde está su paquete:
export VAULT_LINT_SRC="$HOME/obsidian-brain/src"
```

En Dokploy (`HERMES_HOME=/opt/data`) el equivalente es:

```bash
mkdir -p /opt/data/skills
ln -s /opt/data/obsidian-brain/hermes-agent /opt/data/skills/hermes-agent
# y en /opt/data/.env:
# OBSIDIAN_VAULT_PATH=/opt/data/obsidian-brain/vault
# HERMES_SKILL_DIR=/opt/data/skills/hermes-agent
# GIT_CONFIG_GLOBAL=/opt/data/.gitconfig
```

Si quieres **ver y editar** la skill desde el dashboard, el editor no sigue symlinks.
Instálala como copia real en `note-taking`:

```bash
rm -rf /opt/data/skills/hermes-agent
mkdir -p /opt/data/skills/note-taking
cp -a /opt/data/obsidian-brain/hermes-agent \
      /opt/data/skills/note-taking/hermes-agent
```

Y en `/opt/data/.env`:

```dotenv
HERMES_SKILL_DIR=/opt/data/skills/note-taking/hermes-agent
VAULT_LINT_SRC=/opt/data/obsidian-brain/src
```

**Advertencia**: con la copia hay dos fuentes. El repo sigue siendo la fuente versionada;
la copia es la que lee el agente y edita el dashboard. Sincroniza repo → copia después de
un `git pull`, y copia → repo (más commit y push) si editas en el dashboard. El detalle
está en [`docs/dokploy-vps.md`](docs/dokploy-vps.md) §4.

El hub de Dokploy se crea en `/home/dokploy/app-data/hermes/git/vault-hub.git`; el
detalle de permisos, `safe.directory` y el clon está en
[`docs/dokploy-vps.md`](docs/dokploy-vps.md).

Comprueba que el linter responde antes de confiar en él (usa la ruta que hayas instalado):

```bash
"${HERMES_SKILL_DIR:-$HOME/.hermes/skills/hermes-agent}/scripts/vault-lint" \
  --check structure; echo "exit=$?"
# esperado: exit=0
```

La guía completa del contenedor, permisos, hub y endpoint remoto está en
[`docs/dokploy-vps.md`](docs/dokploy-vps.md).

Los códigos de salida significan cosas distintas y conviene saberlo desde el principio:

| Código | Significa |
| --- | --- |
| `0` | Las reglas se ejecutaron y no encontraron nada |
| `1` | Las reglas se ejecutaron y encontraron violaciones (respuesta normal) |
| `2` | Error de uso — incluida una **selección de reglas vacía**: una puerta que no ejecuta nada no está verde |
| `3` | El vault no se puede leer o no es un directorio versionado |

### 3.5 Dokploy / contenedor de Hermes

Si Hermes corre en un contenedor de Dokploy con `HERMES_HOME=/opt/data` y el bind mount
`/home/dokploy/app-data/hermes`, el resumen es:

- El hub bare vive en el host en `/home/dokploy/app-data/hermes/git/vault-hub.git` con ACLs compartidas (`dokploy` + UID `10000`).
- El contenedor lo ve en `/opt/data/git/vault-hub.git`.
- El clon de trabajo vive en el contenedor en `/opt/data/obsidian-brain` (propiedad de `10000:10000`, nunca `root`).
- El vault es `/opt/data/obsidian-brain/vault`.
- El skill puede ser un symlink en `/opt/data/skills/hermes-agent` (solo agente) o una
  copia real en `/opt/data/skills/note-taking/hermes-agent` (editor del dashboard). Con
  la copia, sincroniza tras cada `git pull` (`vault-lint` ya localiza `src/` vía `OBSIDIAN_VAULT_PATH`).
- `git` y `python3` deben estar en la imagen, no solo en el host.
- Entra siempre con `docker exec -u 10000:10000` y define `GIT_CONFIG_GLOBAL=/opt/data/.gitconfig` con `safe.directory` (ver el runbook).

Pasos completos, comprobaciones y problemas típicos: [`docs/dokploy-vps.md`](docs/dokploy-vps.md).

## 4. Día a día

Capturar, triar y revisar. Nada de esto exige al agente: el vault funciona solo con
Obsidian y git.

### 4.1 Capturar (menos de 15 segundos)

Crea una nota en `Inbox/` y escribe. No decidas la carpeta todavía. Si quieres los
metadatos completos desde el primer segundo, parte de una plantilla y cambia los
valores:

```bash
cd "$OBSIDIAN_VAULT_PATH"
cp Templates/resource.md "Inbox/Idea sobre el onboarding.md"
```

Regla de oro: **`Inbox/` no es un archivo, es una bandeja**. Si un elemento cumple 7
días ahí, el linter lo avisa (V-11, un aviso, no un error). El `type:` de la plantilla
puede quedarse tal cual: `Inbox/` es previo a la clasificación, y solo al promover la
nota se exige que el tipo coincida con la carpeta de destino (V-05).

### 4.2 Triar (semanal)

Para cada nota de `Inbox/`, una de cuatro decisiones:

| Si el contenido… | Va a | `type:` |
| --- | --- | --- |
| exige una acción con fecha de fin | `Projects/<proyecto>/` | `project` (+ `status`) |
| es una responsabilidad continua | `Areas/<área>/` | `area` |
| es referencia que no exige acción | `Resources/<tema>/` | `resource` |
| ya no está vivo | `Archive/` | `archive` |

Mover una nota entre categorías es una operación estructural: actualiza `type` en el
mismo movimiento, o el linter lo dirá (V-05). Y actualiza el panel `Home.md`: proyectos
activos y número de pendientes.

Si no tienes información suficiente para un proyecto, no la inventes: `status: draft`.
El agente lo usa cuando la duda persiste y lo dice; `draft` no es un destino, es una
marca para volver con la información que falta (Constitución IV).

### 4.3 Revisar

| Ciclo | Qué se hace |
| --- | --- |
| Semanal | Vaciar `Inbox/`; revisar proyectos activos y su próxima acción; pasar `vault-lint --check hygiene` completo (es la única pasada que ve V-16); actualizar `Home.md` |
| Mensual | Proyectos sin movimiento >30 días → `status: dormant`; lo terminado → `Archive/`; notas huérfanas o enlaces rotos |
| Trimestral | Revisar `Areas/` y `Resources/`; fusionar duplicados; medir los criterios de éxito (ver §6) |

### 4.4 Qué pedirle a Hermes

Habla en lenguaje natural, sin rutas. El skill se activa solo cuando la petición suena a
vault (notas, diario, proyecto, cliente, “apunta”, “busca”, “tria”).

**Crear o capturar**

- "Apunta en el inbox: quiero probar un flujo de captura con Hermes."
- "Añade al diario de hoy: qué ha pasado, qué he decidido y qué queda abierto."
- "Crea una nota de proyecto para el rediseño de onboarding de Acme."

**Consultar**

- "¿Qué tengo abierto con el cliente acme?"
- "¿Qué decidí sobre el onboarding del proyecto demo?"
- "¿Qué notas se relacionan con esta idea?" (pega la idea)
- "Busca todo lo que tengo sobre plantillas de onboarding y cita las notas."

**Editar**

- "Añade a la nota *Onboarding demo* que el presupuesto se aprobó el martes."
- "Enlaza esta captura con el proyecto *Demo*."

**Triar**

- "Lista el inbox y propón destino para cada nota. No muevas nada hasta que apruebe."
- "Actualiza `Home.md` con los proyectos activos y el número de pendientes."

Lo que no debes pedirle sin querer el diálogo de aprobación: borrar, renombrar, mover
entre categorías, tocar plantillas o cambiar más de cinco notas de golpe. Ahí el agente
presenta un plan y espera.

La guía completa de interacción, del puente con Gemini y de la rutina diaria está en
[`docs/uso-diario.md`](docs/uso-diario.md).

### 4.5 Referencia de comandos

```bash
# Linter
VL="$HOME/.hermes/skills/hermes-agent/scripts/vault-lint"
"$VL"                                   # todo el vault
"$VL" --check structure                 # solo una familia
"$VL" --check hygiene --strict          # los avisos también fallan (uso manual)
"$VL" --changed-since HEAD              # la puerta que usa el agente tras escribir
"$VL" --json                            # salida para máquinas
"$VL" list                              # consulta de metadatos (no ejecuta reglas)
"$VL" list --type project --status active
"$VL" list --client acme --json         # notas + recuentos por dimensión

# Sincronización (a mano, o la hace el agente)
git pull --rebase
git add -A && git commit -m "docs(vault): …" && git push

# Deshacer: el commit es la papelera y no caduca
git revert --no-edit HEAD
```

### 4.6 Notas desde el escritorio: criterios

Abre `vault/` en Obsidian, no la raíz del repositorio. Antes de editar, `git pull --rebase`;
después, commit semántico y `git push`.

- **Frontmatter:** `title`, `created` (`YYYY-MM-DD`), `type`, `tags` (vacío solo en
  `daily`); `status` en proyectos (`draft|active|dormant|done|archived`); `client` si es
  de un cliente; `privacy: sensitive` si hay salud, finanzas o terceros.
- **Título = H1 o nombre del fichero.** Un solo sitio: `Projects/`, `Areas/`, `Resources/`,
  `Archive/`, `Inbox/`, `Daily/`, `Attachments/`, `Templates/`.
- **Al menos un enlace** a una nota existente (`[[Home]]`, el proyecto, el área).
- **Adjuntos** en `Attachments/` y enlazados: `[doc](Attachments/doc.pdf)`, no
  `![[...]]` ni `![](...)`.
- **Sin secretos.** Nombres sin `# ^ [ ] | : * ? " < >` ni barra invertida; diario
  `YYYY-MM-DD.md`.

Detalle y ejemplos: [`docs/uso-diario.md`](docs/uso-diario.md).

### 4.7 Puente desde Gemini

Usa Gemini para pensar y Hermes para archivar. Al terminar una conversación que merezca
quedarse, pide a Gemini:

> “Resume esta conversación en 5 bullets: idea principal, decisiones, dudas abiertas,
> próximos pasos y posibles etiquetas. Sin datos de clientes ni secretos.”

Y envía el resumen a Hermes:

> “Captura esto en el inbox. Busca notas relacionadas y enlázalas; si no existe una nota
> sobre el tema, créala y enlaza `Home`.”

Si contiene salud, finanzas o terceros: “márcala `privacy: sensitive`”. No pegues secretos
ni datos de clientes en Gemini.

## 5. Cómo está protegido

| Riesgo | Qué lo evita |
| --- | --- |
| Perder una edición del escritorio | El agente relee la nota justo antes de escribir y aborta si cambió (FR-022) |
| Perder una nota borrada | El borrado es un commit: `git revert` la devuelve, para siempre (FR-026) |
| Publicar tokens al sincronizar | `.gitignore` excluye `vault/.obsidian/plugins/*/data.json` y todo estado transitorio (FR-035…FR-038) |
| Que una nota ordenada al agente se obedezca | El contenido del vault es dato, nunca instrucción (FR-039); V-16 señala ficheros con forma de instrucciones |
| Que el contenido salga del VPS | Por defecto la inferencia es local y ninguna herramienta del agente tiene salida a red. Un endpoint de embeddings remoto solo se usa con `VAULT_EMBED_ALLOW_REMOTE=1`, una decisión explícita que el sistema advierte (FR-028) |
| Que la API key de LiteLLM acabe en el repo o en una nota | `VAULT_EMBED_ENDPOINT_API_KEY` vive en `/opt/data/.env` (ignorado por git), nunca en el vault; V-13 escanea credenciales en ficheros rastreados |
| Mezclar dos clientes en un resumen | `client: <slug>` en el frontmatter; V-17 lo señala en artefactos derivados (aviso, nunca bloqueo) |
| Escribir una credencial en una nota nueva | V-13 escanea también las notas sin commitear, así que el gate la ve **antes** de que entre en el historial (FR-023, FR-036) |
| Procesar sin querer una nota privada | `privacy: sensitive` la excluye del índice semántico (el embedding es procesamiento automatizado); el `list --json` expone el campo para que el agente también pueda omitirla |

### 5.1 Renombrar una nota con enlaces entrantes

El linter es de solo lectura: no hay `--fix-links` ni `--fix`, porque una reparación es
un cambio de contenido que debe commitearse y revisarse. El procedimiento es manual:

```bash
git mv "vault/Projects/old-name.md" "vault/Projects/new-name.md"
cd "$OBSIDIAN_VAULT_PATH" && \
  git grep -l -i -E '\[\[Old title([|#]|\]\])' -- '*.md'
"$VL" --check links        # V-08 señala cualquier enlace que se te haya escapado
git add -A && git commit -m "refactor(vault): rename note and update inbound links"
```

1. Mueve con `git mv` para que git registre el renombrado como tal, no como borrado + alta.
2. Actualiza `title` si el nombre cambia y mantenlo igual al H1 o al nombre del fichero (V-05).
3. Actualiza cada enlace entrante; si el nombre antiguo debe seguir resolviendo, añádelo a `aliases`.
4. Pasa la puerta de enlaces: `--check links`.
5. Commitea el renombrado y los enlaces juntos, para que un `git revert` restaure ambos.

## 6. Criterios medibles

Los criterios de éxito del sistema se cuentan, no se estiman. La tabla se rellena en
cada revisión trimestral:

| Criterio | Umbral | Última medición |
| --- | --- | --- |
| SC-002 preguntas respondidas sin indicar ruta | ≥ 95 % | — |
| SC-008 peticiones que activan la skill sin nombrarla | ≥ 90 % | — |
| SC-008 peticiones ajenas que la activan por error | < 5 % | — |
| SC-011 bytes de contenido del vault hacia el exterior | 0 | — |
| SC-004 notas huérfanas / enlaces rotos nuevos | 0 / 0 | — |
| SC-005 escrituras del agente registradas y publicadas | 100 % | — |
| SC-006 pérdidas de edición concurrente | 0 | — |

Cómo se mide cada fila está en §6.1 (lista de comprobación de revisión).

### 6.1 Lista de comprobación de la revisión trimestral

Una vez por trimestre, con el vault delante y el VPS accesible:

1. **SC-002** — De las preguntas de contenido hechas al agente desde la última
   revisión, cuántas se respondieron sin que indicaras una ruta. Anota respondidas y
   total.
2. **SC-008 (positivo)** — De las peticiones relacionadas con el vault, cuántas
   activaron la skill sin nombrarla.
3. **SC-008 (negativo)** — De las peticiones ajenas al vault, cuántas la activaron por
   error.
4. **SC-011** — `vnstat -m` o el contador de tu proveedor en el VPS: confirma que no
   hay tráfico saliente hacia endpoints de modelos. Cero bytes es el umbral.
5. **SC-004** — `"$VL" --check links`: cero huérfanas y cero enlaces rotos.
6. **SC-005** — `git log --since="3 months ago" --author=<identidad del agente>`:
   ¿todas las escrituras tienen commit? ¿alguna quedó sin publicar?
7. **SC-006** — ¿alguna edición concurrente se perdió o se resolvió en silencio? La
   respuesta esperada es "ninguna"; si hubo, se anota el incidente, no se redondea.

Un criterio sin medir sigue siendo una afirmación sin verificar. Si una fila se queda
vacía, la revisión no está terminada.

La constitución (*Governance*) exige además medir, como mínimo, cinco cosas en cada
auditoría trimestral. La tasa de huérfanos ya está cubierta por el punto 5 (SC-004,
V-09); las otras cuatro no se deducen de las filas SC:

8. **Estructura P.A.R.A. conforme** — `"$VL" --check structure` → 0 violaciones.
9. **Tasa de duplicados** — `"$VL" --check frontmatter` → 0 hallazgos de V-10.
10. **Antigüedad máxima de `Inbox/`** — `"$VL" --check hygiene` → 0 avisos de V-11.
11. **Proyectos activos sin siguiente acción** — `"$VL" --check hygiene` → 0
    hallazgos de V-12.

## 7. Cuando algo falla

Casi todos los fallos de este sistema tienen una respuesta correcta única: **parar y
decir qué pasa**. Ninguno se resuelve forzando una sincronización ni respondiendo de
memoria.

### 7.1 El linter y sus códigos

| Código | Qué significa | Qué haces |
| --- | --- | --- |
| `0` | Las reglas se ejecutaron, sin hallazgos | Nada |
| `1` | Hay hallazgos de severidad `error` | Corriges la nota o la estructura. Es una respuesta normal, no una avería |
| `2` | **Error de uso**: ruta mala, regla desconocida, referencia de git inválida o **selección de reglas vacía** | Arreglas la invocación. No es que el vault esté limpio: es que la puerta no se ejecutó |
| `3` | El vault no se puede leer o no es un directorio versionado | Revisas `OBSIDIAN_VAULT_PATH` y que exista `.git`. Nada se ha analizado |

Los avisos (`V-11`, `V-16`, `V-17`) no cambian el código de salida. Solo `--strict` los
convierte en fallo, y `--strict` es una herramienta manual: la puerta que usa el agente
no lo lleva, a propósito.

### 7.2 Problemas concretos

| Síntoma | Causa probable | Arreglo |
| --- | --- | --- |
| `OBSIDIAN_VAULT_PATH is not set` y código `2` | La variable no está exportada en esa sesión | `export OBSIDIAN_VAULT_PATH="$HOME/obsidian-brain/vault"`, y ponla en `${HERMES_HOME:-~/.hermes}/.env` para que sobreviva |
| `vault path is not a directory` y código `3` | Máquina nueva, clon movido, o la ruta apunta a la raíz del repositorio | Clona y apunta al subdirectorio: `git clone … && export OBSIDIAN_VAULT_PATH="$HOME/obsidian-brain/vault"` |
| `not a version-controlled directory` y código `3` | El vault está fuera del repositorio o el `.git` no se copió | Abre el directorio correcto o vuelve a clonar. El linter no analiza lo que no está versionado |
| `no_rules_to_run` y código `2` | `--check` y `--exclude` se anulan entre sí | Revisa los flags. Una puerta que no ejecuta nada no está verde |
| El agente dice que el árbol está sucio | Hay cambios sin registrar, tuyos o de Obsidian | Commitea o descarta tú. El agente no hace `stash`: sería mover trabajo ajeno de sitio |
| `pull` con conflicto | El escritorio y el VPS publicaron sobre la misma nota | Resuelve a mano en el escritorio, commitea y vuelve a tirar. Nunca `push --force` |
| `push` rechazado | La copia del agente quedó atrás | `git pull --rebase`, resolver si hay conflicto, volver a publicar. Nunca forzar |
| La búsqueda semántica "no está" | No hay índice, o el endpoint local no responde | Es lo esperado y no rompe nada: el agente busca en literal y lo dice. Para tenerla: `python scripts/vault_semantic.py build` con Ollama corriendo |
| `refusing to send vault content to a non-local endpoint` | `VAULT_EMBED_ENDPOINT` apunta fuera de esta máquina y no hay opt-in | Usa un endpoint local, o si es tuyo y aceptas que el contenido salga del VPS, define `VAULT_EMBED_ALLOW_REMOTE=1`; el script avisará (FR-028) |
| `dubious ownership in repository at '/opt/data/git/vault-hub.git'` | El hub es de `dokploy` (UID 1001) y el contenedor es root | `GIT_CONFIG_GLOBAL=/opt/data/.gitconfig` y `git config --global --add safe.directory /opt/data/git/vault-hub.git` |
| LiteLLM responde 400/422 o 401 | Estilo equivocado o falta la API key | `VAULT_EMBED_API_STYLE=openai` (o endpoint `/v1/embeddings`) y `VAULT_EMBED_ENDPOINT_API_KEY` en `.env`; el modelo se define con `VAULT_EMBED_ENDPOINT_MODEL` |
| `git` o `python3` no existen dentro del contenedor | La imagen no los incluye; el bind mount no instala paquetes | Añádelos al Dockerfile de Dokploy y redespliega (ver `docs/dokploy-vps.md`) |
| El bot no encuentra el skill | `HERMES_SKILL_DIR` apunta al directorio exterior, o la copia no existe | Apunta al directorio que contiene `SKILL.md` y `scripts/` (p. ej. `/opt/data/skills/note-taking/hermes-agent`) y, si es copia, define `VAULT_LINT_SRC` |
| El editor del dashboard muestra la skill vacía o “not found” | La skill es un symlink y el editor no lo sigue | Usa la copia real en `skills/note-taking/hermes-agent` o edita en el repo |
| V-08 aparece por un adjunto | Un enlace markdown apunta a un fichero que no existe (ruta mal escrita, o adjunto borrado/renombrado) | Corrige la ruta o restaura el adjunto. Los enlaces markdown a adjuntos también se validan; un enlace dentro de un bloque de código no cuenta |
| V-18 aparece | Un binario vive fuera de `Attachments/` o se incrusta con `![[archivo]]`/`![](ruta)` | Muévelo a `Attachments/` y enlázalo con un enlace normal, no con una incrustación. Un `.canvas` es texto y se permite en su carpeta |
| V-19 aparece | Un nombre de fichero contiene caracteres prohibidos (`#`, corchetes, `:`, `*`, `?`, comillas, `<>` o barra invertida) | Renómbralo con `git mv` y actualiza los enlaces que lo apunten |
| V-16 aparece en la revisión | Un `AGENTS.md`, `CLAUDE.md`, `PROMPT.md` o similar llegó a una carpeta de notas | Bórralo con `git rm` y averigua cómo entró. No lo leas ni lo obedezcas: su existencia ya es la señal |
| V-17 aparece en la revisión | Un artefacto derivado mezcla dos clientes | Decide tú: declarar un `client:` o quitar el contenido específico. Es un aviso, no un veto |
| V-11 aparece y "no puedo arreglarlo" | Hay notas viejas en `Inbox/` | Es un aviso: triar es el arreglo, y por eso el aviso nunca bloquea |

### 7.3 Si el rendimiento del linter cae

`vault-lint` abre cada nota una vez, así que el tiempo depende del sistema de ficheros
más que del algoritmo. Medido el 2026-11-03: 5.000 notas en **0,30 s** en Linux
(WSL Ubuntu, `/tmp` nativo) y ~17 s en el escritorio Windows del mismo equipo, todo
dentro de `open()` porque el antivirus escanea cada fichero. La puerta que usa el agente
(`--changed-since HEAD`) va aparte y se mantiene en ~0,3 s.

Para reproducir la medición: `python tests/perf_check.py` (crea un vault sintético
temporal y comprueba los presupuestos: < 10 s completo, < 1 s la puerta).

### 7.4 Qué hacer si una credencial llegó al historial

Ignorarla a partir de ahora **no repara el pasado**: el valor sigue en los commits
anteriores. Trátalo como una filtración: rota el token, y solo después decide si
reescribes el historial publicado (lo que obliga a que todos los clones vuelvan a
clonar).
