#!/usr/bin/env python3
"""Tests for the CLI surface: output forms, exit codes, --strict, empty rule sets."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from vault_lint.report import run_cli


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


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='vault-cli-test-')
        self.vault = os.path.join(self.root, 'vault')
        for d in ('Projects', 'Areas', 'Resources', 'Archive',
                  'Inbox', 'Daily', 'Attachments', 'Templates'):
            os.makedirs(os.path.join(self.vault, d), exist_ok=True)
        write(self.vault, 'Home.md', note(
            'Home', 'moc',
            body='[Projects](obsidian://search?query=path%3AProjects) [Areas](obsidian://search?query=path%3AAreas) [Resources](obsidian://search?query=path%3AResources) [Archive](obsidian://search?query=path%3AArchive)\n\n[[Sample]]'))
        write(self.vault, 'Projects/sample/Sample.md', note(
            'Sample', 'project', extra='status: active',
            body='[[Home]]\n\n## Next action\n\n- draft'))
        for t, typ in (('daily', 'daily'), ('project', 'project'),
                       ('area', 'area'), ('resource', 'resource'), ('moc', 'moc')):
            extra = 'status: active' if typ == 'project' else ''
            tags = '[]' if typ == 'daily' else '[x]'
            write(self.vault, f'Templates/{t}.md',
                  note('{{title}}', typ, extra=extra, tags=tags, body=''))
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'add', '-A'], cwd=self.root, check=True)
        subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=T',
                        'commit', '-q', '-m', 'init'], cwd=self.root, check=True)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def run_cli(self, *args, env_path='unset'):
        out, err = io.StringIO(), io.StringIO()
        env = dict(os.environ)
        if env_path == 'unset':
            env.pop('OBSIDIAN_VAULT_PATH', None)
        else:
            env['OBSIDIAN_VAULT_PATH'] = env_path
        code = run_cli(list(args), env=env, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def stage(self):
        subprocess.run(['git', 'add', '-A'], cwd=self.root, check=True)
        subprocess.run(['git', '-c', 'user.email=t@t', '-c', 'user.name=T',
                        'commit', '-q', '-m', 'stage'], cwd=self.root, check=True)


class TestExitCodes(CliTestCase):
    def test_clean_vault_exits_zero(self):
        code, out, err = self.run_cli(self.vault)
        self.assertEqual(code, 0, msg=out + err)

    def test_error_severity_exits_one(self):
        write(self.vault, 'Scratch/x.md', note('X'))
        code, out, _ = self.run_cli(self.vault, '--check', 'structure')
        self.assertEqual(code, 1)
        self.assertIn('V-01', out)

    def test_missing_variable_exits_two(self):
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn('OBSIDIAN_VAULT_PATH', err)

    def test_nonexistent_path_exits_three(self):
        code, _, err = self.run_cli('/nonexistent/path/xyz')
        self.assertEqual(code, 3)
        self.assertNotIn('Traceback', err)

    def test_not_a_version_controlled_directory_exits_three(self):
        outside = tempfile.mkdtemp(prefix='not-a-repo-')
        try:
            os.makedirs(os.path.join(outside, 'Projects'))
            code, _, err = self.run_cli(outside)
            self.assertEqual(code, 3)
            self.assertIn('version', err.lower())
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_unknown_rule_exits_two(self):
        code, _, err = self.run_cli(self.vault, '--check', 'V-99')
        self.assertEqual(code, 2)
        self.assertIn('unknown', err.lower())

    def test_empty_effective_rule_set_exits_two_with_no_rules_to_run(self):
        code, out, err = self.run_cli(
            self.vault, '--check', 'privacy', '--exclude', 'privacy', '--json')
        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertEqual(payload['effectiveRules'], [])
        self.assertEqual(payload['error'], 'no_rules_to_run')


class TestOutput(CliTestCase):
    def test_human_format_is_path_line_rule_message(self):
        write(self.vault, 'Resources/x.md', note('X', body='no links'))
        code, out, _ = self.run_cli(self.vault, '--check', 'links')
        self.assertEqual(code, 1)
        line = out.strip().splitlines()[0]
        match = re.match(r'^(.+\.md):(\d+): (V-\d\d): (.+)$', line)
        self.assertIsNotNone(match, msg=line)
        self.assertEqual(match.group(2), '1')
        self.assertTrue(match.group(4))

    def test_json_shape(self):
        write(self.vault, 'Resources/x.md', note('X', body='no links'))
        code, out, _ = self.run_cli(self.vault, '--check', 'links', '--json')
        payload = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(payload['vault'], os.path.abspath(self.vault))
        self.assertIn('rules', payload)
        self.assertIn('effectiveRules', payload)
        self.assertTrue(payload['violations'])
        violation = payload['violations'][0]
        for key in ('rule', 'path', 'line', 'severity', 'message'):
            self.assertIn(key, violation)
        self.assertIn('files', payload['summary'])
        self.assertIn('errors', payload['summary'])
        self.assertIn('warnings', payload['summary'])

    def test_quiet_emits_nothing(self):
        write(self.vault, 'Resources/x.md', note('X', body='no links'))
        code, out, err = self.run_cli(self.vault, '--quiet')
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertEqual(err, '')

    def test_violations_are_sorted_by_path_then_rule(self):
        write(self.vault, 'Resources/b.md', note('B', body='no links'))
        write(self.vault, 'Resources/a.md', note('A', body='no links'))
        _, out, _ = self.run_cli(self.vault, '--check', 'links')
        paths = [m.group(1) for m in
                 (re.match(r'^(.+\.md):(\d+): (V-\d\d): ', line)
                  for line in out.strip().splitlines()) if m]
        self.assertTrue(paths)
        self.assertEqual(paths, sorted(paths))


class TestStrictAndWarnings(CliTestCase):
    def test_warning_alone_does_not_fail(self):
        write(self.vault, 'Projects/AGENTS.md', '# rules\n')
        code, out, _ = self.run_cli(self.vault, '--check', 'hygiene')
        self.assertEqual(code, 0)
        self.assertIn('V-16', out)

    def test_strict_promotes_warning_to_failure(self):
        write(self.vault, 'Projects/AGENTS.md', '# rules\n')
        code, _, _ = self.run_cli(self.vault, '--check', 'hygiene', '--strict')
        self.assertEqual(code, 1)

    def test_gate_without_strict_lets_inbox_triage_through(self):
        old = '2020-01-01'
        write(self.vault, 'Inbox/old.md', note('Old', body='[[Home]]').replace(
            date.today().isoformat(), old))
        self.stage()
        code, out, _ = self.run_cli(self.vault, '--changed-since', 'HEAD~1')
        self.assertEqual(code, 0, msg=out)


class TestChangedSince(CliTestCase):
    """T056: the post-write gate must actually verify the write.

    A newly created note is untracked, and git reports paths relative to the
    repository root. Both details made the gate a no-op that returned exit 0.
    """

    def test_new_untracked_note_is_gated(self):
        write(self.vault, 'Resources/new.md', note('New', body='No links here.'))
        code, out, _ = self.run_cli(self.vault, '--changed-since', 'HEAD')
        self.assertEqual(code, 1, msg=out)
        self.assertIn('Resources/new.md', out)

    def test_new_untracked_spanish_accented_note_is_gated(self):
        write(self.vault, 'Inbox/Compra cámara.md',
              note('Compra cámara', body='Sin enlaces salientes.'))
        code, out, _ = self.run_cli(self.vault, '--changed-since', 'HEAD')
        self.assertEqual(code, 1, msg=out)
        self.assertIn('Inbox/Compra cámara.md', out)

    def test_adding_first_note_surfaces_stale_gitkeep_in_changed_since(self):
        write(self.vault, 'Inbox/.gitkeep', '')
        self.stage()
        write(self.vault, 'Inbox/New idea.md', note('New idea', body='[[Home]]'))
        code, out, _ = self.run_cli(self.vault, '--changed-since', 'HEAD')
        self.assertEqual(code, 1, msg=out)
        self.assertIn('Inbox/.gitkeep', out)
        self.assertIn('V-14', out)

    def test_modified_tracked_note_is_gated(self):
        write(self.vault, 'Home.md', note('Home', 'moc', body='[[Nope]]'))
        code, out, _ = self.run_cli(self.vault, '--changed-since', 'HEAD')
        self.assertEqual(code, 1, msg=out)
        self.assertIn('Home.md', out)

    def test_untouched_violation_is_out_of_scope(self):
        write(self.vault, 'Resources/old.md', note('Old', body='No links here.'))
        self.stage()
        code, out, _ = self.run_cli(self.vault, '--changed-since', 'HEAD')
        self.assertEqual(code, 0, msg=out)

    def test_clean_tree_exits_zero(self):
        code, out, _ = self.run_cli(self.vault, '--changed-since', 'HEAD')
        self.assertEqual(code, 0, msg=out)

    def git(self, *args):
        subprocess.run(['git', *args], cwd=self.root, check=True,
                       capture_output=True)

    def test_deleting_a_linked_note_fails_the_gate(self):
        self.git('rm', '-q', 'vault/Projects/sample/Sample.md')
        code, out, _ = self.run_cli(
            self.vault, '--changed-since', 'HEAD', '--check', 'links')
        self.assertEqual(code, 1, msg=out)
        self.assertIn('Home.md', out)

    def test_renaming_a_linked_note_fails_the_gate(self):
        self.git('mv', 'vault/Projects/sample/Sample.md',
                 'vault/Projects/sample/Renamed.md')
        path = os.path.join(self.vault, 'Projects/sample/Renamed.md')
        with open(path, 'r', encoding='utf-8') as handle:
            content = handle.read()
        content = content.replace('title: Sample', 'title: Renamed')
        content = content.replace('# Sample', '# Renamed')
        with open(path, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(content)
        code, out, _ = self.run_cli(
            self.vault, '--changed-since', 'HEAD', '--check', 'links')
        self.assertEqual(code, 1, msg=out)
        self.assertIn('Home.md', out)

    def test_deleting_a_linked_attachment_fails_the_gate(self):
        write(self.vault, 'Attachments/doc.pdf', 'x')
        write(self.vault, 'Resources/with-doc.md', note(
            'With doc', body='[doc](Attachments/doc.pdf)\n\n[[Home]]'))
        self.stage()
        self.git('rm', '-q', 'vault/Attachments/doc.pdf')
        code, out, _ = self.run_cli(
            self.vault, '--changed-since', 'HEAD', '--check', 'links')
        self.assertEqual(code, 1, msg=out)
        self.assertIn('Resources/with-doc.md', out)

    def test_deleting_an_unlinked_note_passes(self):
        write(self.vault, 'Projects/extra/Extra.md', note(
            'Extra', 'project', extra='status: active',
            body='[[Home]]\n\n## Next action\n\n- x'))
        self.stage()
        self.git('rm', '-q', 'vault/Projects/extra/Extra.md')
        code, out, _ = self.run_cli(
            self.vault, '--changed-since', 'HEAD', '--check', 'links')
        self.assertEqual(code, 0, msg=out)

    def test_pre_existing_broken_link_stays_out_of_scope(self):
        with open(os.path.join(self.vault, 'Home.md'), 'a',
                  encoding='utf-8', newline='\n') as handle:
            handle.write('\n[[Nope]]\n')
        self.stage()
        write(self.vault, 'Resources/new.md', note('New', body='[[Home]]'))
        code, out, _ = self.run_cli(
            self.vault, '--changed-since', 'HEAD', '--check', 'links')
        self.assertEqual(code, 0, msg=out)

    def test_body_only_edit_does_not_surface_a_pre_existing_broken_link(self):
        # T074: Home links Sample and carries a pre-existing broken link. Editing
        # Sample's body makes Home an affected note, but its old broken link is not
        # a new violation and must not block the gate.
        with open(os.path.join(self.vault, 'Home.md'), 'a',
                  encoding='utf-8', newline='\n') as handle:
            handle.write('\n[[Nope]]\n')
        self.stage()
        with open(os.path.join(self.vault, 'Projects/sample/Sample.md'), 'a',
                  encoding='utf-8', newline='\n') as handle:
            handle.write('\nUnrelated body edit.\n')
        code, out, _ = self.run_cli(
            self.vault, '--changed-since', 'HEAD', '--check', 'links')
        self.assertEqual(code, 0, msg=out)

    def test_changed_since_bad_ref_exits_two(self):
        code, _, err = self.run_cli(self.vault, '--changed-since', 'no-such-ref')
        self.assertEqual(code, 2)
        self.assertIn('no-such-ref', err)


class TestListCommand(CliTestCase):
    """FR-012: metadata filtering and aggregation without a database."""

    def setUp(self):
        super().setUp()
        write(self.vault, 'Projects/acme/Acme onboarding.md', note(
            'Acme onboarding', 'project', extra='status: active\nclient: acme\ntags: [cliente, onboarding]',
            body='[[Home]]\n\n## Next action\n\n- send flow'))
        write(self.vault, 'Projects/globex/Globex onboarding.md', note(
            'Globex onboarding', 'project', extra='status: dormant\nclient: globex\ntags: [cliente, onboarding]',
            body='[[Home]]'))
        write(self.vault, 'Resources/pricing.md', note(
            'Pricing', 'resource', extra='client: acme\ntags: [reference]',
            body='[[Home]]'))
        write(self.vault, 'Resources/sensitive.md', note(
            'Sensitive', 'resource', extra='privacy: sensitive\ntags: [secret]',
            body='[[Home]]'))
        self.stage()

    def test_lists_every_note_by_default(self):
        code, out, err = self.run_cli('list', self.vault)
        self.assertEqual(code, 0, msg=out + err)
        self.assertIn('Acme onboarding', out)
        self.assertIn('Globex onboarding', out)
        self.assertIn('Pricing', out)
        self.assertIn('note(s)', out)

    def test_filters_by_type_and_status(self):
        code, out, _ = self.run_cli('list', self.vault, '--type', 'project', '--status', 'active')
        self.assertEqual(code, 0)
        self.assertIn('Acme onboarding', out)
        self.assertNotIn('Globex onboarding', out)
        self.assertNotIn('Pricing', out)

    def test_filters_by_client_and_aggregates(self):
        code, out, _ = self.run_cli('list', self.vault, '--client', 'acme', '--json')
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload['count'], 2)
        self.assertEqual(payload['aggregates']['byClient'], {'acme': 2})
        self.assertEqual(payload['aggregates']['byType'], {'project': 1, 'resource': 1})

    def test_filters_by_tag(self):
        code, out, _ = self.run_cli('list', self.vault, '--tag', 'onboarding', '--json')
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload['count'], 2)
        self.assertEqual(payload['aggregates']['byTag']['onboarding'], 2)

    def test_json_exposes_privacy_so_sensitive_notes_can_be_skipped(self):
        code, out, _ = self.run_cli('list', self.vault, '--tag', 'secret', '--json')
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload['notes'][0]['privacy'], 'sensitive')

    def test_empty_result_is_a_valid_answer(self):
        code, out, _ = self.run_cli('list', self.vault, '--client', 'nobody')
        self.assertEqual(code, 0)
        self.assertIn('0 note(s)', out)

    def test_bad_vault_path_exits_three(self):
        code, _, err = self.run_cli('list', os.path.join(self.root, 'missing'))
        self.assertEqual(code, 3)
        self.assertIn('not a directory', err)

    def test_list_does_not_run_lint_rules(self):
        # A note that would fail V-08 must still be listable: `list` answers a
        # question, it does not run a gate.
        write(self.vault, 'Resources/broken.md', note(
            'Broken', body='[[Nope]]'))
        code, out, _ = self.run_cli('list', self.vault)
        self.assertEqual(code, 0)
        self.assertIn('Broken', out)


if __name__ == '__main__':
    unittest.main()
