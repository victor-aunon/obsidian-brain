#!/usr/bin/env python3
"""Tests for the local semantic index (FR-010, FR-028, research.md §R3).

No test touches the network: the embedding function is injected.
"""

import importlib.util
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, '..', 'hermes-agent', 'scripts', 'vault_semantic.py')

spec = importlib.util.spec_from_file_location('vault_semantic', SCRIPT)
vs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vs)


def fake_embed(text: str) -> list[float]:
    """Deterministic stand-in for a real embedding model."""
    text = text.lower()
    return [
        float(text.count('onboarding')),
        float(text.count('budget')),
        float(text.count('client')),
        1.0,
    ]


def note(title, body, note_type='resource', extra=''):
    return '\n'.join([
        '---', f'title: {title}', 'created: 2026-11-03', f'type: {note_type}',
        'tags: [x]', extra, '---', '', f'# {title}', '', body, '',
    ])


def write(root, rel, content):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path) or root, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(content)


class TestEndpointPolicy(unittest.TestCase):
    """FR-028: local by default; a remote endpoint needs explicit consent."""

    def setUp(self):
        # Every test starts with the remote opt-in disabled, whatever the environment.
        patcher = mock.patch.dict(os.environ, {vs.REMOTE_OPT_IN_ENV: ''})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_loopback_and_local_interfaces_are_local(self):
        for url in (
            'http://127.0.0.1:11434/api/embeddings',
            'http://127.0.0.2:11434/api/embeddings',
            'http://localhost:11434/api/embeddings',
            'http://[::1]:11434/api/embeddings',
        ):
            self.assertTrue(vs.is_local_endpoint(url), msg=url)

    def test_unassigned_private_addresses_are_not_local(self):
        # FR-028: inference must run *inside the VPS*. A private address on another
        # machine is still an external service, so RFC1918 is not a blanket pass.
        for url in (
            'http://10.255.255.254:11434/api/embeddings',
            'http://192.168.255.254:11434/api/embeddings',
            'http://172.31.255.254:11434/api/embeddings',
            'http://host.docker.internal:11434/api/embeddings',
        ):
            self.assertFalse(vs.is_local_endpoint(url), msg=url)

    def test_public_endpoints_are_not_local(self):
        for url in (
            'https://api.openai.com/v1/embeddings',
            'https://example.com/embeddings',
            'http://8.8.8.8:11434/api/embeddings',
            'http://172.32.0.1:11434/api/embeddings',
            'http://198.51.100.10:11434/api/embeddings',
            'not a url',
        ):
            self.assertFalse(vs.is_local_endpoint(url), msg=url)

    def test_non_local_endpoint_raises(self):
        with self.assertRaises(vs.EndpointRefused):
            vs.require_local_endpoint('https://api.openai.com/v1/embeddings')

    def test_endpoint_model_env_wins_over_legacy_alias(self):
        with mock.patch.dict(os.environ, {
                'VAULT_EMBED_ENDPOINT_MODEL': 'litellm-embed',
                'VAULT_EMBED_MODEL': 'legacy'}):
            self.assertEqual(vs.default_model(), 'litellm-embed')
        with mock.patch.dict(os.environ, {'VAULT_EMBED_MODEL': 'legacy'},
                             clear=False):
            os.environ.pop('VAULT_EMBED_ENDPOINT_MODEL', None)
            self.assertEqual(vs.default_model(), 'legacy')

    def test_api_style_is_detected_from_the_endpoint(self):
        self.assertEqual(
            vs.api_style_for('http://127.0.0.1:4000/v1/embeddings'), 'openai')
        self.assertEqual(
            vs.api_style_for('http://127.0.0.1:11434/api/embeddings'), 'ollama')
        self.assertEqual(
            vs.api_style_for('http://127.0.0.1:4000/v1/embeddings', 'ollama'),
            'ollama')

    def test_remote_endpoint_requires_explicit_opt_in(self):
        with self.assertRaises(vs.EndpointRefused):
            vs.require_local_endpoint('https://example.com/embeddings')
        with mock.patch.dict(os.environ, {vs.REMOTE_OPT_IN_ENV: '1'}):
            vs.require_local_endpoint('https://example.com/embeddings')

    def test_trusted_docker_host_is_accepted_without_remote_opt_in(self):
        url = 'http://tools-litellm:4000/v1/embeddings'
        with self.assertRaises(vs.EndpointRefused):
            vs.require_local_endpoint(url)
        with mock.patch.dict(os.environ, {'VAULT_EMBED_TRUSTED_HOSTS': 'tools-litellm,ollama'}):
            self.assertTrue(vs.is_trusted_endpoint(url))
            vs.require_local_endpoint(url)
            with self.assertRaises(vs.EndpointRefused):
                vs.require_local_endpoint('https://api.openai.com/v1/embeddings')

    def test_malformed_timeout_env_does_not_crash(self):
        with mock.patch.dict(os.environ, {'VAULT_EMBED_TIMEOUT': ''}):
            self.assertEqual(vs.default_timeout(), 30.0)

    def test_local_or_trusted_endpoint_bypasses_env_http_proxy(self):
        with mock.patch.dict(os.environ, {'HTTP_PROXY': 'http://203.0.113.9:8080'}):
            self.assertFalse(vs.should_use_env_proxy('http://127.0.0.1:11434/api/embeddings'))
            with mock.patch.dict(os.environ, {'VAULT_EMBED_TRUSTED_HOSTS': 'litellm'}):
                self.assertFalse(vs.should_use_env_proxy('http://litellm:4000/v1/embeddings'))
            self.assertTrue(vs.should_use_env_proxy('https://api.openai.com/v1/embeddings'))

    def test_cli_warns_when_remote_endpoint_is_allowed(self):
        root = tempfile.mkdtemp(prefix='sem-remote-')
        vault = os.path.join(root, 'vault')
        index = os.path.join(root, '.vault-index')
        write(vault, 'a.md', note('A', 'onboarding'))
        original = vs.http_embed
        vs.http_embed = lambda text, **kwargs: fake_embed(text)
        try:
            with mock.patch.dict(os.environ, {vs.REMOTE_OPT_IN_ENV: '1'}):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = vs.main([
                        'build', '--vault', vault, '--index', index,
                        '--endpoint', 'https://example.com/embeddings'])
            self.assertEqual(code, vs.EXIT_OK, msg=err.getvalue())
            self.assertIn('WARNING', err.getvalue())
            self.assertIn('leaves this machine', err.getvalue())
        finally:
            vs.http_embed = original
            shutil.rmtree(root, ignore_errors=True)

    def test_build_refuses_before_writing_anything(self):
        root = tempfile.mkdtemp(prefix='sem-')
        vault = os.path.join(root, 'vault')
        write(vault, 'a.md', note('A', 'onboarding'))
        index = os.path.join(root, '.vault-index')
        try:
            with self.assertRaises(vs.EndpointRefused):
                vs.build_index(vault, index, embed=fake_embed,
                               endpoint='https://api.openai.com/v1/embeddings')
            self.assertFalse(os.path.exists(os.path.join(index, 'semantic.sqlite3')))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_cli_returns_4_for_remote_endpoint(self):
        root = tempfile.mkdtemp(prefix='sem-')
        try:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = vs.main(['build', '--vault', root, '--index', root,
                                '--endpoint', 'https://example.com/e'])
            self.assertEqual(code, vs.EXIT_REFUSED)
            self.assertIn('non-local', err.getvalue())
        finally:
            shutil.rmtree(root, ignore_errors=True)


class TestIndexLocation(unittest.TestCase):
    """Derived state follows the tooling, never the data (research.md §R8)."""

    def test_default_index_is_at_the_repository_root(self):
        root = tempfile.mkdtemp(prefix='sem-')
        try:
            vault = os.path.join(root, 'vault')
            os.makedirs(vault)
            previous = os.environ.get('OBSIDIAN_VAULT_PATH')
            os.environ['OBSIDIAN_VAULT_PATH'] = vault
            os.environ.pop('VAULT_INDEX_DIR', None)
            try:
                resolved = vs.index_dir()
            finally:
                if previous is None:
                    os.environ.pop('OBSIDIAN_VAULT_PATH', None)
                else:
                    os.environ['OBSIDIAN_VAULT_PATH'] = previous
            self.assertEqual(resolved, os.path.join(root, '.vault-index'))
            self.assertFalse(resolved.startswith(vault + os.sep))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_vault_index_is_not_inside_the_vault_in_this_repository(self):
        repo = os.path.abspath(os.path.join(HERE, '..'))
        vault = os.path.join(repo, 'vault')
        previous = os.environ.get('OBSIDIAN_VAULT_PATH')
        os.environ['OBSIDIAN_VAULT_PATH'] = vault
        os.environ.pop('VAULT_INDEX_DIR', None)
        try:
            resolved = vs.index_dir()
        finally:
            if previous is None:
                os.environ.pop('OBSIDIAN_VAULT_PATH', None)
            else:
                os.environ['OBSIDIAN_VAULT_PATH'] = previous
        self.assertEqual(resolved, os.path.join(repo, '.vault-index'))
        self.assertFalse(resolved.startswith(vault + os.sep),
                         msg='the vault index would widen the closed map')


class TestIndexBuildAndQuery(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='sem-')
        self.vault = os.path.join(self.root, 'vault')
        self.index = os.path.join(self.root, '.vault-index')
        write(self.vault, 'Home.md', note('Home', '[[Projects]]', 'moc'))
        write(self.vault, 'Projects/onboarding.md', note(
            'Onboarding demo', 'Decisions about the onboarding flow.', 'project',
            'status: active'))
        write(self.vault, 'Projects/budget.md', note(
            'Budget review', 'The budget for the client was approved.', 'project',
            'status: active'))
        write(self.vault, 'Templates/project.md', note('{{title}}', 'onboarding budget',
                                                       'project', 'status: active'))
        write(self.vault, '.obsidian/workspace.json', '{"x": 1}')

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_build_indexes_notes_only(self):
        summary = vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        self.assertEqual(summary['total'], 3)  # Home + two project notes
        connection = sqlite3.connect(os.path.join(self.index, 'semantic.sqlite3'))
        try:
            paths = {row[0] for row in connection.execute('SELECT path FROM notes')}
        finally:
            connection.close()
        self.assertIn('Projects/onboarding.md', paths)
        self.assertNotIn('Templates/project.md', paths)
        self.assertFalse([p for p in paths if '.obsidian' in p])

    def test_rebuild_is_incremental(self):
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        summary = vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        self.assertEqual(summary['indexed'], 0)
        self.assertEqual(summary['skipped'], 3)

    def test_changed_note_is_reembedded(self):
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        write(self.vault, 'Projects/budget.md', note(
            'Budget review', 'The budget changed and needs onboarding input.',
            'project', 'status: active'))
        summary = vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        self.assertEqual(summary['indexed'], 1)

    def test_changing_model_reembeds_all_notes(self):
        vs.build_index(self.vault, self.index, embed=lambda t: [1.0, 0.0],
                       model='model-2d', verbose=False)
        summary = vs.build_index(self.vault, self.index, embed=fake_embed,
                                 model='model-4d', verbose=False)
        self.assertEqual(summary['indexed'], 3)
        self.assertEqual(summary['skipped'], 0)
        results = vs.query_index('onboarding flow', self.index, embed=fake_embed,
                                 model='model-4d')
        self.assertGreater(results[0]['score'], 0.0)

    def test_deleted_note_leaves_the_index(self):
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        os.remove(os.path.join(self.vault, 'Projects/budget.md'))
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        results = vs.query_index('budget', self.index, embed=fake_embed)
        self.assertFalse([r for r in results if r['path'] == 'Projects/budget.md'])

    def test_query_ranks_by_similarity(self):
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        results = vs.query_index('onboarding flow', self.index, embed=fake_embed)
        self.assertEqual(results[0]['path'], 'Projects/onboarding.md')
        self.assertGreater(results[0]['score'], 0)

    def test_query_without_index_degrades(self):
        with self.assertRaises(vs.EndpointUnavailable) as ctx:
            vs.query_index('anything', self.index, embed=fake_embed)
        self.assertIn('literal', str(ctx.exception).lower())

    def test_cli_query_without_index_exits_three(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = vs.main(['query', 'onboarding', '--index', self.index,
                            '--vault', self.vault])
        self.assertEqual(code, vs.EXIT_UNAVAILABLE)
        self.assertIn('literal', err.getvalue().lower())

    def test_cli_build_and_query_roundtrip(self):
        # Point the module-level HTTP call at the fake by monkeypatching it.
        original = vs.http_embed
        vs.http_embed = lambda text, **kwargs: fake_embed(text)
        try:
            out = io.StringIO()
            with redirect_stdout(out):
                code = vs.main(['build', '--vault', self.vault, '--index', self.index])
            self.assertEqual(code, vs.EXIT_OK)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload['total'], 3)

            out = io.StringIO()
            with redirect_stdout(out):
                code = vs.main(['query', 'budget', '--index', self.index,
                                '--vault', self.vault])
            self.assertEqual(code, vs.EXIT_OK)
            results = json.loads(out.getvalue())['results']
            self.assertEqual(results[0]['path'], 'Projects/budget.md')
        finally:
            vs.http_embed = original

    def test_sensitive_notes_are_not_indexed(self):
        # Constitution V: `privacy: sensitive` must exclude a note from automated
        # processing. An embedding is automated processing.
        write(self.vault, 'Resources/medical.md', note(
            'Medical record', 'Private health detail.', 'resource',
            'privacy: sensitive'))
        summary = vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        self.assertEqual(summary['total'], 3)  # Home + two projects, not the sensitive note
        connection = sqlite3.connect(os.path.join(self.index, 'semantic.sqlite3'))
        try:
            paths = {row[0] for row in connection.execute('SELECT path FROM notes')}
        finally:
            connection.close()
        self.assertNotIn('Resources/medical.md', paths)

    def test_marking_a_note_sensitive_removes_it_on_rebuild(self):
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        write(self.vault, 'Projects/budget.md', note(
            'Budget review', 'The budget for the client was approved.', 'project',
            'status: active\nprivacy: sensitive'))
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        results = vs.query_index('budget', self.index, embed=fake_embed)
        self.assertFalse([r for r in results if r['path'] == 'Projects/budget.md'])

    def test_iter_notes_skips_sensitive_files(self):
        write(self.vault, 'Resources/secret.md', note(
            'Secret', 'body', 'resource', 'privacy: sensitive'))
        rels = {rel for rel, _, _ in vs.iter_notes(self.vault)}
        self.assertNotIn('Resources/secret.md', rels)
        self.assertIn('Projects/onboarding.md', rels)

    def test_cli_status_reports_absence_without_failing(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = vs.main(['status', '--index', self.index, '--vault', self.vault])
        self.assertEqual(code, vs.EXIT_OK)
        payload = json.loads(out.getvalue())
        self.assertFalse(payload['present'])
        self.assertTrue(payload['endpoint_is_local'])


class TestIndexFreshness(unittest.TestCase):
    """T060 / FR-015 / SC-012: a query never resolves against a stale copy."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='sem-git-')
        self.vault = os.path.join(self.root, 'vault')
        self.index = os.path.join(self.root, '.vault-index')
        write(self.vault, 'Home.md', note('Home', '[[Projects]]', 'moc'))
        write(self.vault, 'Resources/budget.md', note(
            'Budget', 'budget notes', 'resource'))
        self.git('init', '-q')
        self.commit('init')

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def git(self, *args):
        subprocess.run(['git', *args], cwd=self.root, check=True,
                       capture_output=True, text=True)

    def commit(self, message):
        self.git('add', '-A')
        subprocess.run(
            ['git', '-c', 'user.email=t@t', '-c', 'user.name=T',
             'commit', '-q', '-m', message],
            cwd=self.root, check=True, capture_output=True, text=True)

    def status(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = vs.main(['status', '--index', self.index, '--vault', self.vault])
        self.assertEqual(code, vs.EXIT_OK)
        return json.loads(out.getvalue())

    def test_query_refreshes_after_a_new_commit(self):
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        write(self.vault, 'Resources/onboarding.md', note(
            'Onboarding', 'onboarding notes', 'resource'))
        self.commit('add onboarding')
        results = vs.query_index('onboarding', self.index, embed=fake_embed,
                                 vault_root=self.vault)
        self.assertEqual(results[0]['path'], 'Resources/onboarding.md')

    def test_query_does_not_rebuild_when_head_is_unchanged(self):
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        results = vs.query_index('budget', self.index, embed=fake_embed,
                                 vault_root=self.vault)
        self.assertEqual(results[0]['path'], 'Resources/budget.md')

    def test_status_reports_staleness_and_query_clears_it(self):
        vs.build_index(self.vault, self.index, embed=fake_embed, verbose=False)
        write(self.vault, 'Resources/onboarding.md', note(
            'Onboarding', 'onboarding notes', 'resource'))
        self.commit('add onboarding')
        self.assertTrue(self.status()['stale'])
        vs.query_index('onboarding', self.index, embed=fake_embed,
                       vault_root=self.vault)
        self.assertFalse(self.status()['stale'])


class TestLiveLoopbackEndpoint(unittest.TestCase):
    """T052: exercise the real HTTP path and the SQLite round-trip.

    Every other test injects an embedding function, so the transport was unproven.
    This starts an Ollama-protocol server on loopback and runs build + query against
    it. The server is a stub, not a model — it returns a deterministic vector — but
    the HTTP request, JSON encoding, digest storage and cosine ranking are all real.
    """

    @classmethod
    def setUpClass(cls):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        import threading

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get('Content-Length', '0'))
                payload = json.loads(self.rfile.read(length) or b'{}')
                if self.path.startswith('/v1/embeddings'):
                    text = str(payload.get('input', '')).lower()
                    shape = 'openai'
                else:
                    text = str(payload.get('prompt', '')).lower()
                    shape = 'ollama'
                vector = [float(text.count('onboarding')),
                          float(text.count('budget')),
                          float(text.count('client')), 1.0]
                if shape == 'openai':
                    body = json.dumps({'data': [{'embedding': vector}]}).encode('utf-8')
                else:
                    body = json.dumps({'embedding': vector}).encode('utf-8')
                cls.requests.append({
                    'path': self.path,
                    'authorization': self.headers.get('Authorization'),
                    'payload': payload,
                })
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        cls.requests = []
        cls.server = HTTPServer(('127.0.0.1', 0), Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.endpoint = f'http://127.0.0.1:{cls.port}/api/embeddings'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='sem-live-')
        self.vault = os.path.join(self.root, 'vault')
        self.index = os.path.join(self.root, '.vault-index')
        write(self.vault, 'Projects/onboarding.md', note(
            'Onboarding demo', 'Decisions about the onboarding flow.', 'project',
            'status: active'))
        write(self.vault, 'Projects/budget.md', note(
            'Budget review', 'The budget for the client was approved.', 'project',
            'status: active'))
        write(self.vault, 'Resources/secret.md', note(
            'Secret', 'Private onboarding detail.', 'resource', 'privacy: sensitive'))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_build_and_query_over_http(self):
        summary = vs.build_index(self.vault, self.index,
                                 endpoint=self.endpoint, verbose=False)
        self.assertEqual(summary['total'], 2)
        results = vs.query_index('onboarding flow', self.index, endpoint=self.endpoint)
        self.assertEqual(results[0]['path'], 'Projects/onboarding.md')
        self.assertTrue(all(r['path'] != 'Resources/secret.md' for r in results))

    def test_openai_style_with_api_key(self):
        endpoint = f'http://127.0.0.1:{self.port}/v1/embeddings'
        vector = vs.http_embed('onboarding budget', endpoint=endpoint,
                               model='litellm-embed', api_key='sk-test')
        self.assertEqual(len(vector), 4)
        request = self.requests[-1]
        self.assertEqual(request['authorization'], 'Bearer sk-test')
        self.assertEqual(request['payload']['input'], 'onboarding budget')
        self.assertEqual(request['payload']['model'], 'litellm-embed')

    def test_build_with_openai_style_and_key(self):
        endpoint = f'http://127.0.0.1:{self.port}/v1/embeddings'
        summary = vs.build_index(self.vault, self.index, endpoint=endpoint,
                                 model='litellm-embed', api_key='sk-test',
                                 verbose=False)
        self.assertEqual(summary['total'], 2)
        self.assertEqual(self.requests[-1]['authorization'], 'Bearer sk-test')

    def test_cli_roundtrip_over_http(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = vs.main(['build', '--vault', self.vault, '--index', self.index,
                            '--endpoint', self.endpoint])
        self.assertEqual(code, vs.EXIT_OK)
        self.assertEqual(json.loads(out.getvalue())['total'], 2)

        out = io.StringIO()
        with redirect_stdout(out):
            code = vs.main(['query', 'budget', '--index', self.index,
                            '--vault', self.vault, '--endpoint', self.endpoint])
        self.assertEqual(code, vs.EXIT_OK)
        results = json.loads(out.getvalue())['results']
        self.assertEqual(results[0]['path'], 'Projects/budget.md')


if __name__ == '__main__':
    unittest.main()