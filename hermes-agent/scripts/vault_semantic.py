#!/usr/bin/env python3
"""Local semantic index for the vault (FR-010, research.md §R3).

Design rules, all of them consequences of the specification:

* **Inference stays local by default** (FR-028). The embedding endpoint must be
  loopback or an address assigned to this machine. A remote endpoint is accepted only
  with `VAULT_EMBED_ALLOW_REMOTE=1`, an explicit decision that vault content leaves the
  VPS; when enabled the CLI warns, and the skill says so in the answer.
* **Derived state follows the tooling, never the data.** The SQLite index lives in
  `.vault-index/` at the *repository root*, outside the vault, so the vault's closed
  map never grows to accommodate a cache (research.md §R8).
* **Degradable, never required.** With no endpoint or no index, the skill falls back
  to literal search and says so. Nothing depends on this script.
* **As fresh as the pulled copy (FR-015).** A query refreshes the index incrementally
  when the repository HEAD differs from the revision recorded at build time, so a note
  published after the last `build` is never silently invisible.
* **`privacy: sensitive` is honoured.** A note carrying that field is never embedded
  or indexed. The marking exists so automated processing can exclude it (Constitution
  V); an embedding is automated processing. The exclusion is applied in `iter_notes`,
  which is the single place the index learns which notes exist.

Usage:

    vault_semantic.py build  [--vault DIR] [--index DIR] [--endpoint URL] [--model M]
    vault_semantic.py query  "text" [--limit N] [...]
    vault_semantic.py status

Exit codes: 0 ok, 2 usage/config error, 3 index or endpoint unavailable (degrade),
4 the endpoint is not local and remote use was not explicitly enabled.
"""

import argparse
import hashlib
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

def _dotenv_values() -> dict[str, str]:
    """Fallback reader for `${HERMES_HOME}/.env` when a subshell scrubs `*_API_KEY`."""
    hermes_home = os.environ.get('HERMES_HOME')
    if not hermes_home:
        return {}
    env_file = os.path.join(hermes_home, '.env')
    if not os.path.isfile(env_file):
        return {}
    values: dict[str, str] = {}
    try:
        with open(env_file, 'r', encoding='utf-8', errors='replace') as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                if line.startswith('export '):
                    line = line[len('export '):].strip()
                key, _, val = line.partition('=')
                values[key.strip()] = val.strip().strip('"\'')
    except OSError:
        return {}
    return values


def _get_env(name: str, default: str = '') -> str:
    if name in os.environ:
        return os.environ[name]
    return _dotenv_values().get(name, default)


def default_endpoint() -> str:
    return _get_env('VAULT_EMBED_ENDPOINT') or 'http://127.0.0.1:11434/api/embeddings'


def default_model() -> str:
    """Model name: `VAULT_EMBED_ENDPOINT_MODEL`, then the legacy alias."""
    return (_get_env('VAULT_EMBED_ENDPOINT_MODEL')
            or _get_env('VAULT_EMBED_MODEL')
            or 'nomic-embed-text')


def default_api_key() -> str:
    return _get_env('VAULT_EMBED_ENDPOINT_API_KEY', '')


def default_api_style() -> str:
    return _get_env('VAULT_EMBED_API_STYLE', '').strip().lower()


def default_timeout() -> float:
    raw = _get_env('VAULT_EMBED_TIMEOUT', '30').strip()
    if not raw:
        return 30.0
    try:
        value = float(raw)
        return value if value > 0 else 30.0
    except ValueError:
        return 30.0


DEFAULT_ENDPOINT = default_endpoint()
DEFAULT_MODEL = default_model()
DEFAULT_API_KEY = default_api_key()
DEFAULT_API_STYLE = default_api_style()
DEFAULT_TIMEOUT = default_timeout()


def api_style_for(endpoint: str, explicit: str | None = None) -> str:
    """`ollama` or `openai`; auto-detects from the endpoint when not forced.

    LiteLLM's OpenAI-compatible proxy is usually `/v1/embeddings`; Ollama's native
    API is `/api/embeddings`. `VAULT_EMBED_API_STYLE` overrides the detection.
    """
    style = (explicit or default_api_style() or '').strip().lower()
    if style in ('ollama', 'openai'):
        return style
    path = urllib.parse.urlsplit(endpoint).path.lower()
    if path.endswith('/api/embeddings') or '/api/embeddings' in path:
        return 'ollama'
    if '/v1/embeddings' in path or path.endswith('/embeddings'):
        return 'openai'
    return 'ollama'

LOOPBACK_HOSTS = {'localhost', '127.0.0.1', '::1', '[::1]'}

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_UNAVAILABLE = 3
EXIT_REFUSED = 4

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes (
    path    TEXT PRIMARY KEY,
    digest  TEXT NOT NULL,
    title   TEXT NOT NULL,
    vector  BLOB NOT NULL
);
"""


class EndpointRefused(RuntimeError):
    """The configured endpoint is not local (FR-028)."""


class EndpointUnavailable(RuntimeError):
    """The endpoint did not answer, or the index does not exist."""


# --------------------------------------------------------------------------- guards

def _is_assigned_address(host: str) -> bool:
    """True when `host` is an address assigned to an interface on this machine.

    Binding a socket to the address succeeds only for local interfaces, which is
    exactly the boundary FR-028 asks for: a Docker bridge on this host works, a LAN
    host or another VM does not. Standard library only, and no network traffic.
    """
    host = host.strip('[]')
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for family, _socktype, _proto, _canonname, sockaddr in infos:
        address = sockaddr[0]
        probe = None
        try:
            probe = socket.socket(family, socket.SOCK_STREAM)
            probe.bind((address, 0))
            return True
        except OSError:
            continue
        finally:
            if probe is not None:
                probe.close()
    return False


def is_local_endpoint(url: str) -> bool:
    """True when the URL points at this machine (FR-028).

    Loopback is always accepted. Any other address must be assigned to a local
    interface: a private RFC1918 address on another machine is still an external
    service, and accepting the whole range would let vault content leave the VPS.
    """
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or '').strip().lower()
    if not host:
        return False
    if host in LOOPBACK_HOSTS or host.startswith('127.'):
        return True
    return _is_assigned_address(host)


REMOTE_OPT_IN_ENV = 'VAULT_EMBED_ALLOW_REMOTE'
TRUSTED_HOSTS_ENV = 'VAULT_EMBED_TRUSTED_HOSTS'


def trusted_hosts() -> set[str]:
    """Explicit allowlist of same-VPS container/service hostnames (e.g. Dokploy LiteLLM)."""
    raw = _get_env(TRUSTED_HOSTS_ENV, '')
    return {h.strip().lower() for h in raw.split(',') if h.strip()}


def is_trusted_endpoint(url: str) -> bool:
    """True when `url` is local to this machine or on the explicit same-VPS host allowlist."""
    if is_local_endpoint(url):
        return True
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or '').strip().lower()
    return bool(host and host in trusted_hosts())


def should_use_env_proxy(url: str) -> bool:
    """Local and same-VPS trusted endpoints must never route through HTTP_PROXY (FR-028)."""
    return not is_trusted_endpoint(url)


def remote_endpoints_allowed() -> bool:
    """Explicit consent to send embeddings to a non-local endpoint (FR-028)."""
    return _get_env(REMOTE_OPT_IN_ENV, '').strip().lower() in (
        '1', 'true', 'yes', 'on')


def require_local_endpoint(url: str) -> None:
    if is_trusted_endpoint(url):
        return
    if remote_endpoints_allowed():
        return
    raise EndpointRefused(
        f'refusing to send vault content to a non-local endpoint: {url}\n'
        f'  Inference stays local by default (FR-028).\n'
        f'  If this is a sibling container on the same VPS, set {TRUSTED_HOSTS_ENV}=<hostname>.\n'
        f'  If it leaves the VPS and you accept that, set {REMOTE_OPT_IN_ENV}=1. Nothing was indexed.'
    )


# ------------------------------------------------------------------------- embeddings

def http_embed(text: str, endpoint: str = DEFAULT_ENDPOINT,
               model: str = DEFAULT_MODEL, timeout: float = DEFAULT_TIMEOUT,
               api_key: str | None = None, api_style: str | None = None):
    """Call an Ollama- or OpenAI-compatible embeddings endpoint.

    Supports the two wire formats needed in practice: Ollama's `prompt`/`embedding`
    and the OpenAI/LiteLLM `input`/`data[0].embedding` shape. A bearer token is sent
    only when `api_key` is configured; it is never logged.
    """
    require_local_endpoint(endpoint)
    style = api_style_for(endpoint, api_style)
    if style == 'openai':
        payload_body = {'model': model, 'input': text}
    else:
        payload_body = {'model': model, 'prompt': text}
    headers = {'Content-Type': 'application/json'}
    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'
    request = urllib.request.Request(
        endpoint, data=json.dumps(payload_body).encode('utf-8'), headers=headers)
    opener = (
        urllib.request.build_opener()
        if should_use_env_proxy(endpoint)
        else urllib.request.build_opener(urllib.request.ProxyHandler({}))
    )
    try:
        with opener.open(request, timeout=timeout) as response:  # noqa: S310
            payload = json.loads(response.read().decode('utf-8'))
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        raise EndpointUnavailable(
            f'embedding endpoint unavailable at {endpoint}: {exc}\n'
            f'  Semantic search degrades to literal search; the vault is still searchable.'
        ) from exc
    if style == 'openai':
        data = payload.get('data')
        vector = data[0].get('embedding') if isinstance(data, list) and data else None
    else:
        vector = payload.get('embedding')
    if not isinstance(vector, list) or not vector:
        raise EndpointUnavailable(
            f'endpoint returned no embedding ({style} format): {endpoint}')
    return [float(x) for x in vector]


# ---------------------------------------------------------------------------- storage

def index_dir(explicit: str | None = None) -> str:
    """`.vault-index/` at the repository root — never inside the vault."""
    if explicit:
        return os.path.abspath(explicit)
    env = os.environ.get('VAULT_INDEX_DIR')
    if env:
        return os.path.abspath(env)
    vault = os.environ.get('OBSIDIAN_VAULT_PATH')
    if vault:
        repo = os.path.dirname(os.path.abspath(vault))
        return os.path.join(repo, '.vault-index')
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        '.vault-index')


def open_index(directory: str):
    os.makedirs(directory, exist_ok=True)
    connection = sqlite3.connect(os.path.join(directory, 'semantic.sqlite3'))
    connection.executescript(SCHEMA)
    return connection


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def frontmatter_privacy(text: str) -> str | None:
    """Return the value of the `privacy:` field, or None.

    Deliberately minimal: this script must stay standalone (standard library only,
    no dependency on the linter package), so it reads the one field it needs rather
    than importing the full parser.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != '---':
        return None
    for line in lines[1:]:
        if line.strip() == '---':
            break
        match = re.match(r'^privacy:\s*(.+?)\s*$', line)
        if match:
            return match.group(1).strip().strip('"\'').lower()
    return None


def is_sensitive(text: str) -> bool:
    """A note marked `privacy: sensitive` must not be embedded (Constitution V)."""
    return frontmatter_privacy(text) == 'sensitive'


def iter_notes(vault_root: str):
    """Yield (relative_path, title, text) for notes that are not templates.

    Notes marked `privacy: sensitive` are excluded: an embedding is automated
    processing, and the field exists precisely to keep those notes out of it.
    """
    for dirpath, dirnames, filenames in os.walk(vault_root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith('.'))
        rel_dir = os.path.relpath(dirpath, vault_root).replace(os.sep, '/')
        rel_dir = '' if rel_dir == '.' else rel_dir
        if rel_dir.startswith('Templates'):
            continue
        for name in sorted(filenames):
            if not name.endswith('.md'):
                continue
            rel = f'{rel_dir}/{name}' if rel_dir else name
            full = os.path.join(dirpath, name)
            try:
                with open(full, 'r', encoding='utf-8', errors='replace') as handle:
                    text = handle.read()
            except OSError:
                continue
            if is_sensitive(text):
                continue
            yield rel, _title_of(text, name), text


def _title_of(text: str, filename: str) -> str:
    lines = text.splitlines()
    body_start = 0
    if lines and lines[0].strip() == '---':
        for idx, line in enumerate(lines[1:], 1):
            if line.strip() == '---':
                body_start = idx + 1
                break
            if line.startswith('title:'):
                return line.split(':', 1)[1].strip().strip('"\'') or filename
    for line in lines[body_start:]:
        if line.startswith('# '):
            return line[2:].strip()
    return filename[:-3] if filename.endswith('.md') else filename


def git_revision(vault_root: str | None) -> str | None:
    """The commit the working tree is based on, or None when it is not a git repo."""
    if not vault_root:
        return None
    try:
        proc = subprocess.run(
            ['git', '-C', vault_root, 'rev-parse', 'HEAD'],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def read_meta(directory: str) -> dict[str, str]:
    """Read the index metadata, or an empty mapping when it does not exist."""
    path = os.path.join(directory, 'semantic.sqlite3')
    if not os.path.isfile(path):
        return {}
    try:
        connection = sqlite3.connect(path)
        try:
            return dict(connection.execute('SELECT key, value FROM meta').fetchall())
        finally:
            connection.close()
    except sqlite3.Error:
        return {}


def refresh_if_stale(vault_root: str | None, directory: str, embed=None,
                     endpoint: str = DEFAULT_ENDPOINT,
                     model: str = DEFAULT_MODEL,
                     api_key: str | None = None,
                     api_style: str | None = None) -> bool:
    """Rebuild incrementally when HEAD moved since the index was built.

    Returns True when a refresh was performed. A vault that is not a git working
    tree cannot be checked, so it is left alone (the caller still detects a missing
    index and degrades explicitly).
    """
    current = git_revision(vault_root)
    if current is None:
        return False
    if not os.path.isfile(os.path.join(directory, 'semantic.sqlite3')):
        return False
    meta = read_meta(directory)
    stored_model = meta.get('model')
    if meta.get('source_revision') == current and (not stored_model or stored_model == model):
        return False
    build_index(vault_root, directory, embed=embed, endpoint=endpoint,
                model=model, api_key=api_key, api_style=api_style, verbose=False)
    return True


def build_index(vault_root: str, directory: str, embed=None,
                endpoint: str = DEFAULT_ENDPOINT, model: str = DEFAULT_MODEL,
                api_key: str | None = None, api_style: str | None = None,
                verbose: bool = True) -> dict:
    """Build or incrementally refresh the index.

    Notes whose content digest is unchanged are skipped, so a second run is cheap.
    Returns a small summary dict.
    """
    embed = embed or (lambda text: http_embed(
        text, endpoint=endpoint, model=model, api_key=api_key, api_style=api_style))
    require_local_endpoint(endpoint)
    connection = open_index(directory)
    indexed = skipped = 0
    seen: set[str] = set()
    started = time.time()
    try:
        existing_meta = dict(connection.execute('SELECT key, value FROM meta').fetchall())
        model_matches = existing_meta.get('model') in (None, model)
        for rel, title, text in iter_notes(vault_root):
            seen.add(rel)
            digest = _digest(text)
            row = connection.execute(
                'SELECT digest FROM notes WHERE path = ?', (rel,)).fetchone()
            if model_matches and row and row[0] == digest:
                skipped += 1
                continue
            vector = embed(text[:8000])
            connection.execute(
                'INSERT INTO notes(path, digest, title, vector) VALUES (?, ?, ?, ?) '
                'ON CONFLICT(path) DO UPDATE SET digest=excluded.digest, '
                'title=excluded.title, vector=excluded.vector',
                (rel, digest, title, _pack(vector)))
            indexed += 1
        # Forget notes that no longer exist
        for (path,) in connection.execute('SELECT path FROM notes').fetchall():
            if path not in seen:
                connection.execute('DELETE FROM notes WHERE path = ?', (path,))
        connection.execute(
            'INSERT INTO meta(key, value) VALUES ("model", ?) '
            'ON CONFLICT(key) DO UPDATE SET value=excluded.value', (model,))
        connection.execute(
            'INSERT INTO meta(key, value) VALUES ("built_at", ?) '
            'ON CONFLICT(key) DO UPDATE SET value=excluded.value',
            (time.strftime('%Y-%m-%dT%H:%M:%S'),))
        connection.execute(
            'INSERT INTO meta(key, value) VALUES ("source_revision", ?) '
            'ON CONFLICT(key) DO UPDATE SET value=excluded.value',
            (git_revision(vault_root) or '',))
        connection.commit()
    finally:
        connection.close()
    summary = {
        'indexed': indexed, 'skipped': skipped, 'total': len(seen),
        'seconds': round(time.time() - started, 2), 'index': directory,
    }
    if verbose:
        print(json.dumps(summary, indent=2))
    return summary


def _pack(vector) -> bytes:
    return json.dumps([float(x) for x in vector]).encode('utf-8')


def _unpack(blob) -> list[float]:
    return [float(x) for x in json.loads(bytes(blob).decode('utf-8'))]


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def query_index(text: str, directory: str, embed=None,
                endpoint: str = DEFAULT_ENDPOINT, model: str = DEFAULT_MODEL,
                limit: int = 10, vault_root: str | None = None,
                api_key: str | None = None,
                api_style: str | None = None) -> list[dict]:
    """Return the closest notes for `text`, best first.

    When `vault_root` is given, the index is refreshed incrementally if HEAD moved
    since it was built, so a query never resolves against a stale copy (FR-015).
    """
    embed = embed or (lambda value: http_embed(
        value, endpoint=endpoint, model=model, api_key=api_key, api_style=api_style))
    require_local_endpoint(endpoint)
    refresh_if_stale(vault_root, directory, embed=embed, endpoint=endpoint,
                     model=model, api_key=api_key, api_style=api_style)
    path = os.path.join(directory, 'semantic.sqlite3')
    if not os.path.isfile(path):
        raise EndpointUnavailable(
            'semantic index not built (run `vault_semantic.py build`); '
            'falling back to literal search is the supported behaviour')
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute('SELECT path, title, vector FROM notes').fetchall()
    finally:
        connection.close()
    if not rows:
        raise EndpointUnavailable('semantic index is empty; fall back to literal search')
    probe = embed(text)
    scored = [(cosine(probe, _unpack(vector)), path_, title)
              for path_, title, vector in rows]
    scored.sort(key=lambda item: item[0], reverse=True)
    return [{'path': p, 'title': t, 'score': round(s, 4)}
            for s, p, t in scored[:max(1, limit)]]


# -------------------------------------------------------------------------------- CLI

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog='vault_semantic.py',
        description='Local embedding index over the vault. Degradable: literal search '
                    'always works without it.')
    sub = parser.add_subparsers(dest='command', required=True)

    def common(target):
        target.add_argument('--vault', default=_get_env('OBSIDIAN_VAULT_PATH') or None)
        target.add_argument('--index', default=None)
        target.add_argument('--endpoint', default=default_endpoint())
        target.add_argument('--model', default=default_model())
        target.add_argument(
            '--api-key', default=default_api_key(),
            help='Bearer token for the embeddings endpoint. Prefer '
                 'VAULT_EMBED_ENDPOINT_API_KEY over passing it on the command line.')
        target.add_argument(
            '--api-style', default=default_api_style(),
            help='ollama or openai; auto-detected from the endpoint when omitted.')

    build = sub.add_parser('build', help='build or refresh the index')
    common(build)

    query = sub.add_parser('query', help='semantic search')
    query.add_argument('text')
    query.add_argument('--limit', type=int, default=10)
    common(query)

    status = sub.add_parser('status', help='describe the index')
    common(status)

    args = parser.parse_args(argv)
    directory = index_dir(args.index)

    if args.command == 'status':
        path = os.path.join(directory, 'semantic.sqlite3')
        if not os.path.isfile(path):
            print(json.dumps({
                'index': directory, 'present': False,
                'endpoint': args.endpoint,
                'endpoint_is_local': is_local_endpoint(args.endpoint),
                'endpoint_is_trusted': is_trusted_endpoint(args.endpoint),
                'remote_allowed': remote_endpoints_allowed(),
                'model': args.model,
                'api_style': api_style_for(args.endpoint, args.api_style),
                'api_key_set': bool(args.api_key),
            }))
            return EXIT_OK
        connection = sqlite3.connect(path)
        try:
            count = connection.execute('SELECT COUNT(*) FROM notes').fetchone()[0]
            meta = dict(connection.execute('SELECT key, value FROM meta').fetchall())
        finally:
            connection.close()
        current = git_revision(args.vault)
        stored = meta.get('source_revision') or None
        stored_model = meta.get('model') or None
        print(json.dumps({
            'index': directory, 'present': True, 'notes': count,
            'meta': meta, 'source_revision': stored,
            'current_revision': current,
            'stale': bool((current and stored != current)
                          or (stored_model and stored_model != args.model)),
            'endpoint': args.endpoint,
            'endpoint_is_local': is_local_endpoint(args.endpoint),
            'endpoint_is_trusted': is_trusted_endpoint(args.endpoint),
            'remote_allowed': remote_endpoints_allowed(),
            'model': args.model,
            'api_style': api_style_for(args.endpoint, args.api_style),
            'api_key_set': bool(args.api_key),
        }))
        return EXIT_OK

    try:
        require_local_endpoint(args.endpoint)
    except EndpointRefused as exc:
        sys.stderr.write(f'vault_semantic: {exc}\n')
        return EXIT_REFUSED

    if not is_trusted_endpoint(args.endpoint) and remote_endpoints_allowed():
        sys.stderr.write(
            f'vault_semantic: WARNING: {args.endpoint} is not local; vault content '
            f'leaves this machine because {REMOTE_OPT_IN_ENV} is set.\n')

    if args.command == 'build':
        vault = args.vault
        if not vault or not os.path.isdir(vault):
            sys.stderr.write(
                'vault_semantic: OBSIDIAN_VAULT_PATH is not set to a directory.\n'
                '  export OBSIDIAN_VAULT_PATH="<repo>/vault"\n')
            return EXIT_USAGE
        try:
            build_index(vault, directory, endpoint=args.endpoint, model=args.model,
                        api_key=args.api_key, api_style=args.api_style)
        except EndpointUnavailable as exc:
            sys.stderr.write(f'vault_semantic: {exc}\n')
            return EXIT_UNAVAILABLE
        except EndpointRefused as exc:
            sys.stderr.write(f'vault_semantic: {exc}\n')
            return EXIT_REFUSED
        return EXIT_OK

    try:
        results = query_index(args.text, directory, endpoint=args.endpoint,
                             model=args.model, limit=args.limit,
                             vault_root=args.vault, api_key=args.api_key,
                             api_style=args.api_style)
    except EndpointUnavailable as exc:
        sys.stderr.write(f'vault_semantic: {exc}\n')
        return EXIT_UNAVAILABLE
    print(json.dumps({'query': args.text, 'results': results}, indent=2,
                     ensure_ascii=False))
    return EXIT_OK


if __name__ == '__main__':
    sys.exit(main())