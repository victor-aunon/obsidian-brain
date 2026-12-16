# Contract — `vault-lint` CLI

**Consumers**: the `hermes-agent` skill, the weekly/monthly/quarterly review cycles, and CI if it is
ever added.
**Version**: 1.0.0

A single-file Python 3.11+ script, standard library only, no network access. It reads a vault directory
and reports violations of `note-schema.md` and of the validation rules in `data-model.md` §3.

## Invocation

```text
vault-lint [PATH] [--check RULE[,RULE...]] [--exclude RULE[,RULE...]]
           [--json] [--quiet] [--changed-since REF] [--strict]

vault-lint list [PATH] [--type TYPE[,TYPE...]] [--status STATUS[,STATUS...]]
                [--tag TAG[,TAG...]] [--client CLIENT[,CLIENT...]] [--json]
```

| Flag | Meaning |
| --- | --- |
| `PATH` | Vault root, i.e. the `vault/` subdirectory of the repository. Defaults to `$OBSIDIAN_VAULT_PATH`. Required if that is unset. |
| `--check` | Run only the named rules (`V-01`…`V-19`, or a family such as `frontmatter`, `links`, `hygiene`). Default: all. |
| `--json` | Machine-readable output (see below) instead of human lines. |
| `--quiet` | Emit nothing but the exit code. For pre-commit use. |
| `--changed-since REF` | Report only violations touching files changed since `REF`, **including files created but not yet committed**, plus new broken links caused by deleting, renaming or retitling a target (a note or an attachment) even when the note containing the link was not touched. Paths are normalised to the vault root, so a violation path (`Home.md`) matches git's repo-relative output (`vault/Home.md`). Makes the post-write gate fast on a large vault — and, unlike a raw `git diff`, it actually sees the note being written and the links it breaks. |
| `--strict` | Promote `warning` findings to exit-code failures. **Not used by the skill's pre-commit gate** (see below); it is a manual tool for when you want a warning to fail a run on purpose. |
| `--exclude RULE[,RULE\|FAMILY]` | Drop the named rules or families from the run entirely — they are not evaluated and cannot contribute findings. Distinct from `--check`, which selects what to run. Exists so the skill's gate can be strict about everything except a family it is decided should never block (`privacy`, FR-043). |

Read-only. It never modifies the vault; `--fix` is deliberately absent, because every repair is a
content change that must be committed and reviewed like any other.

### The `list` subcommand — metadata query

`vault-lint list` answers a question instead of running a gate. It reads the flat
frontmatter and reports matching notes **and aggregation counts**, which is what FR-012
asks for: `grep` can find a field, but it cannot count by `client:` or `status:` without
a person reading the output.

```text
vault-lint list [PATH] [--type ...] [--status ...] [--tag ...] [--client ...] [--json]
```

| Flag | Meaning |
| --- | --- |
| `--type` | Filter by `type` (comma-separated): `project`, `area`, `resource`, `archive`, `daily`, `moc`. |
| `--status` | Filter by project `status` (comma-separated): `draft`, `active`, `dormant`, `done`, `archived`. |
| `--tag` | Filter by tag; a note matches when it carries any listed tag. |
| `--client` | Filter by `client:` slug. |
| `--json` | Emit the full result object: `vault`, `filters`, `count`, `notes`, `aggregates`. |

All filters are AND-ed together; within one flag the values are OR-ed. The aggregates
(`byType`, `byStatus`, `byTag`, `byClient`) are counted over the matched set, so
`list --type project --status active` answers "how many active projects per client".

Exit codes for `list` differ from the lint run: **`0` even when nothing matches** — an
empty result is a valid answer, not a failure — and only `2` (usage) or `3` (vault
unreadable) indicate a problem. `list` does not run the lint rules and does not require
the vault to be a git working tree.

`list --json` also exposes `privacy`, so an agent can see `privacy: sensitive` before
processing a note's content; the semantic index excludes those notes outright.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Rules ran and found no violations |
| `1` | Rules ran and found violations |
| `2` | Usage error (bad path, unknown rule, unreadable file, **empty effective rule set**) |
| `3` | Vault unreadable or not a version-controlled directory |

Exit code `1` is a normal answer, not a crash. Callers must distinguish it from `2` and `3`: a
misconfigured linter is not a clean vault.

**An empty effective rule set is exit `2`, never `0`.** When `--check` and `--exclude` between them
leave nothing to run — `--check privacy --exclude privacy` is the shortest way to get there — the run
must fail with `no_rules_to_run`, because `0` would be indistinguishable from "the vault is clean". A
gate that executes nothing and reports success is worse than no gate: it costs the same to trust and
returns false assurance. The JSON form reports it as `"effectiveRules": []` alongside the error, so a
caller can tell the two zero-ish outcomes apart without parsing prose.

`--check` selects; `--exclude` subtracts. Neither overrides the other, and empty is an error.

## Output

Human form, one line per violation, `path:line: rule: message`, sorted by path then rule:

```text
Projects/acme/onboarding.md:1: V-05: missing required field `created`
Daily/2026-11-01.md:7: V-08: broken wikilink [[Roadmap Q3]] (no such note)
Inbox/scratch.md:1: V-11: note is 9 days old (limit 7)
```

JSON form, a single object on stdout, so a caller never parses prose:

```json
{
  "vault": "/srv/vault",
  "rules": ["V-01", "..."],
  "violations": [
    {
      "rule": "V-08",
      "path": "Daily/2026-11-01.md",
      "line": 7,
      "severity": "error",
      "message": "broken wikilink [[Roadmap Q3]] (no such note)"
    }
  ],
  "summary": { "files": 1423, "errors": 1, "warnings": 2 }
}
```

**Severity policy, stated once so it is not re-litigated per rule:**

| Severity | Meaning | Affects exit code |
| --- | --- | --- |
| `error` | The note or the structure violates the contract. Nothing about the intent is ambiguous — a missing field, a broken link, a `type` that disagrees with its folder | Always (exit `1`) |
| `warning` | Something a human should look at. Judgement is involved, so the rule informs and does not veto | Only with `--strict` |

Rules that are `warning` by decision: **V-11** (an `Inbox/` item older than 7 days — the age is a prompt
to triage, not a defect in the note), **V-16** (an instruction-shaped file inside a note folder — the
finding means instructions reached the data path, which is a situation to investigate, not a defect in
the note being written) and **V-17** (cross-client aggregation — deciding whether two references are a
leak needs meaning, not syntax). Everything else is `error`.

V-16 being a `warning` is a decision about the **linter's** exit code, not about how seriously to take
the finding. An `AGENTS.md` inside `vault/Projects/` is a stop-the-world event for the **skill**: it
aborts the operation and tells the user how the file got there (see `contracts/hermes-skill.md`). The
linter informs; the skill acts. Putting that policy in the severity would make a file arriving through a
sync block every future commit, which is the kind of gate people disable.

There is no third state and no per-rule threshold ladder: a rule is one severity, fixed. Any change to the
severity of a rule is a change to this contract.

Exit code `1` is produced only by `error`-severity findings; `--strict` promotes warnings.

**The skill's pre-commit gate runs without `--strict`**, so it enforces exactly the `error`-severity rules
(`structure`, `frontmatter`, `links`) and warnings never block. That is deliberate and it replaced an
earlier design in which the gate promoted warnings and excluded only `privacy`: that version blocked the
agent from triaging an old `Inbox/` note, because V-11 would fire on the very note the agent was fixing.
**A gate must never block the repair of the condition it reports.**

The consequence to keep in mind: `--exclude privacy` in the gate became unnecessary, since without
`--strict` no warning can fail a run. The flag stays available; the gate does not need it, and saying so
is cheaper than leaving a redundant exclusion that implies warnings would otherwise block.

## Rule families

| Family | Rules |
| --- | --- |
| `structure` | V-01, V-02, V-03, V-04, V-06, V-18, V-19 |
| `frontmatter` | V-05, V-10 |
| `links` | V-07, V-08, V-09 |
| `hygiene` | V-11, V-12, V-13, V-14, V-15, V-16 |
| `privacy` | V-17 |

Every rule belongs to exactly one family and the families partition V-01…V-19. Adding a rule to no
family makes it unreachable through `--check`, which is a contract violation in itself.

## Performance

A vault of 5,000 notes must lint in under 10 seconds on a small VPS. The implementation reads each file
once, builds an in-memory index of titles and aliases, then resolves links against it — a single pass,
no second pass per note. `--changed-since` restricts the work further and is the mode the skill uses
after a write.
