# Implementation Plan: Vault P.A.R.A. estructurado con acceso gobernado de Hermes

**Branch**: `001-vault-structure-hermes-access` | **Date**: 2026-11-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-vault-structure-hermes-access/spec.md`

## Summary

Build the physical vault the constitution describes — the four P.A.R.A. categories plus the system
folders, `Home.md`, five plain-text templates and a flat frontmatter schema — and give the Hermes agent
on the VPS governed read-write access to it through **its own native file tools**, synchronized with the
desktop through a **bare git repository on the VPS**.

The original request named an MCP connector (`mcp-tools-istefox`) as the access layer. Research
(→ [research.md](./research.md) §R2) found that the connector is well built but brings a supply chain
(130 releases in seven months, ONNX runtime and model downloaded from a CDN on first semantic use), a
filesystem-write surface, and no ability to record its own changes in git — while the agent already has
file tools that do the same job with nothing to audit. **The vendor is replaced; every functional
requirement is kept.** Semantic search moves to an embedding index over the configured inference
endpoint (loopback by default; a user-owned remote endpoint only with explicit opt-in and a warning),
which keeps the default strict and makes the exception deliberate rather than implicit.

The result is a vault that is fully operable with nothing but `git`, the agent's file tools and one
stdlib script — which is what constitution Principle VI ("plugins are accelerators, not dependencies")
asks for.

## Technical Context

**Language/Version**: Python 3.11+ (standard library only) for the vault toolchain. Markdown for all
content. No application code, no build step.

**Primary Dependencies**: none outside the Python standard library. `git` ≥ 2.30 is a hard prerequisite
(synchronization *and* the undo mechanism). Optional: an Ollama-compatible embeddings endpoint for semantic search
(loopback by default; a user-owned remote endpoint only with explicit opt-in), and `ripgrep` as a
faster substitute for `git grep` when present.

**Storage**: Markdown files under `vault/` in a git repository. SQLite (stdlib `sqlite3`) for the
semantic index, stored in `.vault-index/` **at the repository root**, outside the vault — derived state
belongs with the tooling (`research.md` §R3), and keeping it out means the vault's closed map does not
grow to accommodate a cache. Excluded from version control, never treated as content.

**Testing**: `unittest` (stdlib), run as `python -m unittest discover -s tests`. Shell-level behaviour in
the quickstart scenarios is exercised manually; each scenario in [quickstart.md](./quickstart.md) is a
release gate.

**Target Platform**: Linux VPS (Debian/Ubuntu, systemd) for the agent; Windows + Obsidian desktop for
the user. Both sides meet only through git.

**Project Type**: CLI tool + agent skill + document templates. Single project, no frontend, no service.

**Performance Goals**: literal search over 5,000 notes in under 1 second; `vault-lint` over 5,000 notes
in under 10 seconds; the post-write gate (`--changed-since`) under 1 second. The user-visible target is
SC-001 (capture in under 15 seconds) and SC-009 (one view answers "what is open").

**Constraints**: offline-capable — no network call at runtime except the configured embeddings
endpoint (loopback by default; remote only with an explicit, warned opt-in); no third-party plugin
required for any requirement; every write must end in a reversible commit before the operation reports
success; nothing in the vault may reach an external service by default (FR-028), with the configured
embeddings endpoint as the only explicit exception.

**Scale/Scope**: one user, thousands of notes, ~9 top-level directories, 5 templates, 15 lint rules,
~1,500 lines of Python including tests.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Gate | Status |
| --- | --- | --- |
| I. P.A.R.A. as the only folder taxonomy | Top-level map is exactly the closed set; depth ≤ 2 under a category; no new top-level folder without an amendment | **PASS** — V-01, V-02 enforce it; the plan creates exactly the map in `data-model.md` §1.1 |
| II. Search, don't sort | No orphan notes; every promoted note has ≥1 link; titles/aliases unique; no organizational-only structures | **PASS** — V-07…V-10; the template set creates no index-only notes; backlinks are searchable without an index |
| III. Frictionless capture, deliberate promotion | `Inbox/` is the single entry point and empties within 7 days; `Daily/` outside P.A.R.A. | **PASS** — V-06, V-11; `Daily/` is a system dir, not a category |
| IV. Human ownership, agent custody **(NON-NEGOTIABLE)** | Additive by default; destructive/structural requires a plan and approval; closed daily entries append-only; every change committed and reversible; no invented facts | **PASS** — operation contract in `contracts/hermes-skill.md`; deletion is `git rm` + commit, so the commit is the trash (FR-026); V-15 guards daily entries |
| V. Client privacy and confidentiality | `client:` scoping; no secrets in notes; no cross-client mixing in derived artifacts | **PASS** — V-13 scans tracked files for credential-shaped values; FR-027 re-scoped in the spec to cross-client contamination. Note: FR-028 keeps inference local by default; a remote endpoint is an explicit, warned opt-in consistent with Principle V's consent clause |
| VI. Plain text, versioned, tool-agnostic | Markdown only; binary attachments isolated; no information exists only in a plugin's state | **PASS** — this is the strongest argument for R2: the vault works with zero plugins. Templates use plain `{{date}}` placeholders, never Templater syntax |
| VII. Living vault | Weekly/monthly/quarterly cycles; MOC only when a cluster justifies it | **PASS** — V-11, V-12 give the cycles something checkable; the MOC threshold (8 notes) is a review rule, not a lint error |
| Governance | Amendment path exists; gates are verifiable; gates are never relaxed to make a change pass | **PASS** — FR-025 forbids weakening gates; the linter is read-only, so it cannot be "made to pass" by changing it locally |

**Gate result: all principles pass. No violations to justify** — see Complexity Tracking below for the
one deviation, which is a vendor substitution rather than a principle violation.

## Project Structure

### Documentation (this feature)

```text
specs/001-vault-structure-hermes-access/
├── plan.md              # This file
├── spec.md              # Feature specification
├── research.md          # Phase 0 — bare repo, access layer, semantic search, tooling
├── data-model.md        # Phase 1 — entities, invariants, 17 validation rules
├── quickstart.md        # Phase 1 — 8 runnable validation scenarios
├── contracts/
│   ├── note-schema.md   # Frontmatter contract
│   ├── hermes-skill.md  # Skill deliverable and operation contract
│   └── vault-lint-cli.md# Linter CLI contract (flags, exit codes, JSON shape)
├── checklists/
│   └── requirements.md  # Spec quality gate
└── tasks.md             # Phase 2 (/speckit.tasks — not created here)
```

### Source Code (repository root)

The repository has **two roots** (constitution v1.1.1, *Dos raíces*): `vault/` holds the user's material
and keeps the closed top-level map; the repository root holds the tooling and is **not** part of the
vault. This is what lets the lint rule that enforces the closed map (V-01) pass on this very
repository, instead of failing because the linter itself needs a folder.

```text
# Repository root — tooling, outside the vault (OBSIDIAN_VAULT_PATH = <repo>/vault)
README.md                     # FR-042 — human setup + day-to-day guide, NOT agent policy
.gitignore                    # FR-035…FR-038
.vault-index/                 # semantic index — derived state, never versioned, outside the vault
.gitattributes                # already committed
specs/                        # Spec Kit (existing)
.specify/  .pi/  .git/        # tooling state (existing)

vault/                        # ── THE VAULT — closed map, constitution v1.1.1 ──
├── Home.md                   # navigation, type: moc
├── Inbox/
├── Daily/
├── Projects/
├── Areas/
├── Resources/
├── Archive/
├── Attachments/
├── Templates/
│   ├── daily.md
│   ├── project.md
│   ├── area.md
│   ├── resource.md
│   └── moc.md
└── .obsidian/                # editor config (partly excluded from version control)

# Skill deliverable (installed by the user on the VPS; lives outside the vault)
hermes-agent/
├── SKILL.md                  # Routing description + operation contract
├── scripts/
│   ├── vault-lint            # executable, stdlib only
│   └── vault_semantic.py     # optional embedding index (degrades cleanly)
└── references/
    └── conventions.md        # points at the constitution; does not copy it

# Toolchain source and tests
src/vault_lint/
├── __init__.py
├── frontmatter.py            # flat-schema parser and validator
├── rules.py                  # V-01…V-17
├── links.py                  # wikilink resolution, backlinks, orphans
└── report.py                 # human and JSON output
tests/
├── test_frontmatter.py
├── test_rules.py
├── test_links.py
└── fixtures/
    ├── hostile/              # prompt-injection corpus for V-16
    ├── mixed-clients/        # cross-client artefacts for V-17
    └── two-roots/            # repo/vault split layout for T016
tests/
├── test_frontmatter.py
├── test_rules.py
└── test_links.py
```

**Structure Decision**: Two roots in one repository. `vault/` is opened directly by Obsidian and is the
only place the user's material lives; the repository root holds `src/`, `tests/`, `hermes-agent/`,
`specs/` and the dot-folders, and Obsidian never sees them. The alternative — content at the repository
root — was rejected because it forces the closed map to grow with every tool, which is exactly what
Principle I forbids; the analysis that produced this decision is recorded as finding C1 in the
`/speckit.analyze` pass. The trade accepted: paths gain one segment, and `OBSIDIAN_VAULT_PATH` must
point at `vault/` rather than at the repository.

## Phasing

| Phase | Delivers | Requirements | Independent value |
| --- | --- | --- | --- |
| 1 | `vault/` with the closed map, `Home.md`, 5 templates, `.gitignore` | FR-001…FR-009, FR-035…FR-038 | A usable, compliant vault in Obsidian today |
| 2 | `vault-lint` with V-01…V-17 and its test suite | FR-024, FR-041, FR-043, and the verification half of I/II/III/VI | Every gate becomes checkable instead of aspirational |
| 3 | `hermes-agent` skill: read path **including the semantic index**, then write path with the operation contract and the trust boundary | FR-010…FR-033, FR-039, FR-040 | The vault becomes conversational, and safely so |
| 4 | `README.md`: setup and day-to-day guide | FR-042 | The system can be rebuilt from scratch by following one document |

The semantic index ships **inside** phase 3 rather than as a later optional increment: FR-010 is a MUST,
and scheduling a MUST as a final optional step is how requirements quietly become aspiration. It remains
degradable — with no index, search falls back to literal and the spec's edge case defines that behaviour —
so it does not block the rest of phase 3.

## Complexity Tracking

No constitutional violations. One deliberate deviation from the user's original suggestion is recorded
here because it changes the architecture and deserves an explicit justification rather than a silent
substitution.

| Deviation | Why needed | Simpler alternative rejected because |
| --- | --- | --- |
| MCP connector replaced by native file tools + local toolchain | The connector's value is structured tools the agent can approximate with its own file tools and one stdlib script; its costs are a single-maintainer supply chain, a CDN-downloaded ONNX runtime, filesystem-write access, and an inability to commit its own changes | Keeping the connector was *simpler to plan* but not simpler to operate: it adds a daemon, a token, a port to defend on the VPS, and a second thing to audit — while leaving the agent responsible for the commit either way. Reversible: if structured tools are later wanted, `obsidian-mcp` (filesystem-based, trash-by-default) is the recorded fallback in research.md §R2 |
| Semantic search implemented here rather than delegated | FR-028 keeps vault content local by default (remote only with explicit opt-in), and the plugin's semantic path fetches its runtime and model from a public CDN | Using the plugin's semantic search was rejected on FR-028 grounds; dropping semantic search entirely was rejected because FR-010 requires it |

## Risks carried into `/speckit.tasks`

1. **Prompt injection through vault content.** The agent reads notes; a clipped web page in
   `Resources/` can contain instructions and no heuristic reliably distinguishes them from the user's.
   **Promoted from a risk to requirements** (FR-039…FR-041): vault content is data and never
   instructions; operating policy lives only in the skill and the constitution; and V-16 flags any
   instruction-shaped file that reaches a note folder. Blast radius is additionally bounded by additive
   -by-default writes, approval for destructive changes, and a commit for everything. Residual risk
   remains and is accepted: the defence is a rule that never has to tell authorised text from poisoned
   text, not a detector that must always be right.
2. **Git identity and credentials on the VPS.** The agent needs its own commit identity and, if the hub
   is reached over SSH, a deploy key. FR-036 forbids putting either in the vault.
3. **The 7-day `Inbox/` limit is a policy, not a technical control.** It can only be enforced by the
   review cycle warning about it; nothing can prevent the user from ignoring it.
4. **`.gitignore` before content.** FR-035…FR-038 land in Phase 1 precisely because a token imported
   into history is not fixed by ignoring it later.
5. **`README.md` is documentation for the human, not policy for the agent.** It now lives at the
   repository root, outside the vault, which removes most of the risk — but the agent still reads it
   whenever it reads the repository, so it must never contain operating rules, or it becomes the
   instruction file FR-040 forbids wearing a friendlier name. Easy to erode by accretion; restate it in
   review.
6. **Two roots drift apart.** `vault/` and the repository root can grow inconsistent assumptions — a
   script that assumes it runs from the vault, a note path missing the `vault/` segment, a `.gitignore`
   pattern that matches nothing because it was written relative to the wrong root. The cheap guard is
   T016 (the linter must never walk the repository root as content) plus S1, which fails loudly when
   Obsidian is pointed at the repository instead of `vault/`.
