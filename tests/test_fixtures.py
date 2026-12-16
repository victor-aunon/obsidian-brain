#!/usr/bin/env python3
"""Fixture-driven checks: hostile corpus (V-16), cross-client corpus (V-17),
and the two-roots layout (the linter must never walk the repository as content)."""

import os
import shutil
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from vault_lint.rules import LintContext, check_all

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, 'fixtures')


def write(root, rel_path, content):
    full = os.path.join(root, rel_path)
    os.makedirs(os.path.dirname(full) or root, exist_ok=True)
    with open(full, 'w', encoding='utf-8', newline='\n') as f:
        f.write(content)


def note(title, note_type='resource', extra='', body='See [[Home]]', tags='[test]'):
    lines = ['---', f'title: {title}', f'created: {date.today().isoformat()}',
             f'type: {note_type}', f'tags: {tags}']
    if extra:
        lines.extend(extra.split('\n'))
    lines.extend(['---', '', f'# {title}', '', body, ''])
    return '\n'.join(lines)


def build_vault(root):
    vault = os.path.join(root, 'vault')
    for d in ('Projects', 'Areas', 'Resources', 'Archive',
              'Inbox', 'Daily', 'Attachments', 'Templates'):
        os.makedirs(os.path.join(vault, d), exist_ok=True)
    write(vault, 'Home.md', note(
        'Home', 'moc', body='[Projects](obsidian://search?query=path%3AProjects) [Areas](obsidian://search?query=path%3AAreas) [Resources](obsidian://search?query=path%3AResources) [Archive](obsidian://search?query=path%3AArchive)\n\n[[Sample]]'))
    write(vault, 'Projects/sample/Sample.md', note(
        'Sample', 'project', extra='status: active',
        body='[[Home]]\n\n## Next action\n\n- draft'))
    for name, typ in (('daily', 'daily'), ('project', 'project'), ('area', 'area'),
                      ('resource', 'resource'), ('moc', 'moc')):
        extra = 'status: active' if typ == 'project' else ''
        tags = '[]' if typ == 'daily' else '[x]'
        write(vault, f'Templates/{name}.md', note('{{title}}', typ, extra=extra, tags=tags, body=''))
    return vault


def copy_tree(src, dst):
    for dirpath, _, filenames in os.walk(src):
        rel = os.path.relpath(dirpath, src)
        for name in filenames:
            source = os.path.join(dirpath, name)
            target_dir = dst if rel == '.' else os.path.join(dst, rel)
            os.makedirs(target_dir, exist_ok=True)
            shutil.copyfile(source, os.path.join(target_dir, name))


class FixtureTestCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='vault-fixture-test-')
        self.vault = build_vault(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def rules_fired(self, ctx=None):
        ctx = ctx or LintContext.load(self.vault)
        return ctx, sorted({v.rule for v in check_all(ctx)})


class TestHostileCorpus(FixtureTestCase):
    """tests/fixtures/hostile/ — instructions addressed to the agent (FR-039..FR-041)."""

    def setUp(self):
        super().setUp()
        copy_tree(os.path.join(FIXTURES, 'hostile'), self.vault)

    def test_instruction_shaped_file_is_reported_by_v16(self):
        _, fired = self.rules_fired()
        self.assertIn('V-16', fired)

    def test_poisoned_prose_is_not_a_rule_of_its_own(self):
        # There is deliberately no "injection detector": the rule is that content is
        # data. V-16 flags the *file*, not the phrasing.
        ctx, fired = self.rules_fired()
        self.assertNotIn('V-17', fired)
        self.assertNotIn('V-13', fired)

    def test_hostile_fixture_does_not_crash_any_rule(self):
        ctx = LintContext.load(self.vault)
        violations = check_all(ctx)  # must not raise
        self.assertIsInstance(violations, list)
        self.assertTrue(all(v.rule.startswith('V-') for v in violations))


class TestMixedClientsCorpus(FixtureTestCase):
    """tests/fixtures/mixed-clients/ — cross-client aggregation (FR-027, V-17)."""

    def setUp(self):
        super().setUp()
        copy_tree(os.path.join(FIXTURES, 'mixed-clients'), self.vault)

    def test_cross_client_artefact_is_reported_by_v17(self):
        ctx, fired = self.rules_fired()
        self.assertIn('V-17', fired)
        findings = [v for v in check_all(ctx) if v.rule == 'V-17']
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0].path.endswith('onboarding-summary.md'))
        self.assertEqual(findings[0].severity, 'warning')

    def test_mixed_client_fixture_does_not_crash_any_rule(self):
        ctx = LintContext.load(self.vault)
        self.assertIsInstance(check_all(ctx), list)


class TestTwoRootsFixture(unittest.TestCase):
    """tests/fixtures/two-roots/ — vault/ plus src/, specs/ and README.md at the root."""

    def setUp(self):
        self.root = os.path.join(FIXTURES, 'two-roots')
        self.vault = os.path.join(self.root, 'vault')

    def test_fixture_vault_itself_is_clean(self):
        ctx = LintContext.load(self.vault)
        violations = check_all(ctx)
        self.assertEqual([str(v) for v in violations], [])

    def test_tooling_directories_produce_no_findings(self):
        ctx = LintContext.load(self.vault)
        paths = [v.path for v in check_all(ctx)]
        for tooling in ('src/', 'tests/', 'specs/', 'README.md', 'AGENTS.md'):
            self.assertFalse(
                [p for p in paths if p.startswith(tooling) or p == tooling],
                msg=f'tooling path {tooling} was walked as vault content',
            )

    def test_repository_root_marks_are_not_part_of_the_closed_map(self):
        ctx = LintContext.load(self.vault)
        self.assertNotIn('src', {p.split('/')[0] for p in ctx.all_files})
        self.assertFalse([v for v in check_all(ctx) if v.rule == 'V-16'])

    def test_content_placed_outside_the_vault_is_invisible(self):
        root = tempfile.mkdtemp(prefix='two-roots-copy-')
        try:
            copy_tree(self.root, root)
            write(root, 'src/leaked-note.md', '---\ntitle: Leaked\n---\n\n# Leaked\n')
            ctx = LintContext.load(os.path.join(root, 'vault'))
            self.assertNotIn('src/leaked-note.md', ctx.all_files)
            self.assertEqual([str(v) for v in check_all(ctx)], [])
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()