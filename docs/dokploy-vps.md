# Despliegue en Dokploy / VPS

Guía para la arquitectura real: Hermes en un contenedor de Dokploy con
`HERMES_HOME=/opt/data` y un bind mount del host.

```text
host:      /home/dokploy/app-data/hermes          ──bind──►  contenedor: /opt/data
host:      shared_media (volumen)                            contenedor: /opt/data/tmp/shared_media

host:      /home/dokploy/app-data/hermes/git/vault-hub.git   ← hub bare (ACL dokploy + 10000)
contenedor: /opt/data/git/vault-hub.git                      ← el mismo hub
contenedor: /opt/data/obsidian-brain                         ← clon de trabajo (10000:10000)
contenedor: /opt/data/obsidian-brain/vault                   ← OBSIDIAN_VAULT_PATH
contenedor: /opt/data/skills/hermes-agent                    ← symlink al skill (o copia en note-taking/)
```

El bind mount conserva los datos; **no** conserva los paquetes instalados a mano en el
contenedor. Si faltan `git` o `python3`, añádelos a la imagen de Dokploy y redespliega.

---

## 0. Comprobaciones de UID y paquetes

> **Regla crítica de permisos**: Aunque `docker exec` sin `-u` entra como `root` (`0`), el
> proceso del Gateway de Hermes hace *privilege drop* y corre como usuario sin privilegios
> (**`10000:10000`** por defecto, dueño de `/home/dokploy/app-data/hermes`). **Nunca**
> clones ni ejecutes `git` en `/opt/data/obsidian-brain` como `root`, o dejarás objetos en
> `.git/objects` propiedad de `root:root` y Hermes fallará al hacer `git commit` con
> `insufficient permission for adding an object to repository database .git/objects`.

En el host, comprueba el UID:GID real de Hermes:

```bash
stat -c '%u:%g' /home/dokploy/app-data/hermes
# esperado habitual: 10000:10000
```

Y entra siempre al contenedor pasando `-u 10000:10000`:

```bash
docker exec -it -u 10000:10000 <contenedor-hermes> sh
id
git --version
python3 --version
ls -ld /opt/data /opt/data/skills
```

Requisitos:

- `git` ≥ 2.30 y `python3` ≥ 3.11 **dentro de la imagen**.
- El proceso del agente corre como `10000:10000`; entra siempre con `-u 10000:10000`.
- El agente debe poder ejecutar comandos (herramienta `terminal`). Si es solo chat, el
  skill no puede escribir: pídele “ejecuta `pwd`”.

Si falta algo, añádelo al Dockerfile de la app en Dokploy:

```dockerfile
# Debian/Ubuntu
RUN apt-get update && apt-get install -y --no-install-recommends git python3
# Alpine
# RUN apk add --no-cache git python3
```

---

## 1. Host: crear el hub bare fuera de `hermes/` con grupo compartido `10000`

> **Por qué fuera de `hermes/` y con grupo `10000`**: Al reiniciar el contenedor, el
> *entrypoint* de Hermes ejecuta `chmod 700 /opt/data` (`/home/dokploy/app-data/hermes`),
> lo que anula cualquier máscara ACL de paso para `dokploy`. Además, Git ejecuta `chmod` al
> escribir objetos con `core.sharedRepository=group`. Ubicando el hub en
> `/home/dokploy/app-data/vault-hub.git` (montado en Dokploy hacia `/opt/data/git/vault-hub.git`)
> y metiendo a `dokploy` en el GID `10000` de Hermes, ambos usuarios comparten grupo Unix
> nativo sin fragilidad de ACLs.

```bash
HUB=/home/dokploy/app-data/vault-hub.git

# 1. Crear el grupo GID 10000 en el host (si no existe) y añadir a dokploy
sudo groupadd -g 10000 hermesdata 2>/dev/null || true
HERMES_GRP=$(getent group 10000 | cut -d: -f1)
sudo usermod -aG "$HERMES_GRP" dokploy

# 2. Crear o ajustar permisos del repositorio bare y del punto de montaje
sudo mkdir -p "$HUB" /home/dokploy/app-data/hermes/git
sudo git init --bare "$HUB"
sudo git --git-dir="$HUB" symbolic-ref HEAD refs/heads/master
sudo git --git-dir="$HUB" config core.sharedRepository group
sudo chown -R 10000:10000 "$HUB" /home/dokploy/app-data/hermes/git
sudo chmod -R g+rwX "$HUB"
sudo find "$HUB" -type d -exec chmod 2770 {} +

# 3. Como usuario dokploy (sin sudo), autorizar el directorio compartido para SSH
git config --global --add safe.directory "$HUB"
```

Y en **Dokploy** (*Volumes / Mounts*), añade el Bind Mount:
- **Host Path**: `/home/dokploy/app-data/vault-hub.git`
- **Mount Path**: `/opt/data/git/vault-hub.git`

Comprobaciones:

```bash
ls -ld /home/dokploy/app-data/hermes/git /home/dokploy/app-data/hermes/git/vault-hub.git
git --git-dir=/home/dokploy/app-data/hermes/git/vault-hub.git symbolic-ref HEAD
# refs/heads/master
git --git-dir=/home/dokploy/app-data/hermes/git/vault-hub.git config core.sharedRepository
# group
git --git-dir=/home/dokploy/app-data/hermes/git/vault-hub.git log --oneline -1
# fatal: ... no commits yet  ← normal en un bare recién creado
```

`core.sharedRepository=group` + setgid es importante: el contenedor corre como `root` y
creará objetos; deben quedar en el grupo de `dokploy` y con escritura de grupo para que el
escritorio pueda seguir publicando.

---

## 2. Escritorio: primer push

```powershell
cd C:\ruta\obsidian-brain
git remote add origin ssh://dokploy@<tu-vps>/home/dokploy/app-data/vault-hub.git
git push -u origin master
```

Si `origin` ya existe:

```powershell
git remote set-url origin ssh://dokploy@<tu-vps>/home/dokploy/app-data/vault-hub.git
git push -u origin master
```

En el host, el hub ya debe tener commits:

```bash
git --git-dir=/home/dokploy/app-data/vault-hub.git log --oneline -3
```

---

## 3. Contenedor: clonar y configurar git como usuario `10000:10000`

El hub pertenece a `dokploy` en el host y dentro del contenedor eres `10000:10000`. Git lo
considera *“dubious ownership”* si no registras `safe.directory` en `/opt/data/.gitconfig`.
Entra **siempre con `-u 10000:10000`**:

```bash
docker exec -it -u 10000:10000 <contenedor-hermes> sh

export GIT_CONFIG_GLOBAL=/opt/data/.gitconfig
git config --global --add safe.directory /opt/data/git/vault-hub.git
git config --global --add safe.directory /opt/data/obsidian-brain
git config --global --add safe.directory '*'
# Hermes en contenedor fija HOME=/opt/data/home en su herramienta terminal (home_mode=auto):
mkdir -p /opt/data/home
ln -sf /opt/data/.gitconfig /opt/data/home/.gitconfig
git config --global --get-all safe.directory

# si un intento anterior dejó el directorio a medias:
rm -rf /opt/data/obsidian-brain

git clone /opt/data/git/vault-hub.git /opt/data/obsidian-brain
cd /opt/data/obsidian-brain
git config user.name "Hermes"
git config user.email "hermes@vps.local"
git status
ls vault
```

Si alguna vez entraste como `root` por accidente y Hermes falla con `insufficient permission
for adding an object to repository database .git/objects`, repáralo desde el host:

```bash
BASE=/home/dokploy/app-data/hermes
sudo chown -R 10000:10000 "$BASE/obsidian-brain" "$BASE/skills"
sudo chown 10000:10000 "$BASE/.gitconfig" 2>/dev/null || true
```

### Persistir la configuración

En `/opt/data/.env` (host: `/home/dokploy/app-data/hermes/.env`):

```dotenv
GIT_CONFIG_GLOBAL=/opt/data/.gitconfig
```

Así el `terminal` del agente hereda la misma configuración y `git pull`/`git push` contra
el hub no vuelven a fallar por *dubious ownership*.

---

## 4. Instalar el skill y las variables

`HERMES_HOME=/opt/data`. Hay dos formas; elige una.

### Opción A — symlink (solo agente, sin copia)

La más simple si no necesitas el editor del dashboard:

```bash
rm -rf /opt/data/skills/hermes-agent
ln -s /opt/data/obsidian-brain/hermes-agent /opt/data/skills/hermes-agent
```

El agente sigue el symlink y el wrapper `vault-lint` usa `realpath` para encontrar
`/opt/data/obsidian-brain/src`; no hace falta `VAULT_LINT_SRC`.

**Limitación**: el editor del dashboard puede mostrar la skill vacía o decir
“Skill … not found” porque no sigue symlinks. El agente sí la lee.

### Opción B — copia real en `note-taking` (editor del dashboard, opcional)

Si quieres **ver y editar** la skill desde el dashboard, el directorio tiene que ser real:

```bash
rm -rf /opt/data/skills/hermes-agent
mkdir -p /opt/data/skills/note-taking
cp -a /opt/data/obsidian-brain/hermes-agent \
      /opt/data/skills/note-taking/hermes-agent
```

El dashboard muestra `note-taking/hermes-agent` y el editor abre
`skills/note-taking/hermes-agent/SKILL.md`.

> **Advertencia: esto mantiene una copia.** El repo
> `/opt/data/obsidian-brain/hermes-agent` sigue siendo la fuente versionada; la copia es
> la que lee el agente y la que edita el dashboard. Hay que sincronizarlas a mano.

**Repo → copia** (después de un `git pull` o de editar en el repo):

```bash
rm -rf /opt/data/skills/note-taking/hermes-agent
cp -a /opt/data/obsidian-brain/hermes-agent \
      /opt/data/skills/note-taking/hermes-agent
```

**Copia → repo** (si editaste en el dashboard):

```bash
cp /opt/data/skills/note-taking/hermes-agent/SKILL.md \
   /opt/data/obsidian-brain/hermes-agent/SKILL.md
cd /opt/data/obsidian-brain
git add hermes-agent/SKILL.md
git commit -m "docs(skill): update SKILL.md"
git push
```

No ejecutes el repo → copia después de editar en el dashboard sin haber copiado antes de
vuelta: sobrescribirías el cambio del dashboard.

En `/opt/data/.env` (opción B):

```dotenv
OBSIDIAN_VAULT_PATH=/opt/data/obsidian-brain/vault
HERMES_SKILL_DIR=/opt/data/skills/note-taking/hermes-agent
VAULT_LINT_SRC=/opt/data/obsidian-brain/src
GIT_CONFIG_GLOBAL=/opt/data/.gitconfig
```

`VAULT_LINT_SRC` es obligatorio con la copia: al no ser un symlink, el wrapper ya no
resuelve `../../src` hasta el repo.

Si el dashboard sigue sin mostrar el contenido con una copia real, entonces usa su propio
registro: prueba “Learn a skill” para importarla o edita en el repo.

Si Dokploy define variables de entorno para la app, ponlas también allí. El `.env` es el
que sobrevive al contenedor.

### Prueba de humo (con la ruta que hayas elegido)

```bash
export HERMES_SKILL_DIR=/opt/data/skills/note-taking/hermes-agent
export VAULT_LINT_SRC=/opt/data/obsidian-brain/src

cd /opt/data/obsidian-brain
OBSIDIAN_VAULT_PATH=/opt/data/obsidian-brain/vault \
  "$HERMES_SKILL_DIR/scripts/vault-lint" --check structure
echo $?   # 0

OBSIDIAN_VAULT_PATH=/opt/data/obsidian-brain/vault \
  python3 hermes-agent/scripts/vault_semantic.py status
```

---

## 5. Embeddings: Ollama o LiteLLM

El script soporta dos formatos:

- **Ollama nativo** (`/api/embeddings`): cuerpo `{model, prompt}` y respuesta `{embedding}`.
- **OpenAI / LiteLLM** (`/v1/embeddings`): cuerpo `{model, input}`, respuesta
  `{data:[{embedding}]}` y `Authorization: Bearer <key>`.

El estilo se detecta por la URL (`/api/embeddings` → Ollama; `/v1/embeddings` → OpenAI).
Puedes forzarlo con `VAULT_EMBED_API_STYLE=ollama|openai`.

### LiteLLM con API key y modelo

```dotenv
VAULT_EMBED_ENDPOINT=http://litellm:4000/v1/embeddings
VAULT_EMBED_ENDPOINT_MODEL=local-text-embedding
VAULT_EMBED_ENDPOINT_API_KEY=sk-...
VAULT_EMBED_API_STYLE=openai
# Si litellm corre como contenedor hermano en el MISMO VPS de Dokploy:
VAULT_EMBED_TRUSTED_HOSTS=litellm
# Solo si el endpoint sale físicamente fuera del VPS hacia un servicio externo:
# VAULT_EMBED_ALLOW_REMOTE=1
```

- `VAULT_EMBED_ENDPOINT_MODEL` tiene prioridad sobre el alias antiguo `VAULT_EMBED_MODEL`.
- `VAULT_EMBED_TRUSTED_HOSTS` (lista separada por comas, ej. `litellm`) declara
  contenedores hermanos dentro del mismo VPS de Dokploy: evita falsos avisos de fuga fuera
  del servidor y bloquea proxies HTTP intermedios (`FR-028`).
- `VAULT_EMBED_ENDPOINT_API_KEY` se envía solo como `Authorization: Bearer …` (y el script
  tiene respaldo directo a `${HERMES_HOME}/.env` si un subshell filtra `*_API_KEY`);
  **nunca** imprime la clave. `status` solo muestra `api_key_set: true/false`.
- **La clave es un secreto**: vive en `/opt/data/.env` (fuera del vault y fuera del
  repo), nunca en una nota ni en un fichero versionado. `.env` está ignorado por git.
- Un endpoint realmente externo (fuera de `VAULT_EMBED_TRUSTED_HOSTS`) exige
  `VAULT_EMBED_ALLOW_REMOTE=1`; sin él, sale con código `4` y degrada a búsqueda literal.
- Si LiteLLM corre en el **mismo contenedor**, `http://127.0.0.1:4000/v1/embeddings` es
  local y no hace falta el opt-in.

Comprueba:

```bash
OBSIDIAN_VAULT_PATH=/opt/data/obsidian-brain/vault \
  python3 hermes-agent/scripts/vault_semantic.py status
# api_style, model, api_key_set, remote_allowed, endpoint_is_local

OBSIDIAN_VAULT_PATH=/opt/data/obsidian-brain/vault \
  python3 hermes-agent/scripts/vault_semantic.py build
```

---

## 6. Permisos y `core.sharedRepository`

- El hub es `dokploy:dokploy` 2770; el `git/` padre también 2770 y setgid.
- El contenedor root puede escribir aunque el dueño sea 1001.
- `core.sharedRepository=group` hace que los objetos creados por root queden con escritura
  de grupo; los directorios setgid hacen que el grupo sea `dokploy`. Sin eso, el primer
  push del contenedor puede dejar ficheros `root:root` y el siguiente push de `dokploy`
  falla.
- El clon `/opt/data/obsidian-brain` es de root; `dokploy` no lo necesita.

---

## 7. Actualizar y hacer copia

- **Nueva versión del repo**: commit en el escritorio, `git push` al hub, y en el
  contenedor `cd /opt/data/obsidian-brain && git pull --rebase`.
- **Nueva imagen de Dokploy**: el bind mount conserva el clon, el hub, el `.env` y el
  `.gitconfig`; los paquetes instalados a mano no.
- **Copia**: el hub bare es la copia canónica. `git clone --mirror` a otro disco o a un
  remoto privado si quieres una copia externa. El vault contiene diario personal y
  material de clientes: cualquier remoto debe ser privado.

---

## 8. Problemas típicos

| Síntoma | Causa | Arreglo |
| --- | --- | --- |
| `insufficient permission for adding an object to repository database .git/objects` | Se ejecutó `git` como `root` (`docker exec` sin `-u 10000:10000`) o faltan ACLs en el hub | `sudo chown -R 10000:10000 /home/dokploy/app-data/hermes/obsidian-brain` y aplicar `setfacl -R -m/-d` en `git/` (§1, §3) |
| `dubious ownership in repository at '/opt/data/git/vault-hub.git'` | El hub es de `dokploy` y el proceso de Hermes es `10000` | `GIT_CONFIG_GLOBAL=/opt/data/.gitconfig` y `git config --global --add safe.directory /opt/data/git/vault-hub.git` (como `-u 10000:10000`) |
| `cannot mkdir` al crear el hub como `dokploy` | `/home/dokploy/app-data/hermes` es `hermes:hermes` 775 | Crea `git/` con `sudo`, `chown dokploy:dokploy` y `chmod 2770` |
| `git` o `python3` no existen en el contenedor | La imagen no los incluye | Añádelos al Dockerfile y redespliega |
| `vault-lint: the vault_lint package could not be located` | Skill copiado fuera del repo y sin `VAULT_LINT_SRC` | Enlaza el skill al repo o define `VAULT_LINT_SRC` |
| `vault-lint: not a version-controlled directory` | El clon no tiene `.git` o apunta a la raíz del repo | Apunta `OBSIDIAN_VAULT_PATH` a `<repo>/vault` |
| `push` rechazado desde el escritorio | El hub avanzó con commits del agente | `git pull --rebase`, resuelve, vuelve a publicar |
| El agente no puede commitear | Falta identidad git en el clon | `git config user.name/user.email` en `/opt/data/obsidian-brain` |
| `refusing to send vault content to a non-local endpoint` | Endpoint remoto sin opt-in | `VAULT_EMBED_ALLOW_REMOTE=1` explícito, o usa un endpoint local |
| LiteLLM responde 400/422 | Estilo equivocado | `VAULT_EMBED_API_STYLE=openai` (o endpoint `/v1/embeddings`) |
| LiteLLM responde 401 | Falta la API key | `VAULT_EMBED_ENDPOINT_API_KEY` en `/opt/data/.env` |
| El bot no encuentra el skill | `HERMES_SKILL_DIR` apunta al directorio exterior, o la copia no existe | Apunta al directorio que contiene `SKILL.md` y `scripts/` (p. ej. `/opt/data/skills/note-taking/hermes-agent`) y, si es copia, define `VAULT_LINT_SRC` |
| El editor del dashboard muestra la skill vacía o “not found” | La skill es un symlink y el editor no lo sigue | Usa la copia real en `skills/note-taking/hermes-agent` (opción B) o edita en el repo |
| `vault-lint` no encuentra el paquete con la copia | Falta `VAULT_LINT_SRC` | `VAULT_LINT_SRC=/opt/data/obsidian-brain/src` |
| Un cambio de `SKILL.md` hecho en el dashboard no está en git | La copia no se ha llevado al repo | Copia de vuelta a `/opt/data/obsidian-brain/hermes-agent/SKILL.md`, commit y push |

Para el detalle del uso diario y de las notas desde el escritorio, consulta
[`uso-diario.md`](./uso-diario.md).
