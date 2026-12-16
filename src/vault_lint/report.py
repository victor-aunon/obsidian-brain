"""Reporting surface for `vault-lint` (contracts/vault-lint-cli.md).

Exit codes, stated once:

| Code | Meaning |
| --- | --- |
| 0 | Rules ran and found no violations |
| 1 | Rules ran and found violations |
| 2 | Usage error (bad path, unknown rule, **empty effective rule set**) |
| 3 | Vault unreadable or not a version-controlled directory |

Exit 1 is a normal answer. Exit 2 is a broken gate and must never be read as a clean
vault; that is why an empty effective rule set is 2 and never 0.

The linter is read-only: `--fix` is deliberately absent, because every repair is a
content change that must be committed and reviewed like any other.
"""

import argparse
import json
import os
import subprocess
import sys
from typing import Any, Sequence, TextIO

from .frontmatter import FrontmatterError, parse_frontmatter
from .metadata import query_notes
from .rules import (
    FAMILIES,
    RULES,
    LintContext,
    UnknownRuleError,
    check_all,
    effective_rules,
    severity_of,
)

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_USAGE = 2
EXIT_UNREADABLE = 3


class _ArgumentParser(argparse.ArgumentParser):
    """argparse that exits with code 2 instead of argparse's default 2 — same code,
    but the message goes to stderr with our own wording."""

    def error(self, message: str):  # pragma: no cover - exercised via run_cli
        raise _UsageError(message)


class _UsageError(Exception):
    pass


def build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        prog='vault-lint',
        description='Validate an Obsidian P.A.R.A. vault against the note contract and '
                    'the V-01..V-19 rules. Read-only.',
    )
    parser.add_argument('path', nargs='?', default=None,
                        help='Vault root (the vault/ subdirectory). Defaults to $OBSIDIAN_VAULT_PATH.')
    parser.add_argument('--check', default=None,
                        help='Run only these rules or families (comma-separated).')
    parser.add_argument('--exclude', default=None,
                        help='Drop these rules or families from the run entirely.')
    parser.add_argument('--json', action='store_true', help='Machine-readable output.')
    parser.add_argument('--quiet', action='store_true', help='Emit nothing but the exit code.')
    parser.add_argument('--changed-since', default=None, metavar='REF',
                        help='Report only violations touching files changed since REF.')
    parser.add_argument('--strict', action='store_true',
                        help='Promote warnings to exit-code failures. Not used by the '
                             'skill\'s pre-commit gate.')
    return parser


def _split_csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [part.strip() for part in value.split(',') if part.strip()]


def _git(vault_root: str, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    """Run git with core.quotepath=false so UTF-8 paths (Spanish accents) are never octal-escaped."""
    return subprocess.run(
        ['git', '-c', 'core.quotepath=false', *args],
        cwd=vault_root, capture_output=True, text=True, timeout=timeout,
    )


def _is_version_controlled(vault_root: str) -> bool:
    try:
        proc = _git(vault_root, 'rev-parse', '--git-dir')
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def _repo_prefix(vault_root: str) -> str:
    """Path from the repository root to the vault, with a trailing slash ('' at root)."""
    try:
        proc = _git(vault_root, 'rev-parse', '--show-prefix')
    except (OSError, subprocess.SubprocessError):
        return ''
    if proc.returncode != 0:
        return ''
    prefix = proc.stdout.strip()
    return f'{prefix}/' if prefix and not prefix.endswith('/') else prefix


def _normalise_to_vault(paths: list[str], prefix: str) -> set[str]:
    """Turn repo-relative paths into vault-relative ones (violation paths)."""
    normalised = set()
    for path in paths:
        path = path.strip()
        if not path:
            continue
        if prefix and path.startswith(prefix):
            path = path[len(prefix):]
        normalised.add(path)
    return normalised


def _targets_of(content: str, rel: str) -> set[str]:
    """Titles, aliases and filename stem a note answered to (lowercased)."""
    targets: set[str] = set()
    try:
        frontmatter, _body = parse_frontmatter(content)
    except FrontmatterError:
        frontmatter = {}
    title = frontmatter.get('title')
    if isinstance(title, str) and title.strip():
        targets.add(title.strip().casefold())
    aliases = frontmatter.get('aliases')
    if isinstance(aliases, list):
        for alias in aliases:
            if isinstance(alias, str) and alias.strip():
                targets.add(alias.strip().casefold())
    stem = os.path.basename(rel)
    if stem.endswith('.md'):
        targets.add(stem[:-3].casefold())
    return targets


def _changed_state(vault_root: str, ref: str) -> tuple[set[str], set[str]]:
    """Return (changed vault-relative paths, targets removed or renamed since REF).

    Two details are required for the post-write gate to verify anything:

    * git reports paths relative to the repository root, while violations use paths
      relative to the vault root; a gate that compares `vault/Home.md` with
      `Home.md` matches nothing and reports a clean vault it never checked.
    * a note being created is untracked, so `git diff` does not list it at all;
      new files are part of the write and must be included.

    The second return value closes the transitive case: deleting or renaming a note
    breaks links in notes that were not touched, so their V-08 must not be filtered
    away just because their path did not change.

    Raises:
        _UsageError: when the reference cannot be resolved.
    """
    try:
        diff = _git(
            vault_root, 'diff', '--name-status', '--find-renames', ref, '--', '.',
            timeout=60,
        )
        untracked = _git(
            vault_root, 'ls-files', '--others', '--exclude-standard', '--full-name', '--', '.',
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise _UsageError(f'cannot compute --changed-since {ref}: {exc}') from exc
    if diff.returncode != 0:
        detail = (diff.stderr or diff.stdout).strip().splitlines()
        raise _UsageError(
            f'cannot resolve --changed-since {ref}: {detail[0] if detail else "git failed"}'
        )
    prefix = _repo_prefix(vault_root)
    paths: list[str] = []
    old_paths: list[str] = []
    for line in diff.stdout.splitlines():
        parts = line.split('\t')
        if len(parts) < 2:
            continue
        status, first = parts[0], parts[1]
        if status.startswith('D') or status.startswith('R'):
            old_paths.append(first)
        else:
            paths.append(first)
        if status.startswith('R') and len(parts) >= 3:
            paths.append(parts[2])
        elif status.startswith('M'):
            # A title/alias change inside a modified note can break untouched notes' links.
            old_paths.append(first)
    if untracked.returncode == 0:
        paths.extend(untracked.stdout.splitlines())
    changed = _normalise_to_vault(paths, prefix)

    removed: set[str] = set()
    for old in old_paths:
        rel = old[len(prefix):] if prefix and old.startswith(prefix) else old
        if not rel.endswith('.md'):
            # A deleted/renamed attachment breaks markdown links in untouched notes.
            removed.add(rel.casefold())
            removed.add(os.path.basename(rel).casefold())
            continue
        try:
            show = _git(vault_root, 'show', f'{ref}:{old}')
        except (OSError, subprocess.SubprocessError):
            continue
        if show.returncode == 0:
            removed |= _targets_of(show.stdout, rel)
    return changed, removed


def run_cli(argv: Sequence[str],
            env: dict[str, str] | None = None,
            stdout: TextIO | None = None,
            stderr: TextIO | None = None) -> int:
    """Run the CLI and return an exit code. Never raises for expected failures."""
    env = os.environ if env is None else env
    out = stdout or sys.stdout
    err = stderr or sys.stderr

    argv = list(argv)
    if argv and argv[0] == 'list':
        return _run_list(argv[1:], env, out, err)

    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except _UsageError as exc:
        err.write(f'vault-lint: usage error: {exc}\n')
        return EXIT_USAGE

    vault = args.path or env.get('OBSIDIAN_VAULT_PATH')

    if not args.path and not vault:
        err.write(
            'vault-lint: OBSIDIAN_VAULT_PATH is not set and no PATH was given.\n'
            '  The vault is the repository subdirectory: export OBSIDIAN_VAULT_PATH="<repo>/vault"\n'
        )
        return EXIT_USAGE

    vault = os.path.abspath(vault)
    if not os.path.isdir(vault):
        err.write(
            f'vault-lint: vault path is not a directory: {vault}\n'
            '  If this is a fresh machine, clone the repository and point the variable at <repo>/vault.\n'
        )
        return EXIT_UNREADABLE

    if not _is_version_controlled(vault):
        err.write(
            f'vault-lint: not a version-controlled directory: {vault}\n'
            '  The vault must be a git working tree (FR-007, FR-014). Nothing was linted.\n'
        )
        return EXIT_UNREADABLE

    only = _split_csv(args.check)
    exclude = _split_csv(args.exclude)

    try:
        rules = effective_rules(only, exclude)
    except UnknownRuleError as exc:
        err.write(f'vault-lint: usage error: {exc}\n')
        err.write(_rule_help())
        return EXIT_USAGE

    if not rules:
        return _report_empty_rules(vault, args, out, err)

    changed: set[str] | None = None
    removed_targets: set[str] = set()
    affected_notes: set[str] = set()
    if args.changed_since:
        try:
            changed, removed_targets = _changed_state(vault, args.changed_since)
        except _UsageError as exc:
            err.write(f'vault-lint: usage error: {exc}\n')
            return EXIT_USAGE

    try:
        ctx = LintContext.load(vault)
    except OSError as exc:
        err.write(f'vault-lint: cannot read the vault: {exc}\n')
        return EXIT_UNREADABLE

    for target in removed_targets:
        affected_notes.update(ctx.resolver.find_backlinks(target))

    try:
        violations = check_all(
            ctx, only=only, exclude=exclude, changed_paths=changed,
            removed_targets=removed_targets, affected_notes=affected_notes,
        )
    except UnknownRuleError:
        return _report_empty_rules(vault, args, out, err)
    except OSError as exc:
        err.write(f'vault-lint: cannot read the vault: {exc}\n')
        return EXIT_UNREADABLE

    errors = [v for v in violations if v.severity == 'error']
    warnings = [v for v in violations if v.severity == 'warning']
    failing = bool(errors) or (args.strict and bool(warnings))

    if args.json:
        payload = {
            'vault': vault,
            'rules': rules,
            'effectiveRules': rules,
            'violations': [v.as_dict() for v in violations],
            'summary': {
                'files': len(ctx.all_files),
                'errors': len(errors),
                'warnings': len(warnings),
            },
        }
        if args.changed_since:
            payload['changedSince'] = args.changed_since
        out.write(json.dumps(payload, indent=2, ensure_ascii=False) + '\n')
    elif not args.quiet:
        for violation in violations:
            out.write(str(violation) + '\n')
        if violations:
            out.write(
                f'\n{len(errors)} error(s), {len(warnings)} warning(s) '
                f'across {len(ctx.all_files)} file(s)\n'
            )

    return EXIT_VIOLATIONS if failing else EXIT_OK


def _report_empty_rules(vault: str, args, out: TextIO, err: TextIO) -> int:
    """An empty effective rule set is exit 2, never 0 (a gate that runs nothing
    must not look green)."""
    message = (
        'no_rules_to_run: --check and --exclude left nothing to run. '
        'A gate that executes nothing cannot report a clean vault.'
    )
    if args.json:
        out.write(json.dumps({
            'vault': vault,
            'rules': [],
            'effectiveRules': [],
            'violations': [],
            'error': 'no_rules_to_run',
            'message': message,
            'summary': {'files': 0, 'errors': 0, 'warnings': 0},
        }, indent=2, ensure_ascii=False) + '\n')
    elif not args.quiet:
        err.write(f'vault-lint: {message}\n')
    return EXIT_USAGE


def build_list_parser() -> argparse.ArgumentParser:
    """Parser for the metadata query subcommand (`vault-lint list`).

    Separate from the lint parser on purpose: `list` answers a question, it does not
    run a gate. It therefore has no `--strict`, no `--changed-since` and no exit code
    1 — an empty result is a valid answer, not a failure.
    """
    parser = _ArgumentParser(
        prog='vault-lint list',
        description='List notes matching metadata filters and count the matches. '
                    'Read-only; does not run the lint rules.',
    )
    parser.add_argument('path', nargs='?', default=None,
                        help='Vault root. Defaults to $OBSIDIAN_VAULT_PATH.')
    parser.add_argument('--type', default=None,
                        help='Filter by type (comma-separated): project, area, resource, '
                             'archive, daily, moc.')
    parser.add_argument('--status', default=None,
                        help='Filter by status (comma-separated): draft, active, dormant, done, archived.')
    parser.add_argument('--tag', default=None,
                        help='Filter by tag (comma-separated); a note matches when it carries any.')
    parser.add_argument('--client', default=None,
                        help='Filter by client slug (comma-separated).')
    parser.add_argument('--json', action='store_true', help='Machine-readable output.')
    return parser


def _render_list_text(payload: dict[str, Any]) -> str:
    lines = []
    for note in payload['notes']:
        bits = [f"type={note['type'] or '-'}"]
        if note['status']:
            bits.append(f"status={note['status']}")
        if note['client']:
            bits.append(f"client={note['client']}")
        if note['privacy']:
            bits.append(f"privacy={note['privacy']}")
        lines.append(f"{note['path']}: {note['title']} ({', '.join(bits)})")
    aggregates = payload['aggregates']
    lines.append('')
    lines.append(f"{payload['count']} note(s)")
    for dimension in ('byType', 'byStatus', 'byTag', 'byClient'):
        counts = aggregates.get(dimension) or {}
        if counts:
            rendered = ', '.join(f'{key}={value}' for key, value in counts.items())
            lines.append(f'{dimension[2:].lower()}: {rendered}')
    return '\n'.join(lines) + '\n'


def _run_list(argv: Sequence[str],
              env: dict[str, str],
              stdout: TextIO,
              stderr: TextIO) -> int:
    """Run `vault-lint list`. Never raises for expected failures."""
    parser = build_list_parser()
    try:
        args = parser.parse_args(list(argv))
    except _UsageError as exc:
        stderr.write(f'vault-lint list: usage error: {exc}\n')
        return EXIT_USAGE

    vault = args.path or env.get('OBSIDIAN_VAULT_PATH')
    if not args.path and not vault:
        stderr.write(
            'vault-lint list: OBSIDIAN_VAULT_PATH is not set and no PATH was given.\n'
            '  The vault is the repository subdirectory: export OBSIDIAN_VAULT_PATH="<repo>/vault"\n'
        )
        return EXIT_USAGE

    vault = os.path.abspath(vault)
    if not os.path.isdir(vault):
        stderr.write(
            f'vault-lint list: vault path is not a directory: {vault}\n'
            '  If this is a fresh machine, clone the repository and point the variable at <repo>/vault.\n'
        )
        return EXIT_UNREADABLE

    try:
        ctx = LintContext.load(vault)
    except OSError as exc:
        stderr.write(f'vault-lint list: cannot read the vault: {exc}\n')
        return EXIT_UNREADABLE

    payload = query_notes(
        ctx,
        note_type=args.type,
        status=args.status,
        tag=args.tag,
        client=args.client,
    )

    if args.json:
        stdout.write(json.dumps(payload, indent=2, ensure_ascii=False) + '\n')
    else:
        stdout.write(_render_list_text(payload))
    return EXIT_OK


def _rule_help() -> str:
    families = ', '.join(sorted(FAMILIES))
    return (
        f'  rules: {", ".join(sorted(RULES))}\n'
        f'  families: {families}\n'
    )


def main(argv: Sequence[str] | None = None) -> int:
    return run_cli(sys.argv[1:] if argv is None else argv)


if __name__ == '__main__':
    sys.exit(main())