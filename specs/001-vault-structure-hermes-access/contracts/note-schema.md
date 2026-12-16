# Contract — Note frontmatter schema

**Consumers**: the vault linter, the `hermes-agent` skill, the note templates, and any script that
writes a note.
**Version**: 1.0.0

This is the contract every note must satisfy. It is intentionally flat: the constitution argues that an
exhaustive frontmatter scheme turns metadata into a second classification system and defeats "search,
don't sort". A note that cannot express its metadata here does not get a new field; it gets a
conversation about amending this contract.

## Scope

The contract applies to every Markdown file under the **vault root** (`vault/`, the path in
`OBSIDIAN_VAULT_PATH`). Nothing outside that root is a note: the repository's `README.md`, `specs/` and
`hermes-agent/` documents are tooling and documentation, and the linter does not judge them by this
contract. With the vault root at `vault/`, this exemption is structural rather than a special case —
there is no `README.md` inside the vault to exempt.

## Block format

The frontmatter is the first block of the file, delimited by `---` on its own line, containing a
single YAML mapping. Nothing before it, not even a blank line or a BOM.

```markdown
---
title: Rediseño de onboarding de Acme
created: 2026-11-03
type: project
tags: [cliente, onboarding]
aliases: [Onboarding Acme]
status: active
client: acme
---

# Rediseño de onboarding de Acme

Cuerpo de la nota...
```

## Field rules

| Field | Required when | Type | Constraint |
| --- | --- | --- | --- |
| `title` | always | string, non-empty | Equals the H1, or the filename stem when there is no H1. Unique vault-wide. |
| `created` | always | `YYYY-MM-DD` | Valid calendar date, not in the future. |
| `type` | always | enum | One of `daily`, `project`, `area`, `resource`, `archive`, `moc`. |
| `tags` | always | list of strings | Empty list allowed **only** when `type: daily`. No `#` prefix inside the value. |
| `aliases` | when an alternative name exists | list of strings | Each unique vault-wide; used for wikilink resolution. |
| `status` | iff `type: project` | enum | `draft`, `active`, `dormant`, `done`, `archived`. `draft` is the fallback when the information is insufficient (Constitution IV); the agent marks it and says so. |
| `client` | iff the note concerns a client | slug | `^[a-z0-9][a-z0-9-]*$`. |
| `privacy` | optional | enum | `sensitive`. Excludes the note from automated processing. |

## Location rules

`type` must agree with the directory:

| `type` | Directory |
| --- | --- |
| `daily` | `Daily/` |
| `project` | `Projects/<project>/` |
| `area` | `Areas/<area>/` |
| `resource` | `Resources/<topic>/` |
| `archive` | `Archive/` (any subtree of the original category) |
| `moc` | anywhere its subject lives; never a duplicate of a folder listing |

`Inbox/` is the one exception: it is the pre-classification capture buffer, so a note
there carries the `type` it will be promoted to and the directory agreement is not
enforced until promotion (Constitution III, FR-005/FR-018). A note copied from
`Templates/resource.md` into `Inbox/` is valid with `type: resource`.

## Ordering

Emit fields in the order of the table above. The linter accepts any order — ordering exists so that
diffs between two notes of the same type are readable, not because a machine needs it.

## Accepted value syntax

Only three shapes, so a stdlib parser never has to guess:

1. **Bare scalar** — `title: Some text`, quoted only when it contains `:` or starts with a special character.
2. **Inline list** — `tags: [cliente, esperando]`.
3. **Block list** — one `- item` per line, indented consistently.

Nested mappings, anchors, aliases, multi-document streams and tags with type coercion (`!!str`,
`!!date`) are **out of contract**. The linter rejects them with an explicit error rather than
misinterpreting them.

## Client scope

A note that concerns a client's work carries `client: <slug>`. The rule that matters for derived
artefacts (FR-027, checked by V-17): a note that aggregates material — a `type: moc`, a summary, a
template under `Resources/` meant for reuse — must either declare a single `client:` or contain no
client-specific content at all. Two scopes converging in a note that declares none is the signature of
a cross-client leak, and it is what V-17 reports.

## Violations and their meaning

| Violation | Meaning |
| --- | --- |
| Missing required field | The note was not born from a template, or was edited outside the contract |
| `type` disagrees with directory | The note was moved without updating metadata, or filed by topic instead of action |
| Duplicate `title` or `aliases` | Wikilinks are now ambiguous; resolve before anything else |
| Tag list empty on a non-daily note | The note has no retrieval surface beyond its title |
| Entity-shaped value in any field | Credential leak; treat as an incident, not a lint error (see FR-036) |
