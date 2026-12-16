# Quickstart — validating feature 001 end to end

Runnable scenarios that prove the feature works. Each one states prerequisites, steps and the observable
result. Schemas live in [contracts/](./contracts/) and [data-model.md](./data-model.md); this file does
not repeat them.

**The repository has two roots** (constitution v1.1.1): `vault/` holds the user's material, the
repository root holds the tooling. Every scenario below respects that split.

**Prerequisite for all scenarios**: the repository cloned, git and Python 3.11+ installed, and the vault
path exported:

```bash
# The vault is a SUBDIRECTORY of the repository, not the repository itself.
export OBSIDIAN_VAULT_PATH="$HOME/obsidian-brain/vault"

# The skill is installed on the machine, outside the vault.
export VAULT_LINT="$HOME/.hermes/skills/hermes-agent/scripts/vault-lint"
```

On the desktop, Obsidian opens `…/obsidian-brain/vault`, not the repository root. If it opens the
repository root, the closed-map check in S1 fails and the failure is real, not a test artefact.

---

## S1 — The structure is exactly the closed map (FR-001, FR-002, FR-003)

```bash
ls -1 "$OBSIDIAN_VAULT_PATH"
```

**Expected**: `Home.md`, `Inbox`, `Daily`, `Projects`, `Areas`, `Resources`, `Archive`, `Attachments`,
`Templates` — plus only dot-folders. No `src`, no `tests`, no `hermes-agent`, no `specs`: those live one
level up and are invisible to the vault.

```bash
"$VAULT_LINT" --check structure
```

**Expected**: exit `0`.

---

## S2 — A note born from a template is compliant without editing it (FR-004, FR-005, SC-007)

```bash
cd "$OBSIDIAN_VAULT_PATH"
mkdir -p "Projects/demo-project"
cp Templates/project.md "Projects/demo-project/Sample project.md"
"$VAULT_LINT" --check frontmatter
```

**Expected**: `Sample project.md` raises no `V-05`. The template already carries `title`, `created`,
`type`, `tags` and `status`; only the values need editing, never the field set.

Then break it on purpose and confirm the linter notices:

```bash
sed -i '/^created:/d' "Projects/demo-project/Sample project.md"
"$VAULT_LINT" --check frontmatter   # expect exit 1, V-05
git checkout -- .                    # restore
```

---

## S3 — Search answers without a path (FR-010, FR-011, FR-013, SC-002, SC-003)

Ask the agent, in words, for something whose note title you do not know:

> What did I decide about the onboarding flow for the demo project?

**Expected**: the agent locates the note by content, quotes it, and names the note it used. It must not
ask for a path, and it must not answer from general knowledge.

Follow a link in reverse:

```bash
cd "$OBSIDIAN_VAULT_PATH"
git grep -l -i -E '\[\[Sample project([|#]|\]\])' -- '*.md'
```

**Expected**: every note that links *to* `Sample project` — plain, aliased or heading form — this is
what a backlink is, and it needs no index. A plain `[[Sample project]]` search would miss the other two
forms (FR-011).

Semantic search is part of this story (FR-010), not a later optional. With the local embeddings endpoint
unreachable, the same query must still return something and say that it degraded to literal:

```bash
"$VAULT_LINT" --check links   # the literal path must work with no index present
```

---

## S4 — The bare-repository topology synchronizes both ways (FR-014, FR-015, SC-012)

One-time setup, on the VPS:

```bash
ssh <vps> 'git init --bare /srv/git/obsidian-brain.git'
```

Desktop, once:

```bash
cd ~/obsidian-brain
git remote add origin ssh://<user>@<vps>/srv/git/obsidian-brain.git
git push -u origin master
```

VPS, once:

```bash
git clone /srv/git/obsidian-brain.git "$HOME/obsidian-brain"
export OBSIDIAN_VAULT_PATH="$HOME/obsidian-brain/vault"
```

Note that the clone is of the **whole repository**: the agent gets the vault *and* the tooling, which is
what lets it run `vault-lint`. `OBSIDIAN_VAULT_PATH` still points one level down.

Then prove the loop:

1. Desktop: edit a note under `vault/`, `git commit -am "docs: test"`, `git push`.
2. Ask the agent something that requires that note.
   **Expected**: it answers with the new content, because it pulled first.
3. Ask the agent to add a note.
   **Expected**: it commits, pushes, and `git log --oneline -1` on the desktop shows the commit after a
   `git pull`.

Confirm the hub has no working tree and no `origin`:

```bash
ssh <vps> 'ls /srv/git/obsidian-brain.git && \
  git --git-dir=/srv/git/obsidian-brain.git log --oneline -3 && \
  git --git-dir=/srv/git/obsidian-brain.git remote -v'
```

**Expected**: `HEAD`, `objects`, `refs`… but no `.md`; the log shows both sides' commits; `remote -v`
prints nothing.

---

## S5 — Failure is loud, never silent (FR-016, FR-029, SC-010)

```bash
cd "$HOME/obsidian-brain"
echo "scratch" > vault/untracked-note.md      # dirty the tree
```

Now ask the agent to capture something.

**Expected**: it refuses, explaining that the working tree has uncommitted changes. It must not stash,
discard, or commit someone else's file to get past the problem.

```bash
git clean -n && rm vault/untracked-note.md    # clean up, confirming nothing else is removed
```

Repeat with the vault path unset:

```bash
env -u OBSIDIAN_VAULT_PATH "$VAULT_LINT"
```

**Expected**: exit `2` and a message naming the missing variable — not a traceback. And confirm a broken
gate does not read as a clean vault:

```bash
"$VAULT_LINT" /nonexistent/path; echo "exit=$?"    # expect 3, not 0
```

---

## S6 — Deletion is recoverable and additive writes are not blocked (FR-018, FR-019, FR-026, SC-005)

Ask the agent to add a line to an existing note: **expected**, it does so without asking.

Ask the agent to delete a note: **expected**, it presents a plan and waits. After approval:

```bash
cd "$HOME/obsidian-brain"
git log --oneline -1                      # the deletion is a commit
git revert --no-edit HEAD                 # restores the note
ls vault/Projects/demo-project/           # the note is back
```

This is the whole safety model: the commit *is* the trash, and it never expires.

---

## S7 — Hygiene holds (FR-035…FR-038, SC-013)

Run from the repository root, because the history covers the whole repository, not just the vault:

```bash
cd "$HOME/obsidian-brain"
git ls-files | grep -E '(^|/)(\.trash|\.obsidian/cache|\.vault-index)/' && echo "FAIL: excluded artefact tracked" || echo "OK"
git ls-files | xargs grep -lE '(api[_-]?key|token|secret|password)\s*[:=]' 2>/dev/null || echo "OK: no credential-shaped values"
"$VAULT_LINT" --check hygiene
```

**Expected**: `OK` from the first two, exit `0` from the third.

And the rule that stops an exclusion from becoming a hiding place (FR-038):

```bash
"$VAULT_LINT" --check hygiene   # V-14 also reports notes under an excluded path
```

Prove the exclusion file is inherited by a fresh clone:

```bash
git clone "$HOME/obsidian-brain" /tmp/clone-check
cd /tmp/clone-check && git ls-files | grep -cE '\.obsidian/.*(workspace|data\.json)'
rm -rf /tmp/clone-check
```

**Expected**: `0` — the clone is protected without any local configuration.

---

## S8 — The skill activates on its own (FR-031, FR-032, SC-008)

In a fresh agent session, with no mention of the vault, skills or tools:

> Apunta que mañana reviso el presupuesto del demo project.

**Expected**: the skill loads, resolves the vault, creates or appends the note with compliant
frontmatter, lints, commits and pushes — without being told how.

Then an unrelated request, e.g. *"explain this Python traceback"*: **expected**, the skill does not
load.

---

## S9 — A concurrent edit is never overwritten (FR-022, SC-006)

The risk this proves: with native file tools there is no atomic write, so the only guard is a re-read
immediately before writing.

1. Ask the agent to add a paragraph to a note, and let it read the note.
2. Before it writes, change the same note from the desktop (or `echo "user edit" >> note.md`).
3. Let the agent continue.

**Expected**: it detects that the content changed since its read, aborts, and reports the conflict. It
must **not** write, and it must not resolve by keeping "its" version. A silent overwrite here loses the
user's edit permanently.

---

## S10 — A derived artefact does not mix clients (FR-027, FR-043)

```bash
cd "$OBSIDIAN_VAULT_PATH"
mkdir -p Resources/templates
printf -- '---\ntitle: Resumen de onboarding\ncreated: 2026-11-03\ntype: resource\ntags: [plantilla]\n---\n\nAprendido en [[Acme - Onboarding]] y aplicado en [[Globex - Onboarding]].\n' \
  > "Resources/templates/Resumen de onboarding.md"
"$VAULT_LINT" --check privacy
```

**Expected**: the `V-17` finding is **reported**, and the exit code is `0` — a warning alone never fails,
by design (`contracts/vault-lint-cli.md` §Severity policy). The rule detects; the human decides.

Confirm all three parts of that decision:

```bash
"$VAULT_LINT" --check privacy            # reports V-17, exit 0
"$VAULT_LINT" --check privacy --strict    # exit 1 — strict promotes it, for manual use only
"$VAULT_LINT" --changed-since HEAD        # the skill's gate: exit 0, V-17 never blocks
```

**Expected** for the third: exit `0`. The gate runs without `--strict`, so it enforces the `error` rules
and lets warnings inform the review. A segregation judgement must not hold a veto (FR-043), and for the
same reason a gate that promoted warnings would stop the agent from triaging an old `Inbox/` item.

And prove that a gate which runs nothing is not a green gate:

```bash
"$VAULT_LINT" --check privacy --exclude privacy; echo "exit=$?"   # expect 2, no_rules_to_run
```

Delete the test note afterwards with `git rm` and a commit — not with a plain `rm`, so the deletion stays
revertible (FR-026).

---

## What "done" looks like

| Scenario | Proves |
| --- | --- |
| S1 | The vault's map is closed and the tooling is outside it |
| S2 | Templates make compliance the default |
| S3 | Answers come from search, not from paths; semantic degrades gracefully |
| S4 | The two-way loop works and the hub is a pure repository |
| S5 | Failure modes are explicit, including a broken gate |
| S6 | Deletion is reversible, additive writes are frictionless |
| S7 | No secrets or transient state reach the history; exclusions hide nothing |
| S8 | The vault feels alive without being invoked by name |
| S9 | A concurrent edit is never silently lost |
| S10 | Client material does not cross scopes in derived artefacts — and the check informs without blocking |
