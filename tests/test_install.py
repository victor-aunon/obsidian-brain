#!/usr/bin/env python3
"""Installation contract (FR-030, FR-033).

README option A installs the skill as a symlink into the repository. The wrapper
must resolve that link before looking for `<repo>/src`, otherwise the linter exits
3 and the agent cannot run its gate.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.join(HERE, '..', 'hermes-agent')


class TestSkillInstall(unittest.TestCase):
    def test_symlinked_skill_finds_the_package(self):
        if os.name == 'nt':
            self.skipTest('creating symlinks needs privileges on Windows')
        root = tempfile.mkdtemp(prefix='skill-install-')
        try:
            link = os.path.join(root, 'hermes-agent')
            os.symlink(os.path.abspath(SKILL_DIR), link)
            env = dict(os.environ)
            for key in ('VAULT_LINT_SRC', 'HERMES_HOME', 'OBSIDIAN_VAULT_PATH'):
                env.pop(key, None)
            proc = subprocess.run(
                [sys.executable, os.path.join(link, 'scripts', 'vault-lint')],
                env=env, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 2, msg=proc.stderr)
            self.assertIn('OBSIDIAN_VAULT_PATH is not set', proc.stderr)
            self.assertNotIn('could not be located', proc.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_copied_skill_finds_package_via_obsidian_vault_path(self):
        root = tempfile.mkdtemp(prefix='skill-copy-')
        try:
            copied = os.path.join(root, 'skills', 'note-taking', 'hermes-agent')
            shutil.copytree(os.path.abspath(SKILL_DIR), copied)
            repo_root = os.path.abspath(os.path.join(HERE, '..'))
            env = dict(os.environ)
            for key in ('VAULT_LINT_SRC', 'HERMES_HOME'):
                env.pop(key, None)
            env['OBSIDIAN_VAULT_PATH'] = os.path.join(repo_root, 'vault')
            proc = subprocess.run(
                [sys.executable, os.path.join(copied, 'scripts', 'vault-lint'), '--check', 'structure'],
                env=env, capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            self.assertNotIn('could not be located', proc.stderr)
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
