# Phase 0 — Research

**Feature**: 001-vault-structure-hermes-access
**Date**: 2026-11-03
**Inputs**: [spec.md](./spec.md), [constitution.md](../../.specify/memory/constitution.md)

This file resolves every open technical question before design. Two of them were raised directly by
the user: what a bare repository is and how to work with it, and whether the suggested MCP connector
should be replaced because of its risk profile.

---

## R1. Synchronization topology: what a bare repository is

**Decision**: The VPS hosts a **bare** repository at `/srv/git/obsidian-brain.git`. It is the single
rendezvous point. The desktop vault and the agent's working copy are both ordinary clones that use it
as `origin`.

### What a bare repository actually is

A normal Git repository is two things bolted together: a **working tree** (the files you see and edit)
and a **database** (what lives inside `.git/`: objects, refs, index). A *bare* repository is only the
second half. It has no checked-out files at all — run `ls` in one and you see `HEAD`, `objects/`,
`refs/`, not a single `.md`.

The convention is a `.git` suffix on the directory name, because there is nothing else to look at.

**Why it exists.** Git refuses, by default, to accept a push into the currently checked-out branch of a
non-bare repository (`receive.denyCurrentBranch`). It refuses for a good reason: the push would move
`HEAD` while the working tree still holds the old files, and the next commit would silently undo the
push. A bare repository has no working tree, so the problem cannot occur. That is exactly what a shared
central repository is for, and it is why every hosting service stores bare repositories.

### Does the bare repository have an `origin`?

**No, and it does not need one.** It is the hub, not a spoke. The arrows point *at* it:

```text
   Desktop clone                       VPS
   ┌─────────────┐   push    ┌──────────────────────┐   clone    ┌──────────────┐
   │ ~/obsidian- │ ────────► │ /srv/git/obsidian-   │ ◄────────  │ ~/obsidian-  │
   │   brain     │ ◄──────── │   brain.git (BARE)   │ ────────►  │  brain       │
   │  vault/     │    pull   │  no working tree     │ push/pull  │  vault/      │
   └─────────────┘           │  no origin           │            └──────────────┘
         origin =             └──────────────────────┘       origin =
   ssh://vps/.../obsidian-brain.git                    /srv/git/obsidian-brain.git
```

Both clones are of the **whole repository**, so the agent gets the vault *and* the tooling; the notes live
one level down in `vault/`, and `OBSIDIAN_VAULT_PATH` points there.

- The **desktop clone** has `origin` = `ssh://<user>@<vps>/srv/git/obsidian-brain.git`.
- The **agent's clone** has `origin` = `/srv/git/obsidian-brain.git` (a plain local path — no SSH, no
  credentials, because it is the same machine).
- The **bare repository** has no `origin` unless you deliberately add one.

**You can add an `origin` to it later**, and the only reason to do so is an offsite mirror: set a
remote in the bare repo and push to it, and it becomes both a hub and a replica. It is not needed for
this feature, and adding one would introduce a third party into a circuit that FR-028 keeps closed.

**You never edit files in a bare repository.** There are no files. You interact with it in three ways:
push to it, pull from it, and inspect it read-only with an explicit git dir:

```bash
git --git-dir=/srv/git/obsidian-brain.git log --oneline -10
git --git-dir=/srv/git/obsidian-brain.git branch -a
```

### The three commands that create the topology

```bash
# 1. On the VPS: create the hub (no working tree, cannot be edited by accident)
ssh <vps> 'git init --bare /srv/git/obsidian-brain.git'

# 2. On the desktop: publish the existing history to it
git remote add origin ssh://<user>@<vps>/srv/git/obsidian-brain.git
git push -u origin master

# 3. On the VPS: give the agent its working copy (the whole repository)
git clone /srv/git/obsidian-brain.git ~/obsidian-brain
#    and point the vault variable at the subdirectory:
export OBSIDIAN_VAULT_PATH="$HOME/obsidian-brain/vault"
```

Note the asymmetry in step 3: because the clone is on the same machine as the hub, it uses a plain
filesystem path. That is not a shortcut — it is strictly safer. No SSH key, no exposed port, no network
hop for the synchronisation the agent does dozens of times a day.

### Why not the alternatives

| Alternative | Why rejected |
| --- | --- |
| Push directly into the VPS working clone (non-bare) | Refused by `receive.denyCurrentBranch`; disabling that check makes the working tree silently diverge from `HEAD`. This is the failure mode the check exists to prevent. |
| A private repository on GitHub/GitLab as the hub | Introduces a third party into the path. FR-028 keeps inference local by default and vault content off external services unless the user opts in; a hosted remote is still a copy of the vault on someone else's disk. It also contradicts the user's stated position that the VPS is theirs. |
| Bidirectional file sync (Syncthing, Obsidian Sync, rsync) | Two independent replicas with their own state produce conflicts that neither side can reason about. FR-014 forbids a second synchronization mechanism precisely because git already provides one with a full audit trail. |
| No hub: desktop pulls from the agent's clone | The agent's clone becomes the de facto canonical copy while being a working tree — the same problem as pushing into a non-bare repository, plus the agent's machine becomes a single point of failure. |

**Consequence for the design**: the hub is a deployment artefact created on the VPS, not something this
repository contains. The plan treats its existence as a prerequisite and the quickstart documents the
three commands.

---

## R2. Vault access layer: is the suggested MCP connector acceptable?

**Decision**: **Do not adopt the MCP connector as the access layer.** The agent uses its own native
file tools against the working tree, and the vault gains a small validated toolchain that this
repository owns. Semantic search is delivered by an embedding index built on the configured
inference endpoint (loopback by default), not by the plugin.

This reverses the assumption recorded in the spec at the user's prompting. The reasoning is below, and
it is a reversal of *mechanism*, not of requirements: every functional requirement in the spec is kept.

### What the suggested connector is, verified rather than scored

The plugin is `MCP Connector` (id `mcp-tools-istefox`, formerly `obsidian-mcp-tools`), v3.3.0, MIT,
single maintainer, 57k downloads. Its distinctive feature is `obsidian-mcp-headless`, a Node process
that serves 54 vault tools without Obsidian — the only reason it was chosen, since the agent runs on a
headless server. The design is genuinely good: loopback-only, per-client bearer tokens, stateless
POST transport, tool annotations, `fetch` hardened against SSRF, deletions routed to `.trash/`.

The community scan rates it **"Caution"** with 53 findings. I checked the flagged items in the source
rather than repeating the score, and two of them are overstated:

- **`eval` / `new Function` is not in the plugin's own code.** The only match in the repository is in
  `periodicNotes.test.ts`. The flag comes from a bundled dependency (the ONNX/transformers stack
  selects backends dynamically), not from plugin logic.
- **`child_process` is not a shell for the model.** It lives in
  `features/mcp-client-config/services/childProcesses.ts` and runs `node --version`, `brew --version`
  and an `npx mcp-remote` pre-warm via `execFile` — the "install this client's config for me" feature.
  It is desktop-only and is not reachable from the headless entry point.

The findings that do hold, and the ones that matter here:

1. **Filesystem write access to a vault containing a personal diary and client material.** That is the
   feature, not a defect — but it is the feature the agent already has natively. Adopting the connector
   buys structured tools, not capability.
2. **A supply chain.** 130 releases in seven months, one maintainer, and on first semantic use the
   headless server *downloads* the ONNX runtime and model from `cdn.jsdelivr.net`
   (`src/headless/ortAssets.ts`). For a design whose confidentiality boundary is "nothing leaves the
   VPS", a runtime that fetches executable assets from a CDN is a real contradiction, not a theoretical
   one.
3. **Bypass of the constitution's own guarantees.** Its writes never touch `.git` (dot-folders are
   excluded by design), so it cannot be the thing that guarantees FR-021's versioned, reversible
   change. The agent must wrap every write in a commit regardless — which removes most of the value of
   delegating writes to the plugin in the first place.
4. **A second protocol surface to defend.** A token, a port, a bearer check and a tool allowlist, in
   addition to the VPS's SSH boundary, for a single trusted local client.

### The alternatives, compared on the axis the constitution cares about

Deletion behaviour is listed because Principle IV makes every deletion a recoverable, versioned act —
a connector that deletes permanently by default is structurally incompatible with it.

| Option | Reaches notes via | Needs Obsidian running | Delete default | Verdict for this feature |
| --- | --- | --- | --- | --- |
| **Native file tools** (chosen) | Working tree directly | No | Whatever the agent does, always pre-committed | **Selected** — zero third-party code |
| MCP Connector (`mcp-tools-istefox`) headless | Working tree directly | No | `.trash/` | Rejected (R2 above) |
| `obsidian-mcp` (StevenStavrakis) | Working tree directly | No | Trash; permanent delete requires the exact path repeated | Best MCP fallback if one is ever wanted |
| MCPVault (bitbonsai) | Working tree directly | No | **Permanent** (`none`) unless configured | Rejected — default violates Principle IV |
| `obsidian-mcp-server` (cyanheads) | Local REST API | **Yes** | **Permanent, no confirmation** | Rejected — needs the app; unsafe default |
| Local REST API with MCP (coddingtonbear) | Plugin, in-process | **Yes** | Trash | Rejected — needs the desktop app on the VPS |
| `mcp-obsidian` (MarkusPfundstein) | Local REST API | **Yes** | Has a delete tool | Rejected — needs the app |
| Semantic Notes Vault MCP (aaronsb) | Plugin, in-process | **Yes** | Allowlisted | Rejected — needs the app |
| Obsidian Headless (official, beta) | Sync/Publish CLI | No | n/a | Rejected — Obsidian's own documentation lists "give agentic tools access to a vault without access to your full computer" as a reason to use it, but it is a client for the paid Sync/Publish add-ons, and it speaks no MCP |

Every REST-API-based option is excluded by one fact: **Obsidian is a desktop Electron app and does not
run on a headless server.** Any connector that needs the app is unavailable by construction, which
leaves only filesystem-based options — and among those, the agent's own file tools are the one with no
supply chain at all.

This is also what the upstream project does. `NousResearch/hermes-agent` ships
`skills/note-taking/obsidian/SKILL.md`, which is **filesystem-first**: it resolves `OBSIDIAN_VAULT_PATH`,
then uses `read_file`, `search_files` (with `target: files|content`, regex `pattern`, `file_glob`),
`write_file` and `patch`. It does not use an MCP server. Extending that skill is the lowest-risk path
and keeps the deliverable idiomatic for the agent that will run it.

### What is lost, and how each loss is covered

| Capability the plugin would give | Replacement | Requirement |
| --- | --- | --- |
| Literal + regex content search | `search_files` with `target: content` and `file_glob: "*.md"` | FR-010, FR-013 |
| Semantic search | Embedding index over the configured inference endpoint (loopback by default; remote only with explicit opt-in), SQLite-backed, degrading to literal search when absent | FR-010, spec edge case |
| Backlinks / outbound links | `git grep -l '\[\[Target'` — a link is text, and backward search is what backlinks *are* | FR-011 |
| Frontmatter queries | Python stdlib parser over the flat schema + `list` subcommand | FR-012 |
| Atomic frontmatter edit | Whole-file rewrite under a commit, with a precondition check on unchanged content | FR-012, FR-022 |
| Orphan / broken-link detection | `vault-lint` (this repository, unit-tested) | FR-024 |
| Rename that rewrites links | `git mv` + `vault-lint --fix-links`, reviewed as a diff; renames are structural and need approval anyway (FR-019) | FR-019, FR-024 |
| Recoverable delete | `git rm` — the commit *is* the trash, and it is reversible forever | FR-026 |

**The trade is favourable and it is the constitution's own preference**: Principle VI says plugins are
accelerators, not dependencies, and that no critical information may live only in a plugin's internal
state. A design where the vault is fully operable with nothing but `git`, the agent's file tools and one
stdlib script is the direct implementation of that principle.

### Route to revisit

If structured tools are later wanted, `obsidian-mcp` (StevenStavrakis) is the fallback: filesystem-based,
trash-by-default, Node 22, and it does not need Obsidian. It is recorded here so the decision can be
reopened without repeating the research. Switching later is cheap because the spec's requirements are
written behaviourally and the skill's tool contract is the only thing that changes.

---

## R3. Semantic search without a third-party plugin

**Decision**: An embedding index, built by a script in this repository, querying the configured
inference endpoint (Ollama-compatible embeddings API; loopback by default) and storing vectors in
SQLite (stdlib `sqlite3`). A remote endpoint is accepted only with `VAULT_EMBED_ALLOW_REMOTE=1`, which
is an explicit decision that vault content leaves the VPS and makes the script warn. When the endpoint
or the index is unavailable, search degrades to literal/regex with an explicit notice.

**Rationale**: FR-028 keeps inference local by default, and the remote opt-in is an explicit exception
consistent with Constitution V's consent clause, whereas the plugin's ONNX stack downloads its runtime
and model from a CDN on first use.
The spec's edge case already permits degradation when the index is not built, so the index is an
accelerator and never a dependency — the vault is fully searchable without it.

**Alternatives considered**:
- *Transformers.js inside the vault tooling* — reintroduces a model download and a large JS dependency;
  rejected for the same reason the plugin was.
- *`sqlite-vec` extension* — a compiled binary; adds a build step on the VPS. Linear scan over a few
  thousand notes in pure SQLite is adequate at the stated scale, and `sqlite-vec` can be added later
  without changing the contract.
- *No semantic search at all* — would break FR-010. Rejected.

**Embedding model** is a configuration value, not a constant, so the plan does not pin a vendor. The
index lives in `.vault-index/` **at the repository root, outside the vault** — derived state belongs with
the tooling, and keeping it out means the vault's closed map (Principle I) never grows to accommodate a
cache. It is excluded from version control (FR-035) and never served as content.

---

## R4. Repository hygiene and line endings

**Decision**: A root exclusion file (FR-035…FR-038) and the already-committed `.gitattributes`.

**Rationale**: `core.autocrlf=true` is the machine default; `.gitattributes` with `* text=auto eol=lf`
overrides it so the desktop (Windows/Obsidian), the VPS clone (Linux) and the agent all see LF, which
removes phantom diffs from the synchronization path. Binaries are declared through a custom macro so
`text`, `eol`, `diff` and `merge` are all explicitly unset. The exclusion file must exist **before** the
vault holds real content: the connector and Obsidian both write tokens and volatile state inside
`.obsidian/`, and a file imported into history is not removed by ignoring it afterwards.

**Alternatives considered**: leaving `core.autocrlf` alone (produces CRLF in the working tree, so every
agent edit shows as a whole-file change); CRLF everywhere (breaks the Linux clone and every agent
toolchain). Rejected.

---

## R5. Skill packaging for `hermes-agent`

**Decision**: Deliver `hermes-agent/` as a portable skill directory whose `SKILL.md` follows the
upstream `hermes-agent` frontmatter conventions verified on 2026-11-03:

```yaml
name: hermes-agent
description: <routing text: what it does and when it applies>
version: 1.0.0
author: ...
license: MIT
platforms: [linux]
metadata:
  hermes:
    tags: [...]
    related_skills: []
```

**Rationale**: The upstream repository's own Obsidian skill uses `read_file` / `write_file` / `patch` /
`search_files` and resolves the vault path from `OBSIDIAN_VAULT_PATH` (documented as living in
`${HERMES_HOME:-~/.hermes}/.env`). Matching that shape means the deliverable loads without adaptation,
which is what FR-030 requires. The `description` field governs automatic activation (FR-031), so it must
state *what it does and when it applies* — a vague "helps with notes" does not route.

**Alternatives considered**: shipping a Pi-format skill only (wrong host — the agent runs on the VPS);
shipping a plugin manifest (the agent's extension point is skills, not plugins). Rejected.

---

## R6. Tooling language for the vault scripts

**Decision**: **Python 3.11+ standard library only.** Frontmatter is parsed by a deliberately small
parser for the flat schema (scalars plus inline and block lists), and non-conforming frontmatter is a
lint failure rather than a parse guess. Tests use `unittest`, invoked as
`python -m unittest discover`.

**Rationale**: The schema is flat by design — the constitution argues that an exhaustive frontmatter
scheme turns metadata into a second classification system and violates "search, don't sort". Restricting
the parser to what the schema allows is therefore a feature: it makes drift loud. Stdlib-only means no
`pip install` on the VPS, no lockfile, and nothing to audit beyond files in this repository.

**Alternatives considered**: `pyyaml` (a dependency for a schema with no nesting); Node (adds a runtime
for a 200-line linter); `bash` + `ripgrep` (ripgrep stays as the fast path for search, but robust
frontmatter handling in shell is a liability). Rejected.

---

## R7. Per-folder `AGENTS.md` in the vault: rejected

**Decision**: **No instruction files inside the vault**, at the root or per folder. Agent policy lives in
`hermes-agent/SKILL.md` and the constitution; the human's map is `Home.md`; the human's setup and usage
guide is `README.md` at the repository root.

**Rationale** — the first reason alone settles it:

1. **It is the prompt-injection vector, by construction.** An `AGENTS.md` inside the vault is
   instructions stored in the data path. FR-039 requires the agent to treat everything it reads from
   the vault as data. A per-folder instruction file is the exact negation of that rule, and it is the
   cleanest injection surface available: it only takes one such file arriving through a sync, a web
   clip or a cloned repository to become policy. Whether the agent's harness auto-loads such files
   decides only *how* it gets exploited, not whether.
2. **It breaks the closed top-level map** (Principle I). `Projects/` would hold files that are not
   notes, which then need exemptions from `type`, from INV-1 and INV-2. Every exemption is a crack.
3. **It is structure without retrieval value** (Principle II): nine files describing folders whose
   names already say what they are.
4. **Nine sources of truth** about conventions that must agree with the constitution. They will drift;
   they always do.

**What replaces the intent**

| Need | Where it is served |
| --- | --- |
| The agent knows how to work in the vault | One source: `SKILL.md` + constitution |
| The human understands each folder | `Home.md`, a navigable map (FR-003) |
| Set up and use the system daily | `README.md` at the repository root, addressed to the human |
| Detect that instructions reached the vault | `vault-lint` rule **V-16**, a warning on instruction-shaped files in note folders |

V-16 turns the security concern into a checkable control instead of a promise. It deliberately does not
inspect the file's contents: the presence of such a file in a note folder is the whole signal, and the
response is to remove it and find out how it arrived, never to read it and judge whether to comply.

**Alternatives considered**: a root-only `AGENTS.md` (still instructions inside the data path, and it
would be read by every future tool with their own precedence rules); a single `.vault/conventions.yml`
inside the vault (same boundary problem, and a dot-folder is invisible to the user in Obsidian, so it
would rot); documenting conventions in each template (duplicated five times and silently wrong the day
the constitution is amended). Rejected.

---

## Open items resolved

| From spec / Technical Context | Resolution |
| --- | --- |
| Synchronization mechanism and write authority | R1 — bare repository hub, clones on both sides, pull-before-query and push-after-write |
| Access layer vendor | R2 — native file tools, no MCP server |
| Semantic search without a plugin | R3 — local embedding index over the VPS inference endpoint, degradable |
| Exclusion file contents | R4 |
| Skill format and activation | R5 |
| Tooling language for validators | R6 |
| Where per-folder guidance lives | R7 — nowhere inside the vault; policy in the skill, human guide in `README.md`, detection through V-16 |
| Where tooling lives relative to the vault | R8 below — repository root, outside `vault/` |

---

## R8. Two roots: repository and vault

**Decision**: the user's material lives in `vault/`; the repository root holds the tooling (`src/`,
`tests/`, `hermes-agent/`, `specs/`, dot-folders, `README.md`). `OBSIDIAN_VAULT_PATH` points at `vault/`.

**Rationale**: with the vault at the repository root, every piece of tooling needs a new top-level folder
*inside the vault*. Constitution Principle I declares the top-level map closed and requires an amendment
to add a folder, and lint rule V-01 enforces it — so the linter would have failed on its own repository,
and T022 ("fix every violation") would have been unachievable. Separating the roots keeps the map closed
without weakening the principle, at the cost of one path segment.

This was finding **C1 (CRITICAL)** in the `/speckit.analyze` pass and is reflected as constitution
**v1.1.0**. The constitution now states the split explicitly (section *Dos raíces*), and its vault map no
longer lists `.specify/` or `.pi/`, which live above the vault and were never part of it.

**Alternatives rejected**: amending the constitution to whitelist `src/`, `tests/`, `hermes-agent/` inside
the vault (widens the map exactly as Principle I warns); putting the toolchain in a dot-folder inside the
vault (1,500 lines of Python in an invisible folder; invisible is where maintenance goes to die).

The same reasoning was later applied to the **semantic index**: a first draft placed it at
`vault/.vault-index/`, which would have required adding a folder to the closed map and made V-01 fail as
soon as the index was built — the C1 defect reproduced at a smaller scale. It now lives at the repository
root. The rule that generalises: **derived state follows the tooling, never the data**.

No `NEEDS CLARIFICATION` remains.
