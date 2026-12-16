#!/usr/bin/env python3
"""T015 — performance check: 5,000 synthetic notes.

Not part of the unittest suite (it writes thousands of files and commits them).
Run it by hand:

    python tests/perf_check.py [--notes 5000] [--keep]

Exit code 0 means both budgets held:
    full lint            < 10 s
    --changed-since HEAD <  1 s

Budgets come from plan.md (Performance Goals) and contracts/vault-lint-cli.md.

Platform note (measured 2026-11-03): because the linter must open every note once,
the measurement follows the filesystem, not the algorithm. On Linux (WSL Ubuntu,
native /tmp) 5,000 notes lint in 0.30 s. On the Windows desktop the same run takes
~17 s, all of it inside `open()` — Defender scans each file — which is why the
budget is stated for the target platform (a small Linux VPS) and not for this
development machine.
"""

import argparse
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))

from vault_lint.report import run_cli  # noqa: E402

FULL_LINT_BUDGET_S = 10.0
CHANGED_SINCE_BUDGET_S = 1.0

TEMPLATES = {
    'daily': ('daily', 'status: active', '[]'),
    'project': ('project', 'status: active', '[demo]'),
    'area': ('area', '', '[demo]'),
    'resource': ('resource', '', '[demo]'),
    'moc': ('moc', '', '[demo]'),
}


def note(title, note_type, extra, tags, body):
    lines = ['---', f'title: {title}', f'created: {date.today().isoformat()}',
             f'type: {note_type}', f'tags: {tags}']
    if extra:
        lines.append(extra)
    lines.extend(['---', '', f'# {title}', '', body, ''])
    return '\n'.join(lines)


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(content)


def generate(vault, count):
    for d in ('Projects', 'Areas', 'Resources', 'Archive',
              'Inbox', 'Daily', 'Attachments', 'Templates'):
        os.makedirs(os.path.join(vault, d), exist_ok=True)

    write(os.path.join(vault, 'Home.md'), note(
        'Home', 'moc', '', '[indice]',
        '[Projects](obsidian://search?query=path%3AProjects) [Areas](obsidian://search?query=path%3AAreas) [Resources](obsidian://search?query=path%3AResources) [Archive](obsidian://search?query=path%3AArchive)\n\n[[Note 00000]]'))

    for name, (typ, extra, tags) in TEMPLATES.items():
        write(os.path.join(vault, 'Templates', f'{name}.md'),
              note('{{title}}', typ, extra, tags, '[[Home]]'))

    # 5,000 notes spread over Resources/ (the bulk), Areas/ and Projects/
    for i in range(count):
        title = f'Note {i:05d}'
        bucket = i % 10
        if bucket == 0:
            rel = f'Areas/topic-{i % 20}/{title}.md'
        elif bucket == 1:
            rel = f'Projects/project-{i % 20}/{title}.md'
        else:
            rel = f'Resources/topic-{i % 50}/{title}.md'
        if bucket == 0:
            typ, extra = 'area', ''
        elif bucket == 1:
            typ, extra = 'project', 'status: active'
        else:
            typ, extra = 'resource', ''
        body = f'[[Home]]\n\nRelated: [[Note {(i + 1) % count:05d}]]'
        if bucket == 1:
            body += '\n\n## Next action\n\n- Keep moving'
        write(os.path.join(vault, rel), note(title, typ, extra, '[synthetic]', body))


def git(root, *args):
    return subprocess.run(['git', *args], cwd=root, capture_output=True,
                          text=True, check=True)


def timed_run(argv, env):
    out, err = io.StringIO(), io.StringIO()
    started = time.perf_counter()
    code = run_cli(argv, env=env, stdout=out, stderr=err)
    elapsed = time.perf_counter() - started
    return code, elapsed, out.getvalue(), err.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--notes', type=int, default=5000)
    parser.add_argument('--keep', action='store_true')
    args = parser.parse_args()

    root = tempfile.mkdtemp(prefix='vault-perf-')
    vault = os.path.join(root, 'vault')
    try:
        print(f'generating {args.notes} notes in {vault} …')
        generate(vault, args.notes)
        git(root, 'init', '-q')
        git(root, 'add', '-A')
        git(root, '-c', 'user.email=t@t', '-c', 'user.name=T',
            'commit', '-q', '-m', 'perf fixture')

        env = dict(os.environ, OBSIDIAN_VAULT_PATH=vault)

        code, full_s, out, err = timed_run([], env)
        errors = out.count('V-')
        print(f'full lint           : {full_s:6.2f} s  (exit {code}, {errors} finding(s))')

        # Touch one existing note so --changed-since has a non-empty diff, then measure
        # the gate. Append-only, so the note stays valid and the run stays clean.
        touched = os.path.join(vault, f'Resources/topic-{5 % 50}/Note 00005.md')
        with open(touched, 'a', encoding='utf-8', newline='\n') as f:
            f.write('\nAppended during the performance check.\n')
        code_cs, changed_s, out_cs, err_cs = timed_run(
            ['--changed-since', 'HEAD', '--quiet'], env)
        print(f'--changed-since HEAD: {changed_s:6.2f} s  (exit {code_cs})')

        ok = full_s < FULL_LINT_BUDGET_S and changed_s < CHANGED_SINCE_BUDGET_S
        print(f'budgets: full < {FULL_LINT_BUDGET_S:.0f}s, '
              f'changed-since < {CHANGED_SINCE_BUDGET_S:.0f}s -> '
              f'{"PASS" if ok else "FAIL"}')
        if err.strip():
            print('stderr from full run:', err.strip()[:500], file=sys.stderr)
        return 0 if ok else 1
    finally:
        if args.keep:
            print(f'kept: {root}')
        else:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())