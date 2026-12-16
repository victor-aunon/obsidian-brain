# Phase 1 — Data Model

**Feature**: 001-vault-structure-hermes-access
**Date**: 2026-11-03

The "data" here is a directory of Markdown files under version control. There is no database and no
server state; every entity below is either a file, a directory or a value inside a note's frontmatter.
That constraint is deliberate (constitution Principle VI) and shapes everything that follows: every
relationship is a file path or a `[[wikilink]]`, and every invariant is checkable by reading the tree.

---

## 1. Entities

### 1.1 Vault

The root directory and its closed top-level map.

| Attribute | Type | Rule |
| --- | --- | --- |
| `root` | absolute path | The `vault/` subdirectory of the repository. Declared once, via `OBSIDIAN_VAULT_PATH`; the agent never guesses it |
| `categories` | fixed set of 4 | `Projects/`, `Areas/`, `Resources/`, `Archive/` — nothing else at top level for material |
| `system_dirs` | fixed set of 4 | `Inbox/`, `Daily/`, `Attachments/`, `Templates/` |
| `entry_panel` | file | `Home.md` at the root |
| `config_dirs` | dot-folders | `.obsidian/`, `.trash/` — never content, never indexed |
| `root_files` | files at the root | `Home.md` only (navigation, a note of `type: moc`) |

**Validation**: the set of top-level directories under `vault/` must equal
`categories ∪ system_dirs ∪ config_dirs`. Any additional top-level directory *inside the vault* is a lint
failure (FR-001, FR-002). Nothing at the repository root is in this set.

**Repository root, which is not the vault** (constitution v1.1.1, *Dos raíces*): `src/`, `tests/`,
`hermes-agent/`, `specs/`, `.specify/`, `.pi/`, `.git/`, `.vault-index/`, `README.md`, `.gitignore`,
`.gitattributes`. The semantic index sits here rather than inside the vault: it is derived state, and a
cache must never force the vault's closed map to grow.
The linter never walks these except to read `README.md` as documentation. This split is what lets V-01
pass on this repository: a closed map that has to grow whenever a tool appears is not a closed map.

### 1.2 Note

The unit of content. Exactly one file, exactly one category, exactly one frontmatter block.

| Field | Required | Type | Rule |
| --- | --- | --- | --- |
| `title` | yes | string | Matches the H1 or the file stem; unique across the vault |
| `created` | yes | date `YYYY-MM-DD` | Never in the future |
| `type` | yes | enum | `daily` \| `project` \| `area` \| `resource` \| `archive` \| `moc` |
| `tags` | yes | list | May be empty **only** for `type: daily` |
| `aliases` | conditional | list | Required when an alternative name exists; must be unique vault-wide |
| `status` | conditional | enum | Required iff `type: project`: `draft` \| `active` \| `dormant` \| `done` \| `archived`. `draft` records insufficient information (Constitution IV) |
| `client` | conditional | slug | Required iff the note concerns a client's work |
| `privacy` | optional | enum | `sensitive` excludes the note from automated processing |

**Invariants**

- **INV-1** Exactly one category. A note lives in one P.A.R.A. directory or one system directory, never both, never nested beyond two levels below a category.
- **INV-2** Type agrees with location: `type: project` ⇒ under `Projects/`; `type: daily` ⇒ under `Daily/`; and so on.
- **INV-3** Uniqueness: no two notes share a `title` or an `aliases` entry. Violations make wikilinks ambiguous.
- **INV-4** Linkability: a promoted note has at least one outgoing `[[wikilink]]` to an existing note (FR-024).
- **INV-5** No secrets: no field ever holds a credential (FR-023, FR-036).
- **INV-6** Immutability of closed daily entries: content above the agent's marker is append-only.

### 1.3 Category (P.A.R.A.)

| Attribute | Rule |
| --- | --- |
| `name` | one of `Projects`, `Areas`, `Resources`, `Archive` |
| `criterion` | classified by *what action it demands*, never by topic |
| `max_depth` | 2 (`Projects/<project>/<subfolders>`) |

**State transition on a note's category** (all are structural ⇒ FR-019, approval + plan required):

```text
Inbox ──promote──► Projects | Areas | Resources
Projects ──dormant(>30d)──► status: dormant  (same folder)
Projects ──finish───────► Archive/  (structure preserved, never deleted)
Anything ──inactive─────► Archive/
```

### 1.4 DailyEntry

A note of `type: daily` in `Daily/`, named `YYYY-MM-DD.md`.

| Attribute | Rule |
| --- | --- |
| filename | `YYYY-MM-DD.md`, exactly |
| tags | may be empty (only exemption from the non-empty rule) |
| body | chronological; a closed day is historical record |
| agent additions | appended below a dated, attributed marker — never interleaved above it |

It sits outside the four categories because it is a time series that spans them (Principle III). A day
may link to any number of projects and areas.

### 1.5 Project

A note of `type: project` with a `status`, living under `Projects/<name>/`.

```text
draft ──clarified──► active
active ──30d idle──► dormant ──reopened──► active
  │                     │
  └──done───────────────┴──► archived  (note moves to Archive/)
```

`draft` is the explicit fallback for a project whose information is insufficient: the agent
asks, and if the doubt persists it marks the note `status: draft` and notifies the user
instead of guessing (Constitution IV). It is a state, not a permanent home.

`status` is the only field whose absence is a hard error, and only for this type — because an active
project with no state is the exact failure the weekly review exists to catch (Principle VII).

### 1.6 Client

Not a file: a **scope value**. `client: <slug>` in frontmatter marks the segregation boundary.

| Rule | Consequence |
| --- | --- |
| Slug is stable and lowercase | Grouping and filtering work with `git grep` alone |
| Notes with the same slug may reference each other freely | Normal collaboration |
| Derived artifacts never cross slugs | No reusable template or summary mixes two clients (FR-027) |
| Client notes must not be transcribed into `Resources/` unredacted | Principle V |

### 1.7 Template

A note under `Templates/` used as a starting shape. Five of them: daily, project, area, resource, moc.

| Rule | Consequence |
| --- | --- |
| Template output satisfies the full required frontmatter | FR-005 is enforced at birth, not by review |
| Placeholders are plain text (`{{date}}`, `{{title}}`) | No Templater syntax — the agent substitutes them; no plugin dependency (Principle VI) |
| Editing a template is structural | Requires approval (FR-019) |

### 1.8 Change (the version-history record)

| Attribute | Rule |
| --- | --- |
| Author | The agent's configured git identity |
| Scope | One logical change per commit |
| Message | `type(scope): subject` with `feat`/`fix`/`docs`/`refactor`/`chore` |
| Reversibility | `git revert` restores the previous state exactly |
| Publication | Pushed after the write completes (FR-015) |

A change that is not committed does not exist, as far as the constitution is concerned (Principle IV).

### 1.9 Query

Not stored. A read that must be answerable without knowing a path.

| Kind | Mechanism | Requirement |
| --- | --- | --- |
| Full text | `search_files` `target: content`, `file_glob: "*.md"` | FR-010, FR-013 |
| By name / alias | `search_files` `target: files` | FR-010 |
| Backlinks | `git grep -l '\[\[Title' -- '*.md'` | FR-011 |
| By metadata | frontmatter filter over the flat schema | FR-012 |
| Semantic | local embedding index, degradable to full text | FR-010, R3 |

---

## 2. Relationships

```text
Vault 1─┬─* Category      (Projects | Areas | Resources | Archive)
        ├─* SystemDir     (Inbox | Daily | Attachments | Templates)
        └──  Home.md

Category 1──* Note
Note *──* Note          via [[wikilink]] (directed, may be reciprocal)
Note 1──1 Frontmatter
Note *──1 Client        (by slug, optional)
Note 1──* Change        (one note may be touched by many commits)
Template 1──* Note      (a note is created from at most one template)
DailyEntry *──* Note    (a day links to what was touched that day)
```

Cardinality worth noting: `Note *──* Note` is the only many-to-many, and it is the only relationship
that is *searched* rather than *stored* — which is the entire point of "search, don't sort".

---

## 3. Validation rules the linter must enforce

Grouped by the requirement each one proves. Every rule is decidable by reading files; none requires
network access, a plugin, or a running application.

| ID | Rule | Requirement |
| --- | --- | --- |
| V-01 | Top-level directory map is exactly the closed set | FR-001, FR-002 |
| V-02 | No note deeper than 2 levels under a category | FR-001 |
| V-03 | `Home.md` exists and links each category with a link Obsidian can open (search URI or folder markdown link; a folder wikilink is a ghost link) | FR-003 |
| V-04 | The five templates exist and declare the full required frontmatter | FR-004 |
| V-05 | Every note satisfies the required/conditional frontmatter matrix | FR-005 |
| V-06 | Daily filenames match `YYYY-MM-DD.md` | FR-006 |
| V-07 | Every note has ≥1 outgoing wikilink to an existing note | INV-4, FR-024 |
| V-08 | No broken wikilinks or attachment links: a wikilink target must resolve to a note, and a markdown `[text](Attachments/…)` target must resolve to an existing file | FR-011, FR-024 |
| V-09 | No orphan notes — an orphan has neither inbound nor outgoing links to a note (Constitution II) | FR-024 |
| V-10 | Titles and aliases are unique vault-wide | INV-3 |
| V-11 | Notes in `Inbox/` are younger than 7 days | FR-003, Principle III |
| V-12 | Active projects have a next action recorded | Principle VII |
| V-13 | No credential-shaped strings in tracked files **or untracked working-tree files** — the pre-commit gate must see a new note before it becomes history | FR-023, FR-036 |
| V-14 | No excluded artefact is tracked by version control, **and** no path matched by an exclusion rule contains a Markdown note or an attachment — an exclusion must never be a place where the user's content hides. Also: no `.gitkeep` survives in a folder that already holds content — a placeholder that outlives its purpose is clutter inside a P.A.R.A. category | FR-035, FR-038 |
| V-15 | Closed daily entries are unchanged above the agent marker | INV-6 |
| V-16 | No agent-instruction file (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `PROMPT.md`) inside a note folder — reported as a **warning**, because its presence means instructions reached the data path | FR-040, FR-041 |
| V-17 | A derived artefact (a `type: moc` note, a summary, a reusable template under `Resources/`) does not mix two `client:` slugs, and does not carry unredacted client content into `Resources/` — reported as a **warning** when the artefact has no `client:` scope but quotes two or more | FR-027, FR-043 |
| V-18 | Binary attachment files live under `Attachments/` and are linked, not embedded inline (`![[…]]` or `![](…)`). `.canvas` is text and `.obsidian/`/`.trash/` are editor state, not content — Constitution VI | Constitution VI |
| V-19 | Note filenames contain none of the characters forbidden by the constitution's naming convention (`#`, brackets, `:`, `*`, `?`, quotes, angle brackets, backslash); editor state is not content | Constitution naming |

**Where V-16 actually fires.** The skill's pre-commit gate runs with `--changed-since`, which restricts
the run to files the agent touched. An `AGENTS.md` that arrived through a sync is *unchanged*, so the gate
will not see it. V-16 is therefore a **review-time** tripwire: it fires in the full weekly run (S7) and in
any full lint, not in the per-write gate. Assuming otherwise would be worse than having no rule. If the
skill needs to check on every write, it runs `vault-lint --check hygiene` over the whole vault, which is a
policy decision the skill makes, not a behaviour to infer from the linter.

V-17 is the only rule that cannot be fully decided by syntax, and it is written accordingly: it flags the
structural signature (several client scopes converging in a note that declares none) and leaves the
judgement to review.

**V-17 is deliberately advisory and never blocks a commit** (decision 2026-11-03, spec FR-043). The
reason is that the rule cannot be right often enough to hold a veto: whether two client references in
one note are a leak or a legitimate comparison is a judgement about meaning, and a rule that guesses at
meaning while holding a veto gets disabled the first time it is wrong. It reports, the weekly review
reads it, the human decides. The skill's pre-commit gate runs **without** `--strict`, so it enforces the
`error`-severity rules and no warning can block a commit. `--strict` exists as a manual tool and is never
used by the gate — a stricter gate would block the agent from triaging the old `Inbox/` item that V-11 is
reporting, and a gate must never block the repair of the condition it reports.

V-16 is a prompt-injection tripwire, not a style rule. It does not try to judge the file's content;
the existence of an instruction-shaped file inside `Projects/`, `Areas/`, `Resources/`, `Archive/`,
`Inbox/` or `Daily/` is itself the signal. The fix is to delete the file and find out how it arrived,
not to read it and decide whether to comply.

---

## 4. What is deliberately absent

- **No database of notes.** An index would become a second source of truth and drift from the files.
- **No tags taxonomy file.** Tags group by state (`#cliente`, `#esperando`); a controlled vocabulary would recreate the sorting P.A.R.A. exists to avoid.
- **No note IDs.** The path plus the title is the identity; wikilinks are resolved by title, as Obsidian does.
- **No templates in code.** Templates are notes, editable in the same editor as everything else.
