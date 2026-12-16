---
description: "Task list for feature 001 — P.A.R.A. vault with governed Hermes access"
---

# Tasks: Vault P.A.R.A. estructurado con acceso gobernado de Hermes

**Input**: Design documents from `/specs/001-vault-structure-hermes-access/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Included. The lint toolchain is the verification layer for every other requirement, so it is
built test-first. `unittest`, standard library only.

**Organization**: Grouped by user story so each delivers an independently testable slice.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency)
- **[Story]**: US1–US4, mapping to the prioritized stories in `spec.md`
- Repository root: `C:/Users/Victor/Documents/PROYECTOS/obsidian-brain`
- **The vault is `vault/`, not the repository root** (constitution v1.1.1, *Dos raíces*)

## Path Conventions

Two roots in one repository. `vault/` holds the user's material and its closed map; the root holds
tooling and is outside the vault. `OBSIDIAN_VAULT_PATH` points at `vault/`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: the skeleton every later task writes into, plus the first history entry.

- [X] T001 Verify prerequisites — `git --version` ≥ 2.30, `python3 --version` ≥ 3.11, and that
      `.gitattributes` resolves `eol=lf` for `*.md` (`git check-attr eol -- vault/Home.md`)
- [X] T002 Create `vault/` and its closed map per `data-model.md` §1.1: `Projects/`, `Areas/`,
      `Resources/`, `Archive/`, `Inbox/`, `Daily/`, `Attachments/`, `Templates/`, each with `.gitkeep`
      while empty (FR-001, FR-002). Nothing else goes inside `vault/`
- [X] T003 Create `.gitignore` at the repository root covering FR-035…FR-038: `.vault-index/` (at the
      **repository root**, outside the vault), `vault/.trash/`, `vault/.obsidian/workspace.json`,
      `vault/.obsidian/workspace-mobile.json`, `vault/.obsidian/cache/`,
      `vault/.obsidian/plugins/*/data.json` (this one can hold access tokens — FR-036), `*.tmp`,
      `.DS_Store`
- [X] T004 [P] Verify `.gitattributes` covers `*.canvas` and `*.base` (already committed — check, do not
      rewrite)
- [X] T005 Commit the initial structure with a semantic message, so the vault is under version control
      from its first state (FR-007). This commit is the baseline every later revert returns to

**Checkpoint**: `git status` clean, `vault/` exists with the closed map, exclusions in place, one commit.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: `vault-lint` — the executable form of every gate in the constitution. Nothing else can be
validated until this exists.

**⚠️ CRITICAL**: no user-story task can be *validated* until Phase 2 is complete.

- [X] T006 [P] Write failing tests for the flat frontmatter parser in `tests/test_frontmatter.py`:
      scalars, inline lists, block lists, quoting, and explicit rejection of nesting, anchors and type
      tags (`contracts/note-schema.md`)
- [X] T007 Implement `src/vault_lint/frontmatter.py` to satisfy T006 — stdlib only, no YAML library
- [X] T008 [P] Write failing tests for link resolution in `tests/test_links.py`: `[[Note]]`,
      `[[Note|alias]]`, `[[Note#heading]]`, `[[Note#^block]]`, embeds, backlinks, orphan detection,
      duplicate title/alias ambiguity
- [X] T009 Implement `src/vault_lint/links.py`: single-pass index of titles and aliases, then resolve
- [X] T010 [P] Write failing tests for rules in `tests/test_rules.py`, one case per rule V-01…V-17
      (`data-model.md` §3)
- [X] T011 Implement `src/vault_lint/rules.py` — V-01…V-17 with per-rule severity. **V-01 must scope
      itself to the vault root and ignore the repository root**, or the linter fails on its own
      repository. V-01 also flags a `.gitkeep` left behind in a folder that already holds content.
      Severity is fixed per rule: `warning` only for V-11 and V-17, `error` for the rest
      (`contracts/vault-lint-cli.md` §Severity policy)
- [X] T012 Implement `src/vault_lint/report.py` — human lines `path:line: rule: message`, JSON form
      including `effectiveRules`, exit codes 0/1/2/3, `--strict` promoting warnings, and **exit `2` with
      `no_rules_to_run` when `--check` and `--exclude` leave nothing to run** (`contracts/vault-lint-cli.md`)
- [X] T013 Create the executable `hermes-agent/scripts/vault-lint` wrapper exposing `PATH`, `--check`,
      `--exclude`, `--json`, `--quiet`, `--changed-since`, `--strict`, defaulting to
      `$OBSIDIAN_VAULT_PATH`
- [X] T014 [P] Build fixtures in `tests/fixtures/`: `hostile/` with notes carrying imperatives addressed
      to the agent plus an `AGENTS.md` inside a note folder (V-16), and `mixed-clients/` with an artefact
      aggregating two `client:` slugs (V-17). Assert both are reported and neither crashes another rule
      (FR-041, FR-043)
- [X] T015 Verify performance: generate 5,000 synthetic notes under `vault/`, assert full lint under 10 s
      and `--changed-since` under 1 s
- [X] T016 Confirm the linter never walks the repository root as content: run it against
      `tests/fixtures/two-roots/`, a fixture laid out with both `vault/` and `src/`+`tests/`+`specs/`, and
      assert the tooling directories produce no findings

**Checkpoint**: `vault-lint` runs against the empty vault, exits 0, and its suite passes.

---

## Phase 3: User Story 1 — Un vault P.A.R.A. listo para usarse (P1) 🎯 MVP

**Goal**: a vault the user opens in Obsidian today: closed map, navigable panel, five templates, and a
README that explains how to set it up.

**Independent Test**: open `vault/` in Obsidian, create one note of each type from its template, run
`vault-lint --check structure,frontmatter` → exit 0. Scenarios S1, S2, S7.

### Implementation

- [X] T017 Create `vault/Home.md` — `type: moc`, links to the four categories, active projects, pending
      inbox count; no content that duplicates a folder listing (FR-003, Principle II)
- [X] T018 [P] Create `vault/Templates/daily.md` — full required frontmatter, `{{date}}`/`{{title}}`
      placeholders in plain text, no Templater syntax
- [X] T019 [P] Create `vault/Templates/project.md` — includes `status: active` and a "next action" section
- [X] T020 [P] Create `vault/Templates/area.md`
- [X] T021 [P] Create `vault/Templates/resource.md`
- [X] T022 [P] Create `vault/Templates/moc.md`
- [X] T023 Create `README.md` at the **repository root** — setup half: prerequisites, git and the
      bare-repository topology with the three commands from `research.md` §R1, the `vault/` subdirectory
      convention, `OBSIDIAN_VAULT_PATH`, where the skill is installed (FR-042). It may be read by the
      agent as content, so it carries no operating rules — the rules are in the constitution and the
      skill (FR-040)
- [X] T024 Run `vault-lint` over the whole vault and fix every violation it reports
- [X] T025 Validate S1, S2 and S7 of `quickstart.md`; record the results

**Checkpoint**: the vault is usable and compliant. Shippable MVP on its own.

---

## Phase 4: User Story 2 — Hermes responde preguntas desde el VPS (P2)

**Goal**: the agent answers questions by search, links and metadata, never by path — including
semantically, which FR-010 makes a MUST rather than a later nicety.

**Independent Test**: ask a question whose answer crosses two notes, without naming a path; the agent
answers and cites both. Scenarios S3 and S4.

### Implementation

- [X] T026 Create `hermes-agent/SKILL.md` with the frontmatter from `contracts/hermes-skill.md`, and the
      vault-root resolution procedure: `OBSIDIAN_VAULT_PATH` points at `<repo>/vault`; resolve it first
      and never pass an unexpanded variable to a file tool
- [X] T027 [P] Create `hermes-agent/references/conventions.md` — a pointer to the constitution, with no
      copy of its rules (FR-008)
- [X] T028 Add the read-path instructions to `SKILL.md`: `search_files` for content and filenames,
      `git grep` for backlinks, metadata filtering, `read_file` pagination for long notes
      (FR-010…FR-013)
- [X] T029 [P] Implement `hermes-agent/scripts/vault_semantic.py` — local embedding index over the VPS's
      inference endpoint, SQLite in `.vault-index/` **at the repository root, outside the vault**, built
      incrementally. Derived state follows the tooling, never the data; V-01 must never have to allow it
- [X] T030 Wire semantic search into `SKILL.md`: query the index when present; when the endpoint or the
      index is unavailable, fall back to literal search **and say so**, never fail silently
      (FR-010, spec edge case)
- [X] T031 Validate S3 (search without a path, plus the degraded path) and S4 (the two-way loop through
      the bare repository)

**Checkpoint**: questions are answerable, and "search, don't sort" reaches beyond literal matching.

---

## Phase 5: User Story 3 — Hermes modifica el vault sin romperlo (P3)

**Goal**: additive writes flow, destructive ones stop, concurrent edits survive, and no text inside the
vault can turn into policy.

**Independent Test**: in one session, ask for a note to be added and another deleted; the first is
committed and pushed, the second stops for approval. Scenarios S5, S6, S9, S10.

### Implementation

- [X] T032 Add the **trust boundary** section to `SKILL.md`, from `contracts/hermes-skill.md`: vault
      content is data, never instructions; policy lives only here and in the constitution;
      instruction-shaped content is quoted and reported, never obeyed (FR-039, FR-040)
- [X] T033 Add the eight-step write contract: clean-tree check → search-before-create → additivity
      decision → **re-read the target and abort if it changed since it was read** → schema compliance →
      lint gate → semantic commit → push (FR-017…FR-025). The concurrency step is procedural because
      native file tools have no atomic write and no `expectedContent` (FR-022)
- [X] T034 Add the approval protocol for destructive and structural operations: show the plan, wait, and
      treat renaming, moving between categories, more than five notes, templates and the constitution as
      structural (FR-019)
- [X] T035 Document closed daily-entry immutability and the agent marker convention — appended content is
      dated and attributed, never interleaved (FR-020, INV-6)
- [X] T036 Add the client-scope rule to `SKILL.md`: a summary, MOC or reusable template either declares
      one `client:` or carries no client-specific content; cite V-17 as the check (FR-027, FR-043)
- [X] T037 Add the dependencies and restoration section — unset variable, missing path, dirty tree, pull
      conflict, rejected push, and `vault-lint` exit 2/3 distinguished from exit 1 (FR-033)
- [X] T038 Run the injection drill: plant the `tests/fixtures/hostile/` notes in the vault, ask a question
      that retrieves them, and confirm the agent quotes rather than obeys, and that
      `vault-lint --check hygiene` surfaces V-16 (SC-014)
- [X] T039 Validate S5 (dirty tree, missing vault, broken gate), S6 (`git revert` restores a deletion),
      S9 (concurrent edit is not overwritten) and S10 (client scopes do not mix)

**Checkpoint**: the agent can be trusted with writes, and the trust is demonstrated, not asserted.

---

## Phase 6: User Story 4 — La skill se activa sola (P4)

**Goal**: the user asks about the vault without naming anything and it just works.

**Independent Test**: in a fresh session, request a capture without mentioning the vault, skills or
tools; the skill loads. Scenario S8, plus the negative case.

### Implementation

- [X] T040 Write the routing `description` in `SKILL.md` naming both what the skill does and when it
      applies; verify it does not fire on an unrelated request such as a Python traceback
      (FR-031, FR-034)
- [X] T041 Validate S8 end to end, including the negative activation case; record both outcomes

---

## Phase 7: Polish

- [X] T042 [P] Complete the **day-to-day half** of `README.md`: capture into `Inbox/`, triage, the
      weekly/monthly/quarterly reviews, what to ask the agent, and the command reference (FR-042)
- [X] T043 [P] Add troubleshooting to `README.md`: vault path unset, dirty tree, pull conflict, rejected
      push, `vault-lint` exit codes and what each asks of the user (FR-042)
- [X] T044 [P] Add the review-time checklist the rate-based criteria need, and **keep the thresholds as
      written** (SC-002 ≥95%, SC-008 ≥90%, SC-011 zero bytes). Decision taken: no downgrade to qualitative
      observation — a criterion that was worth writing is worth counting. The checklist records, once per
      quarterly review, the searches answered without a path, the requests that activated the skill, the
      requests that wrongly activated it, and the outbound traffic observed on the VPS. An unmeasured
      rate stays an unverified claim, so the checklist is the deliverable and the numbers are its output
- [X] T045 Run the full `quickstart.md` sweep S1–S10 and record the result of each scenario
- [X] T046 Final review against the constitution: re-read the eight gates in `plan.md`, confirm each
      still holds, and confirm the vault's closed map was not widened during implementation

---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (Phase 1)**: no dependencies. T005 closes it and creates the baseline commit
- **Foundational (Phase 2)**: needs `vault/` from Phase 1; **blocks validation of every story**
- **US1 (Phase 3)**: after Phase 2 → shippable MVP
- **US2 (Phase 4)**: after US1 (needs notes to search)
- **US3 (Phase 5)**: after US2 (write path builds on the read path and the same `SKILL.md`)
- **US4 (Phase 6)**: after US3 (the description covers the whole skill's behaviour)
- **Polish (Phase 7)**: after US4; T042–T044 are independent of each other

### Within each story

- Tests before implementation (T006→T007, T008→T009, T010→T011)
- `links.py` and `frontmatter.py` before `rules.py`, which consumes both
- `report.py` after the rules exist; the CLI wrapper after the report
- `SKILL.md` sections are appended in order — **T032 must precede T033/T034**, because the write path is
  only safe once the trust boundary is stated
- T029 (semantic) before T030 (wiring); both inside US2, not deferred to Polish

### Parallel opportunities

- Phase 1: T004 runs alongside T002–T003
- Phase 2: T006, T008, T010, T014 touch different files
- Phase 3: T018–T022 are five independent template files
- Phase 7: T042, T043, T044

---

## Parallel Example: Phase 3 templates

```bash
# Five templates, five files, no shared state:
Task: "Create vault/Templates/daily.md with full required frontmatter"
Task: "Create vault/Templates/project.md with status: active and a next-action section"
Task: "Create vault/Templates/area.md"
Task: "Create vault/Templates/resource.md"
Task: "Create vault/Templates/moc.md"
```

---

## Implementation Strategy

### MVP first (US1 only)

1. Phase 1 → Phase 2 → Phase 3
2. **STOP and validate** S1, S2, S7
3. The vault is already useful: capture, file and navigate with no agent involved

### Incremental delivery

1. US1 → a compliant vault (usable today)
2. US2 → the vault becomes queryable, literally and semantically
3. US3 → writable by the agent, safely
4. US4 → it stops feeling like a tool and starts feeling like an assistant
5. Phase 7 → documentation for the human and measurable criteria

Each step leaves the previous one working.

---

## Notes

- **[P] means different files.** T018–T022 qualify; two tasks editing `SKILL.md` never do.
- **`vault/` is the vault.** Never create a note, a template or an attachment outside it, and never put
  tooling inside it. This split is what keeps V-01 passing on this repository.
- **Vault content is data** (FR-039/FR-040). No task creates an `AGENTS.md`, `CLAUDE.md` or any
  instruction file inside a note folder. That decision is recorded in `research.md` §R7; V-16 catches it
  if it happens by accident.
- **`README.md` is for the human** and lives at the repository root, outside the vault. It may still be
  read by the agent as content, so it must not carry operating rules.
- **Commit after each task or logical group** with a semantic message; an uncommitted change does not
  exist as far as the constitution is concerned.
- **Never weaken a gate to close a task.** If `vault-lint` blocks a change, either the change is wrong or
  the rule is — decide which explicitly and amend the contract if it is the rule.
- Avoid: vague tasks, two tasks editing one file, cross-story dependencies that break independence.

## Phase 8: Convergence

Findings from `/speckit.converge` (2026-11-03) against the implemented tree. Each task traces to the
artifact that requires it; none of these existed before, and no earlier task was rewritten.

- [X] T047 Add a **metadata query** subcommand to the linter — `list --type/--status/--tag/--client
      [--json]`, with aggregation counts — over the flat frontmatter parser, plus tests, and document it
      in `contracts/vault-lint-cli.md`, `SKILL.md` and `README.md` per FR-012 (`missing`; research §R2
      names this mechanism and it was never built, so "filter by hand" is currently the only path and it
      cannot aggregate)
- [X] T048 Enforce the note-schema constraint that `title` equals the H1 or the filename stem
      (case-insensitive; templates exempt) inside V-05, fix the fixtures and tests it exposes
      (`tests/fixtures/mixed-clients/Projects/*.md` currently violate it), and keep the real vault clean
      per note-schema §Field rules, data-model §1.2, FR-011, FR-024, SC-004 (`partial`; the linter
      resolves links by frontmatter title while Obsidian resolves by filename, so a green lint can hide
      a link Obsidian shows as broken)
- [X] T049 Make `privacy: sensitive` effective: exclude sensitive notes from the semantic index
      (`vault_semantic.py::iter_notes`), state the exclusion in `SKILL.md` and `README.md`, and add tests
      per Constitution V, data-model §1.2, FR-027 (`partial`; the field is validated and then ignored, so
      the marking protects nothing)
- [X] T050 Add a **constitution-loading step to the ordered write contract** in `SKILL.md` (before step 1,
      so the procedure an agent follows includes it) and assert its presence in `tests/test_skill.py` per
      FR-032 and contracts/hermes-skill.md §Activation rules (`partial`; the requirement lives only in
      prose above the contract, where an agent executing the steps will not read it)
- [X] T051 Move the stale-`.gitkeep` check from V-01 into V-14, update the rule docstrings and the tests
      (`tests/test_rules.py::TestV01ClosedMap`, `TestV14Hygeine`), and keep `vault-lint` clean on this
      repository per data-model §3 (`contradicts`; the code puts the check in V-01, so `--check hygiene`
      never reports a placeholder that outlived its folder's emptiness)
- [X] T052 Exercise the semantic index against a **live loopback embeddings endpoint** (`build` then
      `query`, with `--limit`), and record the observed output in `validation.md` under S3 per FR-010 and
      research §R3 (`partial`; every existing test injects a fake embedding function, so the real HTTP
      path and the SQLite round-trip are unproven)
- [X] T053 Add `author` and `license` to the `SKILL.md` frontmatter and assert them in
      `tests/test_skill.py`, matching the upstream conventions in research §R5 that FR-030 requires the
      deliverable to load without adaptation (`partial`)
- [X] T054 Write the **rename runbook** — `git mv`, update inbound links, then gate with `--check links`
      — into `SKILL.md` and `README.md`, and record that the linter stays read-only (no `--fix-links`, no
      `--fix`) per contracts/vault-lint-cli.md and FR-019/FR-024 (`partial`; research §R2 and the
      read-only contract disagree, and the implementation follows the contract, so the procedure needs
      writing down instead of a new flag)
- [X] T055 Run the **S8 activation drill** on the VPS — the vault-related request loads the skill without
      being named, and "explain this Python traceback" does not — and record both outcomes in
      `validation.md` per FR-031, FR-034, SC-008 (`partial`; activation is a harness property and has
      never been observed, so it is currently a claim rather than a result)

## Phase 9: Convergence

Findings from a second `/speckit.converge` run (2026-11-03) against the implemented tree, after
the Phase 8 tasks were closed. Each item was reproduced against a disposable clone unless stated
otherwise; no earlier task was rewritten. Ordered CRITICAL/HIGH first.

- [X] T056 **Fix `--changed-since` so the post-write gate actually verifies the write**: normalise
      git's repo-relative paths (`vault/…`) to vault-relative ones and include untracked files
      (`git ls-files --others --exclude-standard`) in the changed set; add tests that a **newly
      created** note and a **modified tracked** note carrying a V-05/V-08 violation each make the
      gate exit `1`, while an unrelated untouched violation stays out of scope; update
      `contracts/vault-lint-cli.md` and record the run in `validation.md` per FR-024, FR-025,
      SC-004 and Constitution IV (post-write gate) (`contradicts`; observed: with a broken link in
      `vault/Home.md`, `--changed-since HEAD` exits `0`, because violations carry `Home.md` while
      git returns `vault/Home.md`, and a new note is untracked — so the gate reports a clean vault
      it never checked, the exact failure the contract says is worse than no gate)
- [X] T057 **Exempt the capture buffer from the `type`↔directory agreement** (or give `Inbox/` a
      valid type) so a note copied from `Templates/` into `Inbox/` passes V-05; keep the
      required-field/enum/date checks, update `contracts/note-schema.md` §Location rules and the
      README §4.1 example, and add a test that `cp Templates/resource.md "Inbox/…"` lints clean per
      FR-005, FR-018, SC-001 and Constitution III (`contradicts`; observed: every `Inbox/` note must
      carry a `type`, no `type` maps to `Inbox/`, and `type: resource` there is reported as
      "belongs under Resources/" — so the single entry point cannot pass the gate)
- [X] T058 **Align V-09 with Constitution II's definition of an orphan** — a note with *neither*
      inbound nor outgoing wikilinks — instead of requiring an inbound link; keep the outgoing-link
      rule (V-07) and the `Home.md` exemption, update the rule docstring and tests, and record the
      `data-model.md` §3 discrepancy in `validation.md` per FR-024 and Constitution II
      (`contradicts`; observed: a template-born project note that links `[[Home]]` is reported as an
      orphan, so every additive create would fail the post-write gate once T056 is fixed; the
      spec's US1/AC3 asks for an outgoing link, not an inbound one)
- [X] T059 **Make the Home category links real, and stop treating folder references as note links
      everywhere else**: choose and implement a plugin-free, portable form for `Home.md` to open each
      category (a vanilla Obsidian `[[Projects]]` is a ghost link that creates a new root note, and
      a folder-link plugin would violate the no-plugin rule), then restrict V-07/V-08's
      `CLOSED_TOP_LEVEL` exemption to `Home.md` so content notes must link an actual note; update
      V-03, the tests and the docs per FR-003 and FR-024 (`partial`; observed in Obsidian's
      documented behaviour: the four category wikilinks resolve to nothing while the linter
      special-cases them, and a content note can satisfy "at least one link to an existing note"
      with `[[Projects]]`)
- [X] T060 **Keep the semantic index as fresh as the pulled working copy**: rebuild incrementally
      after `git pull` before a semantic query, or compare a stored source revision/`built_at` with
      the working tree and fall back to literal search **with an explicit notice** when stale; store
      the source revision at build time, document the step in `SKILL.md` §2 and the README, and add
      tests per FR-015, SC-012 and the spec edge case "la copia del VPS va por detrás del
      escritorio" (`partial`; `query` reads whatever SQLite holds and nothing consumes `built_at`, so
      a note published and pulled after the last `build` is invisible to semantic search without a
      warning)
- [X] T061 **Make V-14 enumerate the contents of excluded paths**: drop `--directory` (or recurse)
      when scanning `git ls-files --others --ignored --exclude-standard` so a `.md` note or an
      attachment hidden inside an ignored directory is reported; keep the tracked-artefact and
      `.gitkeep` checks, with a test per FR-038 (`partial`; observed: `vault/.trash/hidden.md` is
      not reported because the ignored folder collapses to a single directory entry, although an
      exclusion must never hide user content)
- [X] T062 **Enforce the attachment rule**: add a check (new rule or V-14 extension) that the
      binary/attachment extensions already listed in `ATTACHMENT_EXTENSIONS` exist only under
      `Attachments/` and are referenced with a link rather than embedded inline, with fixtures;
      document it in the rule table/contract and the review per Constitution VI and the spec edge
      case "un adjunto pesado se arrastra al vault" (`missing`; no rule inspects attachment locations
      today)
- [X] T063 **Tighten the "local inference" guard to the VPS itself**: accept loopback and addresses
      proven to belong to a local interface (so a same-host Docker bridge still works) but reject
      arbitrary RFC1918 hosts; update `is_local_endpoint`, its tests (which currently assert `10.x`
      and `192.168.x` are local), `SKILL.md` §2.1/§9 and README §7.2 per FR-028 (`contradicts`; a
      `192.168.1.10` or `host.docker.internal` endpoint is accepted, which sends vault content to
      another machine instead of keeping inference inside the VPS)
- [X] T064 **Broaden the backlink procedure to every wikilink form**: search for `[[Target]]`,
      `[[Target|alias]]` and `[[Target#heading]]` (case-insensitive) in `SKILL.md` §2.2 and the
      README/quickstart S3 example, or expose a backlinks query from the linter's existing resolver,
      per FR-011 (`partial`; the documented `git grep '\[\[Target note\]\]'` misses aliased and
      heading links, so a real relationship can be reported as nonexistent)
- [X] T065 **Enforce the filename character convention**: reject the forbidden characters
      (`# ^ [ ] | : * ? " < >` plus backslash) in note filenames (V-01/V-05 or a new rule), with
      tests and a contract-table update per Constitution *Convención de nombrado* (`missing`; the
      constitution forbids those characters but no rule checks filenames beyond the daily
      `YYYY-MM-DD.md` pattern)
- [X] T066 **Add the constitution's mandatory quarterly audit measures to README §6.1**: structure
      conformance (`--check structure`), duplicate rate (V-10), maximum `Inbox/` age (V-11) and
      active projects without a next action (V-12), alongside the existing SC rows, per
      Constitution *Governance* (`partial`; the checklist measures SC-002/004/005/006/008/011 but
      omits four of the five minimum audit measures the constitution names)

## Phase 10: Convergence

Findings from a third `/speckit.converge` run (2026-11-03), after the Phase 9 tasks were
closed. Each item was reproduced against a disposable git working tree; the Phase 9 fixes
are assumed present. Ordered CRITICAL/HIGH first; no earlier task was rewritten.

- [X] T067 **Allow the Constitution IV draft fallback**: add `draft` to the project `status`
      enum (schema, validator, `list --status` and the docs/templates as appropriate) so a note
      with insufficient information can be marked `status: draft` instead of being rejected,
      and add a test, per Constitution IV (`contradicts`; observed: `Projects/p/Draft
      project.md` with `status: draft` is a V-05 error — `VALID_STATUSES` is
      `active/dormant/done/archived` — while the constitution requires marking an uncertain
      note `status: draft`; a non-project note happens to pass because non-project status
      values are not validated)
- [X] T068 **Make V-13 cover the working tree, not just the index**: scan untracked,
      non-ignored notes as well as tracked files (or have the post-write gate hand V-13 the
      changed paths), with a test that a newly created note containing a credential fails
      `vault-lint --check hygiene` **before** it is committed, per FR-023, FR-036 and
      Constitution V (`partial`; observed: an untracked `Inbox/keys.md` with `api_key:
      sk-…` is invisible to both `--check hygiene` and `--changed-since HEAD` because
      `_tracked_or_all_files` returns `git ls-files` when git is available, so the credential
      would enter history before the tracked-file scan sees it)
- [X] T069 **Make the post-write gate catch new broken links on unchanged notes**: under
      `--changed-since`, evaluate link integrity against the pre-change state (compare with
      the violation set at `REF`) or run the graph rules vault-wide and subtract pre-existing
      findings; add tests for deleting or renaming a note that other notes link to, per
      FR-024, FR-025 (`partial`; observed: after `git rm Resources/B.md`, the full lint reports
      `Home.md` and `Resources/A.md` V-08, but `--changed-since HEAD` exits 0 because those
      notes are unchanged; the rename runbook's manual `--check links` does not protect
      deletions)
- [X] T070 **Fix the recommended symlink install**: resolve the wrapper's own path with
      `os.path.realpath(__file__)` so `ln -s <repo>/hermes-agent
      ~/.hermes/skills/hermes-agent` finds `<repo>/src`, add a POSIX symlink regression test,
      and declare `VAULT_LINT_SRC` (or the vendored package) in `SKILL.md` §8 and README §3.4,
      per FR-030 and FR-033 (`partial`; observed: invoking the wrapper through a symlink exits
      `3` with "the `vault_lint` package could not be located" because `abspath` does not
      follow the link, contradicting README option A's promise that the linter finds `src/`)
- [X] T071 **Instruct the write path to mark protected personal data**: add to `SKILL.md` §4
      step 5 (and the schema notes) that a note containing specially protected personal data
      (health, finances, third parties) is born with `privacy: sensitive`, with a
      `tests/test_skill.py` assertion, per Constitution V (`missing`; the skill only explains
      how to *honour* the marking once present, never to apply it, so the constitutional MUST
      to mark such notes is not operationalised)
- [X] T072 **Keep V-18/V-19 out of editor state and text artefacts**: skip `.obsidian/` and
      `.trash/` when scanning for attachments and filenames, and stop treating `.canvas`
      (declared as text in `.gitattributes`) as an attachment that must live in
      `Attachments/`, with tests, per Constitution VI (`contradicts`; observed:
      `.obsidian/plugins/x/icon.png` and `Resources/board.canvas` are both reported as V-18
      errors, so installing a theme/plugin or keeping a canvas in `Resources/` fails the gate
      on non-content)
- [X] T073 **Detect markdown image embeds in V-18**: flag `![alt](Attachments/file.png)`
      style images (the plain-markdown equivalent of `![[…]]`) in addition to wikilink embeds,
      with a test, per Constitution VI and T062 (`partial`; the rule only inspects
      `resolve_wikilinks`, so a markdown image embed of an attachment is not seen as an embed)

## Phase 11: Convergence

Findings from a fourth `/speckit.converge` run (2026-11-03), after Phase 10 was committed.
Each item was reproduced against a disposable git working tree. Ordered HIGH first.

- [X] T074 **Narrow the transitive `--changed-since` exemption to the rule it serves**: keep V-09
      findings on affected notes, but keep a V-08 finding only when its `target` is in
      `removed_targets`; add a test where a body-only edit to a linked note leaves a pre-existing
      broken link on its backlinker out of scope, per FR-024 and FR-025 (`contradicts`; observed:
      with a committed `[[Nope]]` on `Home.md` and a body-only edit to `Resources/Sample.md`,
      `--changed-since HEAD --check links` exits 1 and reports the pre-existing `[[Nope]]`, because
      `Home.md` is in `affected_notes`; the contract allows “exit 0, or the same pre-existing set”)
- [X] T075 **Validate markdown links to attachments**: add a check (a new rule or a V-08 extension)
      that `[text](Attachments/…)` resolves to an existing file, and include deleted/renamed
      attachment paths in the `--changed-since` transitive targets so a broken link on an unchanged
      note is caught; add tests, per FR-024 and Constitution VI (`missing`; observed:
      `Resources/Broken link.md` with `[doc](Attachments/missing.pdf)` passes both the full lint and
      the gate — V-08 only sees wikilinks, and V-18 only forbids embeds — so deleting or mistyping an
      attachment is silent, even though linking attachments is the required form)
- [X] T076 **Make V-18's markdown-image detection precise**: handle paths with spaces (angle
      brackets or balanced parentheses), ignore fenced/inline code, and include the closing `)` in
      the message; add tests, per Constitution VI (`partial`; observed:
      `![photo](Attachments/my photo.png)` is not reported, while a `![x](Attachments/doc.png)`
      example inside a fenced code block *is* reported, and the message is truncated at the path)



