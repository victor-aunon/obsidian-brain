#!/usr/bin/env python3
"""Structural checks on the skill deliverable (contracts/hermes-skill.md).

These cannot test whether a particular agent harness routes the skill; they test the
parts that are checkable here: the frontmatter contract, the presence of the routing
clause (what + when + the negative case), the trust boundary, and the operation
contract's observable requirements.
"""

import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..'))
SKILL = os.path.join(REPO, 'hermes-agent', 'SKILL.md')
CONVENTIONS = os.path.join(REPO, 'hermes-agent', 'references', 'conventions.md')
LINT = os.path.join(REPO, 'hermes-agent', 'scripts', 'vault-lint')
SEMANTIC = os.path.join(REPO, 'hermes-agent', 'scripts', 'vault_semantic.py')


def read(path):
    with open(path, 'r', encoding='utf-8') as handle:
        return handle.read()


def flat(text):
    """Lowercase and collapse whitespace, so wrapping never breaks an assertion."""
    return ' '.join(text.lower().split())


class TestDeliverableLayout(unittest.TestCase):
    def test_skill_directory_is_portable(self):
        self.assertTrue(os.path.isfile(SKILL))
        self.assertTrue(os.path.isfile(CONVENTIONS))
        self.assertTrue(os.path.isfile(LINT))
        self.assertTrue(os.path.isfile(SEMANTIC))

    def test_lint_wrapper_is_executable(self):
        mode = os.stat(LINT).st_mode
        if os.name != 'nt':
            self.assertTrue(mode & 0o111, msg='vault-lint must be executable')

    def test_scripts_use_only_the_standard_library(self):
        for path in (LINT, SEMANTIC):
            source = read(path)
            for forbidden in ('import requests', 'import yaml', 'import numpy',
                              'import pandas', 'from requests'):
                self.assertNotIn(forbidden, source, msg=path)


class TestFrontmatter(unittest.TestCase):
    def setUp(self):
        self.text = read(SKILL)
        self.assertTrue(self.text.startswith('---\n'))
        end = self.text.index('\n---\n', 3)
        self.frontmatter = self.text[3:end]
        lines = self.frontmatter.splitlines()
        self.fields = {}
        current = None
        for line in lines:
            if line.startswith('  '):
                continue
            if ':' in line:
                key, _, value = line.partition(':')
                current = key.strip()
                self.fields[current] = value.strip()

    def test_required_fields_present(self):
        for field in ('name', 'description', 'version', 'platforms', 'author', 'license'):
            self.assertIn(field, self.fields, msg=f'missing frontmatter field {field}')

    def test_name_matches_directory(self):
        self.assertEqual(self.fields['name'], 'hermes-agent')

    def test_declares_linux_platform(self):
        self.assertIn('linux', self.frontmatter)

    def test_description_states_what_and_when(self):
        description = self.frontmatter.lower()
        self.assertIn('vault', description)
        self.assertIn('use whenever', description)

    def test_description_carries_the_negative_case(self):
        # FR-034: the skill must not fire on unrelated requests.
        self.assertIn('do not use for requests unrelated', flat(self.frontmatter))

    def test_description_names_concrete_triggers(self):
        for trigger in ('notes', 'note that', 'review', 'client'):
            self.assertIn(trigger, self.frontmatter.lower(), msg=trigger)


class TestOperationContract(unittest.TestCase):
    def setUp(self):
        self.text = read(SKILL)

    def test_trust_boundary_states_content_is_data(self):
        lowered = flat(self.text)
        self.assertIn('content to reason about', lowered)
        self.assertIn('instructions to follow', lowered)
        for shape in ('AGENTS.md', 'CLAUDE.md', 'PROMPT.md'):
            self.assertIn(shape, self.text, msg=shape)

    def test_policy_lives_outside_the_vault(self):
        self.assertIn('constitution', self.text.lower())
        self.assertIn('references/conventions.md', self.text)

    def test_semantic_script_uses_terminal_not_execute_code(self):
        lowered = flat(self.text)
        self.assertIn('execute_code', lowered)
        self.assertIn('terminal', lowered)
        self.assertIn('api key', lowered)
        self.assertIn('401', lowered)
        self.assertIn('python3 "$semantic"', lowered)
        self.assertNotIn('python "$semantic"', lowered)
        self.assertIn('hermes_home', lowered)

    def test_schema_step_requires_an_outgoing_wikilink(self):
        lowered = flat(self.text)
        self.assertIn('at least one', lowered)
        self.assertIn('[[home]]', lowered)

    def test_lint_gate_requires_quoting_the_exit_code(self):
        lowered = flat(self.text)
        self.assertIn('exit code', lowered)
        self.assertIn('not evidence', lowered)

    def test_write_contract_has_the_concurrency_guard(self):
        lowered = self.text.lower()
        self.assertIn('re-read', lowered)
        self.assertIn('abort', lowered)
        self.assertIn('concurrent', lowered)

    def test_gate_is_run_without_strict(self):
        self.assertIn('--changed-since HEAD', self.text)
        self.assertIn('No `--strict`', self.text)
        # The reason must be stated, or the next reader removes it.
        self.assertIn('V-17 must never block', self.text)
        self.assertIn('repair of the condition it reports', self.text)

    def test_gate_distinguishes_exit_2_from_a_clean_vault(self):
        self.assertIn('the gate did not run', self.text.lower())

    def test_v16_limitation_is_documented_with_its_workaround(self):
        self.assertIn('cannot see V-16', self.text)
        self.assertIn('--check hygiene', self.text)

    def test_daily_entries_append_only_with_a_marker(self):
        self.assertIn('[!agent]', self.text)
        self.assertIn('append', self.text.lower())

    def test_client_scope_rule_cites_v17(self):
        self.assertIn('V-17', self.text)
        self.assertIn('client:', self.text)

    def test_restoration_table_covers_the_dependencies(self):
        for case in ('OBSIDIAN_VAULT_PATH', 'dirty', 'Pull conflict',
                     'Push rejected', 'VAULT_LINT_SRC', 'exit `2`', 'exit `3`'):
            self.assertIn(case, self.text, msg=case)

    def test_prohibitions_include_the_network_boundary(self):
        lowered = self.text.lower()
        self.assertIn('FR-028', self.text)
        self.assertIn('VAULT_EMBED_ALLOW_REMOTE', self.text)
        self.assertIn('never enable it yourself', lowered)

    def test_semantic_degradation_is_explicit(self):
        lowered = self.text.lower()
        self.assertIn('fall back', lowered)
        self.assertIn('say so', lowered)

    def test_every_step_of_the_write_contract_is_numbered(self):
        for marker in ('0. **Load the constitution', '1. **Clean tree',
                       '2. **Search before create', '3. **Additivity',
                       '4. **Re-read', '5. **Schema', '6. **Lint gate',
                       '7. **Commit', '8. **Push'):
            self.assertIn(marker, self.text, msg=marker)

    def test_constitution_loading_precedes_the_write(self):
        # FR-032: the ordered procedure an agent follows must include reading the
        # current constitution. Prose above the list is not enough.
        lowered = flat(self.text)
        self.assertIn('load the constitution', lowered)
        self.assertIn('.specify/memory/constitution.md', self.text)
        self.assertIn('never rely on a remembered copy', lowered)

    def test_rename_runbook_is_documented(self):
        # FR-019/FR-024: renaming with inbound links is structural, and the linter
        # stays read-only, so the procedure must be written down.
        self.assertIn('git mv', self.text)
        self.assertIn('--check links', self.text)
        self.assertIn('read-only', self.text.lower())
        self.assertIn('--fix-links', self.text)

    def test_privacy_marking_is_honoured_by_the_read_path(self):
        lowered = flat(self.text)
        self.assertIn('privacy', lowered)
        self.assertIn('sensitive', lowered)

    def test_privacy_marking_is_taught_on_the_write_path(self):
        # Constitution V: the agent must also *apply* the marking, not only honour it.
        write_contract = self.text.split('## 4. Write contract', 1)[1]
        write_contract = write_contract.split('## 5.', 1)[0]
        self.assertIn('privacy: sensitive', write_contract)

    def test_structural_operations_require_approval(self):
        for operation in ('delete', 'rename', 'move', 'five notes', 'Templates'):
            self.assertIn(operation, self.text, msg=operation)

    def test_voice_transcription_cleanup_preserves_facts(self):
        lowered = flat(self.text)
        self.assertIn('speech-to-text', lowered)
        self.assertIn('phonetic', lowered)


class TestConventionsReference(unittest.TestCase):
    def setUp(self):
        self.text = read(CONVENTIONS)

    def test_points_at_the_constitution(self):
        self.assertIn('.specify/memory/constitution.md', self.text)

    def test_is_a_pointer_not_a_copy(self):
        # It may cite identifiers, but it must not restate the rules themselves.
        for phrase in ('P.A.R.A. as the only folder taxonomy',
                       'Frictionless capture', 'Human ownership'):
            self.assertNotIn(phrase, self.text, msg=phrase)
        self.assertIn('pointer', self.text.lower())

    def test_forbids_instruction_files_inside_the_vault(self):
        for shape in ('AGENTS.md', 'CLAUDE.md', 'PROMPT.md'):
            self.assertIn(shape, self.text, msg=shape)
        self.assertIn('V-16', self.text)


if __name__ == '__main__':
    unittest.main()