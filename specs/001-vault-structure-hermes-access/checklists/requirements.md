# Specification Quality Checklist: Vault P.A.R.A. estructurado con acceso gobernado de Hermes

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-11-03
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

**All items pass.** 43 functional requirements (FR-001…FR-043, no gaps, no duplicates),
14 success criteria (SC-001…SC-014, in numeric order), 4 prioritized user stories, zero clarification
markers.

### Clarifications resolved (2026-11-03)

- **FR-014 / FR-015 / FR-029 — synchronization topology and write authority.** Git is the single
  channel. The VPS holds a clone; Hermes pulls before every query and pushes after every write. The
  user's framing was explicit ("pull ante cualquier pregunta y push ante cualquier modificación"), so
  resolution went into FR-015 plus a failure-handling requirement (FR-029): a dirty tree, a pull
  conflict or a rejected push must stop the operation and surface it, never be resolved by
  overwriting. This also closed the freshness requirement, which previously depended on an
  undeclared interval: freshness is now defined as "whatever the desktop last published".
- **FR-028 — confidentiality boundary.** Option A with a stronger basis than the option assumed: the
  VPS is the user's own and inference is local, so no third party receives vault content at all. The
  requirement was therefore written as a positive constraint (inference MUST stay inside the VPS, no
  external model or API) rather than as an exclusion list. Reading `Daily/` and client notes is
  permitted without restriction. Residual exfiltration path named explicitly: the access layer's
  outbound fetch capability must be disabled or bounded. FR-027 (client segregation) was retained and
  re-scoped: it now protects against cross-client contamination in derived artifacts, not against
  third parties, because there are none.
- **FR-030 — skill deliverable.** `hermes-agent` is installed on the VPS by the user. Deliverable is a
  portable `hermes-agent/` directory with `SKILL.md` in agent-skill format, installable without
  transformation. Installation itself is explicitly out of scope. The directory name matches the
  skill name, which the Agent Skills specification requires for portability.

### Amendment 2026-11-03 — repository hygiene (FR-035…FR-038, SC-013)

Added at the user's request, to capture a decision discovered while setting up line endings: the vault
needs a root exclusion declaration (`.gitignore`) from the start.

The reason it is a normative requirement rather than housekeeping is security, not tidiness: the
access layer stores its access tokens in the plugin's `data.json` inside the vault. Without an
exclusion, the first `git add .` publishes those tokens, and with git as the synchronization channel
they travel to the VPS remote. FR-036 therefore states the prohibition over *what version control
tracks*, deliberately broader than FR-023, which only covers what the agent writes into notes.

FR-037 makes inheritance explicit (a clone must be protected without manual configuration — the VPS
clone is in scope). FR-038 adds the counterweight the obvious version of this rule would miss:
exclusions must never hide the user's own content, so the criterion for excluding a file is that it is
regenerable, transient, or not user knowledge — not merely that it is inconvenient.

Documented as an assumption that the mechanism is a root exclusion file, so the requirement stays
about behaviour while the deliverable stays concrete. The exclusion file must exist before the vault
holds real content: ignoring a file imported into history does not remove it, and removing it rewrites
published commits.

### Amendment 2026-11-03 — instruction integrity (FR-039…FR-041, SC-014)

Added after the plan review, at the user's direction: the agent must treat vault content as data and
never as instructions.

This was already listed as plan Risk 1 (prompt injection through vault content) with a mitigation. It is
now promoted to requirements, because a risk with a mitigation that lives only in prose is a risk that
gets forgotten. Three parts, deliberately separable:

- **FR-039** states the rule without any need to distinguish authorised text from poisoned text — which
  is the only form of the rule that can actually hold, since no heuristic reliably tells them apart.
- **FR-040** moves policy out of the data path entirely: rules live in the skill and the constitution,
  never in a file inside the vault.
- **FR-041** makes the concern detectable through `vault-lint` rule V-16, so an instruction-shaped file
  that arrives by accident surfaces in review instead of being obeyed.

SC-014 makes it measurable with a hostile fixture corpus, so "the agent treats content as data" is a
test result rather than a claim.

**Related decision (research.md §R7)**: no `AGENTS.md` per folder, and none at the vault root. The
intent behind the idea is served by `Home.md` (human map), `README.md` (human setup and usage guide)
and V-16 (detection). The decisive argument is that an instruction file inside the vault *is* the
injection vector this amendment forbids.

### Amendment 2026-11-03 — `/speckit.analyze` remediation (20 findings)

All findings from the analysis pass were resolved, including both CRITICAL ones.

- **C1 (CRITICAL, constitution).** The plan placed `src/`, `tests/` and `hermes-agent/` at the repository
  root, which *is* the vault root — so the closed map grew with every tool and V-01 failed on this very
  repository, making T022 unachievable. Resolved with **two roots**: the material lives in `vault/`, the
  tooling at the repository root. That required a **MINOR constitution amendment (v1.1.0)**, because the
  old map listed `.specify/` and `.pi/` *inside* the vault. Recorded as `research.md` §R8.
- **C2 (CRITICAL, inconsistency).** The spec's Assumptions still declared the rejected MCP connector as
  "the chosen access layer". Replaced with the native file tools and a pointer to `research.md` §R2.
- **G1/G2/G3 (HIGH, coverage).** FR-022 (concurrent edits), FR-027 (client segregation) and FR-007
  (initial structure committed) had no task at all. Now T033 step 4, new rule **V-17** plus T036, and T005.
- **G4 (HIGH, terminology).** "Servicio de acceso al vault" described something that no longer exists; six
  occurrences rewritten, including SC-010, which is an acceptance criterion.
- **G5 (HIGH, ordering).** FR-010's semantic clause is a MUST and was scheduled last in Polish; moved into
  US2 (T029–T030).
- **M1–M8, L1–L5.** Deployment checklist for FR-014; restoration section for FR-033 (T037); V-14 extended to
  catch content hidden by an exclusion (FR-038); `--strict` added to the CLI flags table; "guía de
  convenciones" disambiguated into "constitución" and "referencia de convenciones"; MCP-era trash
  terminology corrected; SC order fixed; scope of the note contract made explicit; FR-028 made verifiable;
  FR-016/FR-029 boundary stated; FR-035 cross-referenced to FR-038.
- **M8 (README traceability).** The deliverable the user requested had no requirement behind it; it now
  has **FR-042**, and FR-043 makes client segregation checkable.

Counts after remediation: 43 FRs, 14 SCs, V-01…V-17, 46 tasks.

### Deliberate exceptions

- **Product name in Assumptions.** The specification names "MCP Connector (`mcp-tools-istefox`)" only in
  *Assumptions*, as a user-mandated dependency. No FR, acceptance scenario or success criterion
  depends on that name. It stays because it carries two facts the planner cannot rediscover from the
  spec: the access layer cannot itself record version-history entries (hence FR-021 and FR-029 are the
  agent's own steps), and it does not serve Dataview/Templater/commands in server mode (hence FR-009).
- **Templater and Dataview are non-requirements.** Constitution Principle VI forbids depending on
  plugins, and the server-mode access layer does not run them. Recorded so the plan cannot quietly
  reintroduce them.
- **No latency numbers.** Performance appears only as user-visible outcomes (SC-001, SC-009, SC-012),
  so the criteria survive implementation choices.
