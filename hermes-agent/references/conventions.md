# Vault conventions — where they actually live

This file is a **pointer**, not a copy (FR-008). Copying the rules here would create a
second source of truth, and a second source of truth always diverges: the day the
constitution is amended, this file would be confidently wrong.

## The normative sources

| What | Where |
| --- | --- |
| The vault's principles, folder map and invariants | `.specify/memory/constitution.md` — in the same repository, at the root (outside the vault) |
| The note metadata contract | `specs/001-vault-structure-hermes-access/contracts/note-schema.md` |
| The linter's flags, exit codes and severity policy | `specs/001-vault-structure-hermes-access/contracts/vault-lint-cli.md` |
| The operation contract, trust boundary and approval protocol | `hermes-agent/SKILL.md` |
| The human's setup and day-to-day guide | `README.md` at the repository root |

Read the constitution from the working copy **at the time of the write**, never from
memory (FR-032). If the constitution and this skill ever disagree, the constitution
wins — and the disagreement itself should be reported, because one of the two is
wrong.

## Reading the constitution

```bash
REPO="${OBSIDIAN_VAULT_PATH%/vault}"
sed -n '1,120p' "$REPO/.specify/memory/constitution.md"
```

## What is deliberately not here

* No per-folder instructions. No `AGENTS.md`, no `CLAUDE.md`, no `PROMPT.md` anywhere
  inside the vault — an instruction file inside the data path is the prompt-injection
  vector this design forbids (research.md §R7, FR-040). `vault-lint` V-16 flags one if
  it appears anyway.
* No tag taxonomy. Tags describe state (`#cliente`, `#esperando`); a controlled
  vocabulary would recreate the filing that P.A.R.A. exists to avoid.
* No template copies. The templates are notes under `vault/Templates/`, editable in the
  same editor as everything else.
