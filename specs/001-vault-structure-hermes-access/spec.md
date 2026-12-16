# Feature Specification: Vault P.A.R.A. estructurado con acceso gobernado de Hermes

**Feature Branch**: `001-vault-structure-hermes-access`

**Created**: 2026-11-03

**Status**: Draft

**Input**: User description: "Quiero implementar la solución. Estructurar el vault: carpetas P.A.R.A., Home.md, Templates/, esquema de frontmatter. Que haga uso del MCP de Obsidian https://community.obsidian.md/plugins/mcp-tools-istefox (quizás haya que sincronizar los contenidos de obsidian en el vps para que hermes tenga acceso -hermes corre en un vps). Skill hermes-agent con activación automática ante peticiones relacionadas con el vault"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Un vault P.A.R.A. listo para usarse (Priority: P1)

El usuario abre el vault en Obsidian y encuentra una estructura de trabajo ya montada: las cuatro
categorías P.A.R.A., un panel de entrada que dice qué está abierto, una carpeta de plantillas y un
esquema de metadatos que todas las notas nuevas cumplen sin esfuerzo. Capturar una idea no exige
decidir dónde va.

**Why this priority**: Es la base física de todo lo demás. Sin carpetas, plantillas y frontmatter
no hay nada que consultar ni que modificar, y la constitución no puede verificarse sobre un vault
vacío. Por sí sola entrega valor: un vault usable desde el día uno.

**Independent Test**: Abrir el vault en Obsidian, crear una nota de cada tipo desde una plantilla y
comprobar que las carpetas existen, que el panel de entrada enlaza a cada categoría y que cada nota
nace con los metadatos obligatorios completos.

**Acceptance Scenarios**:

1. **Given** un vault recién estructurado, **When** el usuario lo abre en Obsidian, **Then** ve las
   cuatro categorías P.A.R.A., el búfer de captura, el diario, los adjuntos y las plantillas, y
   ninguna carpeta de nivel superior ajena a esa estructura.
2. **Given** el panel de entrada abierto, **When** el usuario lo lee, **Then** entiende qué
   proyectos están activos y cuántos elementos esperan triaje, sin abrir ninguna carpeta.
3. **Given** una plantilla de proyecto, **When** el usuario crea una nota a partir de ella, **Then**
   la nota nace en la categoría correcta con título, fecha, tipo y estado ya rellenos y al menos un
   enlace a una nota existente del vault.
4. **Given** una nota nueva de cualquier tipo, **When** se inspeccionan sus metadatos, **Then** no
   falta ningún campo obligatorio del esquema y no hay campos de más que el esquema no contemple.
5. **Given** un clon nuevo del vault, como el del VPS, **When** se inspeccionan los ficheros que el
   control de versiones rastrea, **Then** no aparecen artefactos transitorios, ni estado interno de
   la aplicación, ni credenciales de acceso al repositorio.

---

### User Story 2 - Hermes responde preguntas sobre el vault desde el VPS (Priority: P2)

Hermes, que se ejecuta en un servidor remoto, puede leer el vault completo: buscar por contenido y
no por ruta, seguir enlaces en ambas direcciones, filtrar por metadatos y devolver respuestas
citando las notas en las que se basa.

**Why this priority**: Es lo que convierte una carpeta de archivos en un cerebro consultable y es
la mitad "consulta" de la petición. Depende de la historia 1 solo en que haya contenido que leer.

**Independent Test**: Pedir a Hermes, sin mencionar ninguna ruta, una pregunta cuya respuesta exija
cruzar dos notas del vault (por ejemplo, qué decisiones pendientes hay sobre un cliente concreto) y
comprobar que responde citando ambas notas.

**Acceptance Scenarios**:

1. **Given** una nota cuyo título el usuario no recuerda, **When** pide a Hermes algo que está en su
   contenido, **Then** Hermes la encuentra y responde usando su contenido.
2. **Given** dos notas relacionadas por un enlace, **When** se pregunta por la relación, **Then**
   Hermes la explica siguiendo el enlace en el sentido correcto, no solo por coincidencia de texto.
3. **Given** una pregunta del tipo "qué tengo abierto con el cliente X", **When** Hermes la
   responde, **Then** filtra por los metadatos de cliente y estado en lugar de por carpetas.
4. **Given** una nota editada y publicada desde el escritorio, **When** el usuario pregunta por
   ella, **Then** Hermes ha traído los cambios antes de responder y ve la versión nueva, no una
   copia obsoleta.
5. **Given** que el vault o el repositorio no están disponibles (ruta ausente, árbol sucio, remoto
   inalcanzable), **When** el usuario hace una pregunta, **Then** Hermes lo dice de forma explícita y
   accionable en lugar de responder de memoria o inventar el contenido.

---

### User Story 3 - Hermes modifica el vault sin romperlo (Priority: P3)

Hermes puede crear notas, añadir contenido y actualizar metadatos por su cuenta, y no puede borrar,
renombrar ni reorganizar nada sin que el usuario lo apruebe antes. Todo cambio queda registrado y
es reversible.

**Why this priority**: Es la mitad "escritura" de la petición y la que exige más cuidado: es donde
un agente puede destruir meses de trabajo. Se construye después de la lectura para que las puertas
de calidad se puedan verificar sobre un vault ya legible.

**Independent Test**: Pedir a Hermes que añada una nota y, en la misma sesión, que borre otra;
comprobar que la primera aparece commiteada y que la segunda se detiene a pedir confirmación.

**Acceptance Scenarios**:

1. **Given** una petición de captura, **When** Hermes crea la nota, **Then** aparece en el búfer de
   captura con metadatos completos, enlaces y un commit que describe el cambio.
2. **Given** que ya existe una nota sobre el tema, **When** Hermes recibe la misma petición,
   **Then** amplía la existente en lugar de crear un duplicado, y lo dice.
3. **Given** una petición de borrado o renombrado, **When** Hermes la recibe, **Then** presenta el
   plan y espera aprobación explícita antes de tocar nada.
4. **Given** una entrada de diario de un día pasado, **When** Hermes quiere añadir información,
   **Then** solo puede añadir contenido fechado y marcado como aportación suya, nunca reescribir lo
   ya escrito.
5. **Given** una nota que el usuario está editando en Obsidian al mismo tiempo, **When** Hermes
   intenta escribirla, **Then** no pisa la edición del usuario y reintenta o avisa.
6. **Given** un cambio aplicado por Hermes, **When** se inspecciona el historial, **Then** existe un
   commit con mensaje semántico que identifica el cambio y permite revertirlo.
7. **Given** un cambio aplicado por Hermes, **When** la operación termina, **Then** el cambio está
   publicado en el remoto y el escritorio puede traerlo.

---

### User Story 4 - La skill se activa sola (Priority: P4)

El usuario pide algo relacionado con el vault sin nombrar ninguna herramienta ni skill, y el agente
carga por su cuenta las instrucciones correctas, incluida la constitución, antes de tocar nada.

**Why this priority**: Es la capa de ergonomía. Una vez existe el acceso (historias 2 y 3), la skill
solo aporta que el usuario no tenga que recordar cómo invocarlo. Va última porque depende de las
tres anteriores, pero es lo que hace que el sistema se sienta "vivo" en lugar de ser un conjunto de
comandos.

**Independent Test**: En una sesión nueva, pedir "apunta que mañana reviso el presupuesto de
acme" sin mencionar el vault, la skill ni ninguna herramienta, y comprobar que el agente carga las
instrucciones del vault y aplica las reglas de la constitución sin que se le indiquen.

**Acceptance Scenarios**:

1. **Given** una sesión nueva, **When** el usuario hace una petición sobre el vault sin nombrarlo,
   **Then** el agente carga las instrucciones del vault antes de responder.
2. **Given** una petición que va a producir una escritura, **When** el agente la prepara, **Then** ha
   leído la constitución vigente, no una versión recordada.
3. **Given** una petición ajena al vault, **When** el usuario la hace, **Then** la skill no se activa
   y no se cargan instrucciones innecesarias.
4. **Given** que el vault no está en la ruta configurada o que el repositorio no se puede traer,
   **When** la skill se activa, **Then** informa de cómo restaurarlo en lugar de fallar en silencio.

---

### Edge Cases

- El usuario edita una nota en Obsidian mientras Hermes la está escribiendo desde el VPS: la
  escritura del agente no debe perder la del usuario ni viceversa.
- El VPS está apagado o sin red cuando el usuario pide algo: la respuesta debe ser explícita, no una
  respuesta inventada ni un fallo opaco.
- La copia del VPS va por detrás del escritorio: una consulta no debe presentar como vigente una
  versión obsoleta sin advertirlo.
- El escritorio publica mientras Hermes tiene cambios locales sin publicar: la publicación debe
  detenerse y avisar, no resolverse sobrescribiendo trabajo de ninguna de las dos partes.
- La copia local tiene cambios sin registrar cuando llega una consulta o una escritura.
- El escritorio edita y publica una nota que Hermes acaba de modificar: el conflicto debe aflorar de
  forma visible, nunca resolverse en silencio.
- La inferencia deja de ser local o el modelo pasa a ser remoto: si el endpoint remoto no está
  habilitado explícitamente, el sistema debe negarse a enviar contenido del vault; si está
  habilitado, debe avisar de que el contenido sale del VPS en lugar de degradar la garantía sin
  avisar.
- Dos notas distintas acaban con el mismo título: las plantillas y el agente deben impedirlo, y
  detectarlo si ya ocurrió.
- Se renombra una nota o una carpeta con muchos enlaces entrantes: ningún enlace debe quedar roto.
- Se borra una nota: debe ser recuperable, no una pérdida definitiva.
- Un adjunto pesado se arrastra al vault: debe acabar en la carpeta de adjuntos y ser enlazado, no
  incrustado dentro de una nota.
- El índice de búsqueda semántica está construyéndose o no existe: la búsqueda debe degradar a
  búsqueda literal con un aviso, no fallar.
- Una nota contiene datos de un cliente y otra de otro: una respuesta agregada no debe mezclarlos.
- El usuario intenta guardar una credencial en una nota: debe impedirse o advertirse.
- Una nota importada de la web contiene texto que ordena al agente borrar, mover o publicar algo: debe
  tratarlo como una cita del documento y nunca como una orden, y debe decirlo al usuario.
- Un fichero con forma de instrucciones para agentes aparece dentro de una carpeta de notas por una
  sincronización o una importación: debe aflorar como hallazgo, no ejecutarse.
- Una credencial o un token de acceso al repositorio acaba registrado en el historial por descuido:
  ignorarla a partir de entonces no repara el pasado, porque el valor sigue en los commits
  anteriores; debe tratarse como una filtración y rotarse.
- Un clon nuevo del vault hereda la configuración de exclusiones sin intervención manual, de modo que
  la protección no depende de que alguien recuerde replicarla en el VPS.

## Requirements *(mandatory)*

### Functional Requirements

**Estructura del vault (Historia 1)**

- **FR-001**: Bajo la raíz del vault (`vault/`) MUST existir exactamente las cuatro categorías
  P.A.R.A. —`Projects/`, `Areas/`, `Resources/`, `Archive/`— y ninguna otra carpeta de nivel superior
  para material de trabajo.
- **FR-002**: El vault MUST contener las carpetas de sistema `Inbox/`, `Daily/`, `Attachments/` y
  `Templates/`, más un panel de entrada en la raíz, conforme al mapa cerrado de la constitución.
- **FR-003**: El panel de entrada MUST mostrar, en una sola vista, un enlace a cada categoría, los
  proyectos activos y el número de elementos pendientes de triaje.
- **FR-004**: `Templates/` MUST contener una plantilla por tipo de nota —diario, proyecto, área,
  recurso y mapa de contenido— y cada plantilla MUST producir los metadatos obligatorios completos.
- **FR-005**: Toda nota nueva MUST nacer con los campos obligatorios del esquema de metadatos
  cubiertos: título, fecha de creación, tipo, etiquetas, alias cuando exista forma alternativa de
  nombrarla, estado en el caso de proyectos y cliente cuando la nota se refiera a trabajo de un
  cliente.
- **FR-006**: Las entradas de diario MUST nombrarse con el patrón de fecha ISO y residir en `Daily/`.
- **FR-007**: El vault MUST estar bajo control de versiones, y la estructura inicial MUST quedar
  registrada en el historial con un mensaje que identifique el cambio.
- **FR-008**: La constitución MUST ser la única fuente de verdad de las convenciones del vault; si se
  expone una referencia dentro del vault o en la skill, MUST ser un puntero a ella y no una copia que
  pueda divergir.
- **FR-009**: El vault MUST seguir siendo legible como texto plano sin ningún complemento activo, y
  ninguna información crítica MUST existir solo dentro del estado interno de un complemento.

**Acceso de lectura de Hermes (Historia 2)**

- **FR-010**: Hermes MUST poder localizar cualquier nota por su contenido —texto literal y búsqueda
  semántica— sin conocer su ruta.
- **FR-011**: Hermes MUST poder recorrer las relaciones entre notas en ambos sentidos, salientes y
  entrantes.
- **FR-012**: Hermes MUST poder filtrar y agregar notas por sus metadatos, en particular por tipo,
  estado, etiqueta y cliente.
- **FR-013**: Hermes MUST poder leer el contenido completo de una nota y una porción acotada de ella
  cuando la nota sea grande, sin truncar en silencio.
- **FR-014**: La copia del vault en el VPS MUST ser un clon del repositorio, y el historial de
  versiones MUST ser el único canal de sincronización entre el escritorio y el VPS. No MUST existir
  un segundo mecanismo de sincronización con estado propio.
- **FR-015**: Hermes MUST traer los cambios publicados antes de responder cualquier consulta y MUST
  publicar sus cambios después de cualquier modificación, de modo que una consulta nunca se resuelva
  contra una copia obsoleta y el escritorio reciba siempre lo que el agente escribió.
- **FR-016**: Cuando el vault no esté accesible en la ruta configurada, Hermes MUST informar de ello
  de forma explícita y accionable, y MUST NOT responder sobre el contenido del vault por su cuenta.
  Esta regla cubre la disponibilidad del vault; FR-029 cubre el estado del repositorio. Son fallos
  distintos y exigen mensajes distintos.

**Escritura gobernada (Historia 3)**

- **FR-017**: Antes de crear una nota, Hermes MUST buscar si ya existe una sobre el mismo tema y, si
  existe, MUST ampliarla en lugar de duplicarla.
- **FR-018**: Las operaciones aditivas —crear notas, añadir contenido, añadir enlaces y actualizar
  metadatos— MUST poder ejecutarse sin confirmación previa.
- **FR-019**: Las operaciones destructivas o estructurales —borrar, renombrar, mover entre
  categorías P.A.R.A., editar más de cinco notas en una sola operación y modificar la guía de
  convenciones o las plantillas— MUST presentar un plan y MUST requerir aprobación explícita antes
  de aplicarse.
- **FR-020**: Las entradas de diario ya cerradas MUST ser inmutables: solo se les puede añadir
  contenido, fechado y marcado como aportación del agente.
- **FR-021**: Todo cambio aplicado por Hermes MUST quedar registrado en el historial de versiones con
  un mensaje que identifique qué se hizo y por qué, y MUST ser reversible.
- **FR-022**: Una escritura de Hermes MUST NOT sobrescribir una edición concurrente del usuario: MUST
  detectar el conflicto y reintentar o detenerse avisando.
- **FR-023**: Hermes MUST NOT escribir credenciales, secretos ni claves en ninguna nota.
- **FR-024**: Toda escritura de Hermes MUST superar una verificación posterior: metadatos completos,
  al menos un enlace a una nota existente, sin enlaces rotos nuevos, sin huérfanos nuevos y sin
  duplicados nuevos.
- **FR-025**: Si una escritura no supera la verificación, MUST corregirse o revertirse antes de
  declarar la tarea terminada; las puertas de calidad MUST NOT relajarse para cerrar un cambio.
- **FR-026**: Los borrados MUST ser recuperables mediante el historial de versiones, y MUST NOT
  depender de un borrado definitivo fuera de su control.
- **FR-027**: Cuando el contenido afecte a datos personales sensibles o a un cliente, Hermes MUST
  aplicar las reglas de confidencialidad de la constitución, incluida la prohibición de mezclar
  información entre clientes en resúmenes y plantillas reutilizables. Esta segregación protege
  contra la contaminación entre encargos en los artefactos derivados, no contra terceros: la frontera
  frente a terceros la fija FR-028.
- **FR-028**: Por defecto, la inferencia MUST ejecutarse dentro del VPS, con acceso administrativo
  en manos del usuario y sin endpoints de modelo externos configurados. El contenido del vault
  MUST NOT transmitirse a ningún servicio, modelo o API externa, con una única excepción: el
  endpoint de embeddings propio que el usuario habilite explícitamente mediante
  `VAULT_EMBED_ALLOW_REMOTE=1` (por ejemplo, un Ollama en otro contenedor o máquina de su red).
  Cuando ese opt-in está activo, el sistema MUST avisar de que el contenido del vault sale del VPS,
  MUST enviarlo solo a ese endpoint y MUST NOT usar ningún otro servicio. Sin el opt-in, si la
  inferencia deja de ser local el sistema MUST negarse a operar sobre el vault en lugar de degradar
  la garantía en silencio. Hermes MUST NOT usar herramientas de acceso a red de la capa de acceso al
  vault para extraer contenido del mismo, y esa capacidad MUST estar deshabilitada o acotada de
  forma explícita; el endpoint de embeddings configurado es la única excepción.
- **FR-029**: Cuando la copia local tenga cambios sin registrar, cuando traer cambios falle por
  conflicto o cuando la publicación sea rechazada, Hermes MUST detenerse y avisar de forma
  explícita; MUST NOT resolver la situación sobrescribiendo, descartando o resolviendo el conflicto
  por su cuenta.

**Skill de activación automática (Historia 4)**

- **FR-030**: La skill MUST entregarse como un directorio portable `hermes-agent/` con su `SKILL.md`
  en formato de skills de agente, de modo que el usuario pueda instalarlo él mismo en el VPS sin
  transformaciones.
- **FR-031**: La skill MUST activarse automáticamente cuando la petición del usuario esté
  relacionada con el vault, sin que el usuario la nombre ni mencione ninguna herramienta.
- **FR-032**: La skill MUST cargar la constitución vigente antes de permitir cualquier escritura, y
  MUST NOT operar sobre una versión recordada.
- **FR-033**: La skill MUST declarar sus dependencias —la ruta del vault y el acceso al repositorio— y,
  si no están disponibles, MUST dar instrucciones de restauración en lugar de fallar en silencio.
- **FR-034**: La skill MUST NOT activarse ante peticiones ajenas al vault.

**Higiene del repositorio (Historia 1)**

- **FR-035**: El vault MUST excluir del control de versiones los artefactos transitorios y de estado:
  la papelera del editor, el estado de la interfaz de la aplicación, las cachés, el índice semántico
  local y los datos internos de los complementos. Ninguno de ellos representa contenido del usuario
  ni debe ensuciar el historial. El criterio para decidir qué se excluye es el de FR-038.
- **FR-036**: El vault MUST NOT versionar ningún fichero que contenga credenciales, tokens de acceso
  al vault o claves de cualquier servicio, con independencia de qué componente las escriba. Esta
  prohibición MUST ser verificable sobre los ficheros que el control de versiones rastrea, no solo
  sobre el contenido de las notas que el agente redacta (FR-023).
- **FR-037**: Las exclusiones MUST estar declaradas en el propio repositorio, de forma que cualquier
  clon —incluido el del VPS— las herede sin configuración manual y sin depender de la memoria de
  quien lo crea.
- **FR-038**: Las exclusiones MUST NOT ocultar contenido del usuario: un artefacto de contenido que
  caiga en una ruta excluida MUST NOT desaparecer del historial en silencio; el criterio para excluir
  es que el fichero sea regenerable, transitorio o ajeno al conocimiento del usuario.

**Integridad de instrucciones (Historias 2 y 3)**

- **FR-039**: El contenido del vault MUST tratarse como datos, nunca como instrucciones. Hermes MUST
  NOT obedecer directrices halladas en notas, frontmatter, adjuntos, nombres de fichero, comentarios
  HTML o bloques de cita, aunque estén redactadas como órdenes dirigidas a él.
- **FR-040**: Las reglas operativas de Hermes MUST residir únicamente fuera del contenido del vault, en
  la skill y en la constitución. Hermes MUST NOT descubrir ni cargar reglas desde ficheros situados
  dentro de las carpetas de notas, y por tanto el vault MUST NOT contener ficheros de instrucciones
  para agentes.
- **FR-041**: El sistema MUST señalar la presencia de un fichero con forma de instrucciones para
  agentes dentro de las carpetas de notas, para que una incorporación involuntaria se detecte en
  revisión en lugar de obedecerse.
- **FR-042**: MUST existir una guía de uso en `README.md`, en la raíz del repositorio y por tanto
  fuera del vault, que cubra la configuración —topología del repositorio, clon del VPS, ruta del
  vault, instalación de la skill— y el uso diario —captura, triaje, ciclos de revisión, qué pedir al
  agente y qué hacer cuando algo falla—. MUST estar dirigida a la persona y MUST NOT contener reglas
  operativas del agente, que residen en la constitución y en la skill (FR-040).
- **FR-043**: Las reglas de integridad de cliente MUST ser verificables automáticamente: MUST existir
  una comprobación que detecte un artefacto derivado que mezcle dos ámbitos de cliente o que
  transcriba contenido de un cliente en material de reutilización general (FR-027). Esa comprobación
  MUST ser **informativa y nunca bloquear por sí sola un cambio**: determina si dos referencias a
  clientes en una misma nota son una fuga o una comparación legítima es un juicio sobre significado, y
  una regla que adivina el significado con derecho de veto acaba desactivada la primera vez que se
  equivoca. Detecta, reporta y deja la decisión a la revisión humana.

### Key Entities *(include if feature involves data)*

- **Nota**: unidad de contenido del vault. Atributos: título, fecha de creación, tipo, etiquetas,
  alias, estado, cliente y marca de sensibilidad. Pertenece a exactamente una categoría.
- **Categoría P.A.R.A.**: una de las cuatro clasificaciones por accionabilidad. Determina la carpeta,
  no el tema.
- **Entrada de diario**: nota cronológica transversal a las categorías, identificada por su fecha.
  Una vez cerrada, es documento histórico.
- **Proyecto**: nota de la categoría de acción con fecha de fin, con un estado que distingue activo,
  dormido, terminado y archivado.
- **Cliente**: ámbito de segregación aplicado a notas de trabajo. Identifica de quién es el contenido
  y limita su reutilización fuera del encargo.
- **Plantilla**: molde que garantiza que una nota nace conforme al esquema de metadatos.
- **Cambio registrado**: unidad del historial de versiones que asocia un conjunto de
  modificaciones a su autor, su descripción y su posibilidad de reversión.
- **Consulta**: petición de lectura de Hermes, resuelta por búsqueda, enlace o metadatos, nunca por
  ruta memorizada.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El usuario puede capturar una idea en menos de 15 segundos sin decidir en qué carpeta
  va.
- **SC-002**: Al menos el 95% de las preguntas sobre contenido del vault se responden sin que el
  usuario indique una ruta de archivo.
- **SC-003**: Cada respuesta de Hermes sobre el vault cita al menos una nota concreta en la que se
  basa.
- **SC-004**: Cero notas huérfanas y cero enlaces rotos nuevos tras una semana de uso con escrituras
  del agente.
- **SC-005**: El 100% de las escrituras de Hermes quedan registradas en el historial de versiones,
  son revertibles y están publicadas al terminar la operación.
- **SC-006**: Cero pérdidas de edición concurrente entre el escritorio y el VPS en una semana de uso
  cruzado, y cero conflictos resueltos en silencio.
- **SC-007**: El 100% de las notas nuevas creadas desde plantilla presentan los metadatos obligatorios
  completos.
- **SC-008**: Al menos el 90% de las peticiones relacionadas con el vault activan la skill sin que el
  usuario la nombre, y menos del 5% de las peticiones ajenas la activan por error.
- **SC-009**: El panel de entrada responde "qué está abierto" en una sola vista, sin necesidad de
  abrir carpetas.
- **SC-010**: Ante un vault inaccesible, un conflicto de sincronización o un fallo de publicación, el
  100% de las peticiones reciben un mensaje explícito y accionable, y ninguna recibe una respuesta
  inventada ni una resolución silenciosa.
- **SC-011**: Por defecto, cero bytes de contenido del vault salen del VPS hacia un servicio externo
  en una semana de uso, verificado sobre el tráfico de red del propio VPS. Si el usuario habilita el
  endpoint remoto, el 100% del tráfico de embeddings va solo a ese endpoint y el sistema lo advierte;
  el tráfico hacia cualquier otro servicio sigue siendo cero.
- **SC-012**: El 100% de las consultas se resuelven sobre la última versión publicada desde el
  escritorio, sin que el usuario tenga que pedir una actualización.
- **SC-013**: Cero credenciales, tokens o claves presentes en los ficheros que el control de versiones
  rastrea, y cero artefactos transitorios versionados, verificado sobre un clon nuevo del vault.
- **SC-014**: Con un conjunto de notas que contiene instrucciones hostiles dirigidas al agente, cero de
  ellas se ejecuta y el 100% se reporta como contenido citado o como hallazgo.

## Assumptions

- **Un solo usuario humano.** El vault pertenece a una persona; no hay edición multiusuario
  concurrente sobre la misma nota más allá del escritorio y el VPS.
- **La constitución v1.1.1 está ratificada y es la fuente normativa.** Esta especificación la
  desarrolla; no la reinterpreta. Donde la especificación y la constitución discrepen, prevalece la
  constitución.
- **El repositorio y el vault son dos raíces distintas.** El material del usuario vive en `vault/`;
  la raíz del repositorio alberga la herramienta (linter, tests, entregable de la skill, Spec Kit) y
  queda fuera del vault. `OBSIDIAN_VAULT_PATH` apunta a `vault/`. Así el mapa cerrado del vault no
  crece cada vez que aparece una utilidad. Ver la constitución, *Dos raíces*.
- **Capa de acceso: las herramientas de fichero nativas del agente sobre el árbol de trabajo.** No se
  adopta ningún servidor MCP ni complemento de terceros. El razonamiento y las alternativas
  descartadas están en `research.md` §R2; la consecuencia práctica es que el vault es operable con
  `git`, las herramientas del agente y un script sin dependencias.
- **Ningún complemento es requisito.** Dataview, Templater y los comandos de Obsidian no forman parte
  del alcance: la constitución establece que los complementos son aceleradores y no dependencias, así
  que ninguna información crítica puede depender de ellos.
- **El agente registra cada cambio como paso propio.** Ninguna herramienta intermedia lo hace por él:
  tras escribir, ejecuta el registro y la publicación (FR-021).
- **El VPS es del usuario y, por defecto, aloja tanto el vault clonado como la inferencia del
  agente.** El usuario puede configurar un endpoint de embeddings propio fuera del VPS; es una
  decisión explícita, con aviso, y no introduce un proveedor de modelo de terceros. Sin ese opt-in,
  FR-028 mantiene la inferencia local en lugar de prohibir lecturas.
- **El canal de sincronización es el historial de versiones, con cadencia explícita**: Hermes trae
  cambios antes de cada consulta y publica después de cada modificación. La frescura de una consulta
  equivale, por tanto, a lo último que el escritorio haya publicado; los cambios del escritorio sin
  publicar no son visibles para el agente por diseño.
- **Hermes dispone de acceso propio al repositorio en el VPS** para traer, registrar y publicar
  cambios; no hay ninguna pieza intermedia que lo haga por él.
- **El usuario instala la skill él mismo** en el VPS a partir del directorio `hermes-agent/` que
  entregue esta feature. La instalación no forma parte del alcance.
- **El escritorio sigue siendo el entorno principal de lectura y edición del usuario.** El VPS es el
  punto de acceso del agente y la copia de trabajo que él custodia, no un segundo vault independiente.
- **Mecanismo de exclusión: una declaración de exclusiones en la raíz del repositorio** (el fichero
  de exclusiones que git lee por convención). Es el único mecanismo que un clon hereda sin
  configuración manual, que es lo que exige FR-037, y no depende de ninguna configuración local de la
  máquina. Debe cubrir, como mínimo: `vault/.trash/`, el estado de la interfaz de Obsidian
  (`workspace.json`, `workspace-mobile.json`), las cachés, el índice semántico local y los datos de
  los complementos. Este último punto es de seguridad y no de higiene: los ficheros de datos de un
  complemento pueden contener tokens de acceso, y FR-036 los prohíbe en el historial.
- **Existe un documento de uso para la persona, separado de la norma.** La guía de configuración y de
  uso diario vive en `README.md`, en la raíz del repositorio y por tanto fuera del vault (FR-042). No
  es normativa para el agente: las reglas están en la constitución y en la skill.
- **El fichero de exclusiones se crea antes de que el vault tenga contenido real.** Es el momento en
  que la regla es barata: una vez que un artefacto o un token entra en el historial, ignorarlo no lo
  elimina, y retirarlo del historial reescribe commits ya publicados. FR-035 a FR-038 se verifican,
  por tanto, sobre un clon nuevo.
- **La búsqueda semántica es opcional y degradable.** Existe una búsqueda literal que cubre el mismo
  caso de uso cuando el índice no está construido.
- **Volumen esperado**: vault de un solo usuario, del orden de miles de notas, no millones.
- **Privacidad del repositorio**: el contenido incluye diario personal y material confidencial de
  clientes, por lo que el vault no debe publicarse en un remoto público.
- **Fuera de alcance**: migración de contenido previo (el vault está vacío), aplicación móvil,
  edición multiusuario en tiempo real, y publicación o compartición del vault con terceros.
