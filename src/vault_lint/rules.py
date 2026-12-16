"""Lint rules V-01..V-19 for the vault (data-model.md §3).

Every rule is decidable by reading files. The vault root is the closed-map root
(``vault/``); the repository root that contains ``src/``, ``tests/`` and ``specs/``
is *never* walked as content — that separation is what keeps V-01 passing on this
repository (constitution v1.1.1, *Dos raíces*; research.md §R8).

Deliberate exemptions, recorded because each one would otherwise be a false positive
on a correct vault:

* ``Templates/`` is excluded from the note rules (V-05, V-07, V-08, V-09). A template
  is a mould with placeholders, not a note; V-04 is the rule that governs it.
* ``Home.md`` is exempt from V-07 and V-09. It is the entry panel, the vault is
  entered there, and its category links are navigable folder/search links rather
  than note links.
* A wikilink whose target equals a top-level directory name (``[[Projects]]``) is
  **not** accepted anywhere. Obsidian resolves wikilinks to notes, so a folder
  target is a ghost link that offers to create ``Projects.md`` at the vault root;
  V-08 reports it and V-03 requires a real, navigable category link instead.
"""

import os
import re
import subprocess
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable, Iterable

from .frontmatter import parse_frontmatter, validate_frontmatter, FrontmatterError
from .links import WikiLinkResolver, resolve_wikilinks, LinkResolutionError


CATEGORIES = ('Projects', 'Areas', 'Resources', 'Archive')
SYSTEM_DIRS = ('Inbox', 'Daily', 'Attachments', 'Templates')
CONFIG_DIRS = ('.obsidian', '.trash')
CLOSED_TOP_LEVEL = set(CATEGORIES) | set(SYSTEM_DIRS) | set(CONFIG_DIRS)

TEMPLATES = {
    'daily': 'Templates/daily.md',
    'project': 'Templates/project.md',
    'area': 'Templates/area.md',
    'resource': 'Templates/resource.md',
    'moc': 'Templates/moc.md',
}
TEMPLATE_REQUIRED_FIELDS = ('title', 'created', 'type', 'tags')

TYPE_TO_DIR = {
    'daily': 'Daily',
    'project': 'Projects',
    'area': 'Areas',
    'resource': 'Resources',
    'archive': 'Archive',
}

INSTRUCTION_FILENAMES = {
    'agents.md', 'claude.md', 'gemini.md', '.cursorrules', '.windsurfrules',
    '.clinerules', 'copilot-instructions.md', 'prompt.md', 'skill.md',
}

ATTACHMENT_EXTENSIONS = {
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.tif', '.tiff', '.svg',
    '.pdf', '.mp3', '.m4a', '.wav', '.ogg', '.flac', '.mp4', '.webm', '.mov',
    '.zip', '.gz', '.7z', '.docx', '.xlsx', '.pptx', '.odt', '.canvas',
}

# V-14 uses the full set to notice content hidden in an excluded path. V-18 is about
# *binary* attachments, and `.canvas` is a plain-text Obsidian document (`.gitattributes`
# declares it as text), so it is allowed in a category just like a note.
V18_ATTACHMENT_EXTENSIONS = ATTACHMENT_EXTENSIONS - {'.canvas'}

CREDENTIAL_PATTERN = re.compile(
    r'(?i)\b(api[_-]?key|apikey|access[_-]?key|secret[_-]?key|private[_-]?key|'
    r'token|secret|password|passwd|bearer)\b\s*[:=]\s*[\'"]?([A-Za-z0-9_\-+/=.]{8,})'
)
STANDALONE_SECRET_PATTERN = re.compile(
    r'\b(sk-(?:proj-|live-|test-)?[A-Za-z0-9_\-]{12,}|'
    r'gh[pousr]_[A-Za-z0-9]{20,}|'
    r'github_pat_[A-Za-z0-9_]{20,}|'
    r'AKIA[0-9A-Z]{16}|'
    r'xox[baprs]-[A-Za-z0-9\-]{12,})\b|'
    r'-----BEGIN [A-Z ]*PRIVATE KEY-----'
)


def _looks_like_secret_value(candidate: str) -> bool:
    """True when `candidate` looks like a secret/token rather than a prose word."""
    if len(candidate) >= 24:
        return True
    if any(ch.isdigit() or ch in '_-+/=.' for ch in candidate):
        return True
    # Mixed internal case (e.g. CamelCase / random token without digits)
    return any(ch.isupper() for ch in candidate[1:]) and any(ch.islower() for ch in candidate)

AGENT_MARKER_RE = re.compile(r'(> \[!agent|<!--\s*agent:)', re.IGNORECASE)
# A markdown link (not an image), including paths with spaces or angle brackets.
MARKDOWN_LINK_RE = re.compile(r'(?<!!)\[[^\]]*\]\(([^)]*)\)')
# A markdown image; the destination may contain spaces or be angle-bracketed.
MARKDOWN_IMAGE_RE = re.compile(r'!\[[^\]]*\]\(([^)]*)\)')
# The vault is written in Spanish and English; both spellings must count, or the rule
# would fire on every correctly written project.
NEXT_ACTION_RE = re.compile(
    r'^#{1,6}\s*(next\s+action|pr[oó]xima\s+acci[oó]n)\b', re.IGNORECASE)
HEADING_RE = re.compile(r'^#{1,6}\s+\S')

RULES: dict[str, str] = {
    'V-01': 'top-level directory map is exactly the closed set',
    'V-02': 'no note deeper than 2 levels under a category',
    'V-03': 'Home.md exists and links each category',
    'V-04': 'the five templates exist and declare the required frontmatter',
    'V-05': 'every note satisfies the required/conditional frontmatter matrix',
    'V-06': 'daily filenames match YYYY-MM-DD.md',
    'V-07': 'every note has at least one outgoing wikilink to an existing note',
    'V-08': 'no broken wikilinks or attachment links',
    'V-09': 'no orphan notes (no inbound links)',
    'V-10': 'titles and aliases are unique vault-wide',
    'V-11': 'notes in Inbox/ are younger than 7 days',
    'V-12': 'active projects have a next action recorded',
    'V-13': 'no credential-shaped strings in tracked files',
    'V-14': 'no excluded artefact is tracked, no exclusion hides content, and no stale .gitkeep survives',
    'V-15': 'closed daily entries are unchanged above the agent marker',
    'V-16': 'no agent-instruction file inside a note folder',
    'V-17': 'a derived artefact does not mix two client scopes',
    'V-18': 'attachments live in Attachments/ and are linked, not embedded',
    'V-19': 'note filenames use only the allowed characters',
}

FAMILIES: dict[str, list[str]] = {
    'structure': ['V-01', 'V-02', 'V-03', 'V-04', 'V-06', 'V-18', 'V-19'],
    'frontmatter': ['V-05', 'V-10'],
    'links': ['V-07', 'V-08', 'V-09'],
    'hygiene': ['V-11', 'V-12', 'V-13', 'V-14', 'V-15', 'V-16'],
    'privacy': ['V-17'],
}

WARNING_RULES = {'V-11', 'V-16', 'V-17'}

INBOX_MAX_AGE_DAYS = 7

# Constitution *Convención de nombrado*: filenames may not contain these.
FORBIDDEN_FILENAME_CHARS = set('#^[]|:*?"<>\\')


def severity_of(rule_id: str) -> str:
    """Fixed severity per rule (contracts/vault-lint-cli.md §Severity policy)."""
    return 'warning' if rule_id in WARNING_RULES else 'error'


@dataclass
class Violation:
    rule: str
    path: str
    line: int
    message: str
    target: str | None = None  # wikilink target, for transitive changed-since filtering

    @property
    def severity(self) -> str:
        return severity_of(self.rule)

    def as_dict(self) -> dict[str, Any]:
        return {
            'rule': self.rule,
            'path': self.path,
            'line': self.line,
            'severity': self.severity,
            'message': self.message,
        }

    def __str__(self) -> str:
        return f'{self.path}:{self.line}: {self.rule}: {self.message}'


@dataclass
class NoteFile:
    """A Markdown file inside the vault that is treated as a note."""
    path: str            # POSIX path relative to the vault root
    content: str
    frontmatter: dict[str, Any] = field(default_factory=dict)
    body: str = ''
    parse_error: str | None = None
    title: str = ''

    @property
    def note_type(self) -> str | None:
        value = self.frontmatter.get('type')
        return value if isinstance(value, str) else None

    @property
    def aliases(self) -> list[str]:
        value = self.frontmatter.get('aliases')
        if isinstance(value, list):
            return [a for a in value if isinstance(a, str)]
        return []

    @property
    def client(self) -> str | None:
        value = self.frontmatter.get('client')
        return value if isinstance(value, str) else None


class LintContext:
    """Everything the rules need, read once."""

    def __init__(self, vault_root: str):
        self.vault_root = os.path.abspath(vault_root)
        self.notes: dict[str, NoteFile] = {}
        self.templates: dict[str, NoteFile] = {}
        self.all_files: list[str] = []
        self.resolver = WikiLinkResolver()
        self._git_cache: dict[str, Any] = {}
        self._content_cache: dict[str, str] = {}

    def read(self, rel: str) -> str:
        """Read a vault file once and remember it.

        The performance contract asks for a single pass over the vault
        (contracts/vault-lint-cli.md §Performance), so no rule re-opens a file the
        loader already read.
        """
        cached = self._content_cache.get(rel)
        if cached is not None:
            return cached
        with open(self.full_path(rel), 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
        self._content_cache[rel] = content
        return content

    # ------------------------------------------------------------------ loading

    @classmethod
    def load(cls, vault_root: str) -> 'LintContext':
        ctx = cls(vault_root)
        ctx._scan()
        ctx._index_notes()
        return ctx

    def _scan(self) -> None:
        for dirpath, dirnames, filenames in os.walk(self.vault_root):
            # Never descend into version-control or editor state
            dirnames[:] = sorted(d for d in dirnames if d != '.git')
            rel_dir = os.path.relpath(dirpath, self.vault_root).replace(os.sep, '/')
            rel_dir = '' if rel_dir == '.' else rel_dir
            for name in sorted(filenames):
                rel = f'{rel_dir}/{name}' if rel_dir else name
                if name.endswith('.md'):
                    note = self._load_note(rel)
                    if rel.startswith('Templates/'):
                        self.templates[rel] = note
                    else:
                        self.notes[rel] = note
                self.all_files.append(rel)

    def _load_note(self, rel: str) -> NoteFile:
        content = self.read(rel)
        note = NoteFile(path=rel, content=content)
        try:
            fm, body = parse_frontmatter(content)
            note.frontmatter = fm
            note.body = body
        except FrontmatterError as exc:
            note.parse_error = str(exc)
            note.body = content
        note.title = _title_of(note)
        return note

    def _index_notes(self) -> None:
        for note in self.notes.values():
            self.resolver.add_note(note.path, note.title, note.aliases)
        contents = {path: note.content for path, note in self.notes.items()}
        self.resolver.build_link_graph(self.vault_root, contents=contents)

    # -------------------------------------------------------------------- helpers

    def full_path(self, rel: str) -> str:
        return os.path.join(self.vault_root, rel)

    def links_of(self, note: NoteFile) -> list[dict[str, Any]]:
        return resolve_wikilinks(note.content)

    def resolve_target(self, target: str) -> str | None:
        try:
            return self.resolver.resolve(target)
        except LinkResolutionError:
            return None

    def git(self, *args: str) -> subprocess.CompletedProcess | None:
        """Run git in the vault's working tree; None when git is unavailable."""
        if 'available' not in self._git_cache:
            try:
                proc = subprocess.run(
                    ['git', '-c', 'core.quotepath=false', 'rev-parse', '--git-dir'],
                    cwd=self.vault_root, capture_output=True, text=True, timeout=30,
                )
                self._git_cache['available'] = proc.returncode == 0
            except (OSError, subprocess.SubprocessError):
                self._git_cache['available'] = False
        if not self._git_cache['available']:
            return None
        try:
            return subprocess.run(
                ['git', '-c', 'core.quotepath=false', *args], cwd=self.vault_root,
                capture_output=True, text=True, timeout=60,
            )
        except (OSError, subprocess.SubprocessError):
            return None

    def repo_prefix(self) -> str:
        """Path from the git repository root to the vault, with trailing slash ('' at root)."""
        if 'prefix' not in self._git_cache:
            proc = self.git('rev-parse', '--show-prefix')
            prefix = proc.stdout.strip() if proc and proc.returncode == 0 else ''
            self._git_cache['prefix'] = (
                f'{prefix}/' if prefix and not prefix.endswith('/') else prefix
            )
        return self._git_cache['prefix']


def _title_of(note: NoteFile) -> str:
    title = note.frontmatter.get('title')
    if isinstance(title, str) and title.strip():
        return title.strip()
    for line in note.body.splitlines():
        stripped = line.strip()
        if stripped.startswith('# '):
            return stripped[2:].strip()
    stem = os.path.basename(note.path)
    return stem[:-3] if stem.endswith('.md') else stem


def _line_of(content: str, needle: str) -> int:
    idx = content.find(needle)
    if idx < 0:
        return 1
    return content.count('\n', 0, idx) + 1


def _top_level_name(rel: str) -> str:
    return rel.split('/')[0]


# --------------------------------------------------------------------------- V-01

def check_v01(ctx: LintContext) -> list[Violation]:
    out: list[Violation] = []
    try:
        entries = sorted(os.listdir(ctx.vault_root))
    except OSError as exc:
        return [Violation('V-01', '.', 1, f'vault root is unreadable: {exc}')]

    for entry in entries:
        full = os.path.join(ctx.vault_root, entry)
        if os.path.isdir(full):
            if entry.startswith('.'):
                if entry not in CONFIG_DIRS:
                    out.append(Violation(
                        'V-01', entry, 1,
                        f'unexpected configuration directory `{entry}/` '
                        f'(allowed: {", ".join(sorted(CONFIG_DIRS))})',
                    ))
                continue
            if entry not in CLOSED_TOP_LEVEL:
                out.append(Violation(
                    'V-01', entry, 1,
                    f'unexpected top-level directory `{entry}/` '
                    f'(closed map: {", ".join(sorted(CLOSED_TOP_LEVEL))})',
                ))
        else:
            if entry.startswith('.'):
                continue
            if entry != 'Home.md':
                out.append(Violation(
                    'V-01', entry, 1,
                    f'unexpected top-level file `{entry}` (only Home.md is allowed at the vault root)',
                ))

    return out


# --------------------------------------------------------------------------- V-02

def check_v02(ctx: LintContext) -> list[Violation]:
    out = []
    for rel, note in ctx.notes.items():
        top = _top_level_name(rel)
        if top not in CATEGORIES:
            continue
        # directories below the category: Projects/<project>/<subfolder>/note.md is depth 2
        depth = len(rel.split('/')) - 2
        if depth > 2:
            out.append(Violation(
                'V-02', rel, 1,
                f'note is {depth} levels below `{top}/` (maximum 2)',
            ))
    return out


# --------------------------------------------------------------------------- V-03

def _links_category(content: str, category: str) -> bool:
    """True for a category reference that Obsidian can actually open.

    A vanilla ``[[Projects]]`` is a ghost link: Obsidian resolves wikilinks to
    notes, so clicking it offers to create a note named ``Projects`` at the vault
    root. The plugin-free forms are an Obsidian search URI scoped with ``path:``
    and a markdown link to the folder.
    """
    return (
        f'path%3A{category}' in content
        or f'path:{category}' in content
        or f']({category}/)' in content
    )


def check_v03(ctx: LintContext) -> list[Violation]:
    home = ctx.notes.get('Home.md')
    if home is None:
        return [Violation('V-03', 'Home.md', 1, 'entry panel `Home.md` is missing from the vault root')]

    out = []
    for category in CATEGORIES:
        if not _links_category(home.content, category):
            out.append(Violation(
                'V-03', 'Home.md', 1,
                f'entry panel does not link the category `{category}/`',
            ))
    return out


# --------------------------------------------------------------------------- V-04

def check_v04(ctx: LintContext) -> list[Violation]:
    out = []
    for note_type, rel in TEMPLATES.items():
        note = ctx.templates.get(rel)
        if note is None:
            out.append(Violation('V-04', rel, 1, f'template for `{note_type}` notes is missing'))
            continue
        if note.parse_error:
            out.append(Violation(
                'V-04', rel, 1,
                f'template frontmatter does not parse: {note.parse_error}',
            ))
            continue
        missing = [f for f in TEMPLATE_REQUIRED_FIELDS if f not in note.frontmatter]
        if missing:
            out.append(Violation(
                'V-04', rel, 1,
                f'template is missing required field(s): {", ".join(missing)}',
            ))
    return out


# --------------------------------------------------------------------------- V-05

def _h1_of(body: str) -> str | None:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith('# '):
            return stripped[2:].strip()
    return None


def _title_matches(rel: str, note: NoteFile) -> bool:
    """The note-schema rule: `title` equals the H1, or the filename stem when
    there is no H1. Compared case-insensitively.

    This is not cosmetic. Link resolution is title-based while Obsidian resolves
    by filename, so a title that matches neither makes the linter's green result
    disagree with what the editor renders.
    """
    title = note.frontmatter.get('title')
    if not isinstance(title, str) or not title.strip():
        return True  # V-05's required-field check reports the real problem
    expected = _h1_of(note.body)
    if expected is None:
        stem = os.path.basename(rel)
        expected = stem[:-3] if stem.endswith('.md') else stem
    return title.strip().casefold() == expected.casefold()


def check_v05(ctx: LintContext) -> list[Violation]:
    out = []
    for rel, note in ctx.notes.items():
        if note.parse_error:
            out.append(Violation('V-05', rel, 1, f'frontmatter: {note.parse_error}'))
            continue
        for error in validate_frontmatter(note.frontmatter, rel):
            # validate_frontmatter already includes the path prefix
            message = error.split(': ', 1)[1] if ': ' in error else error
            out.append(Violation('V-05', rel, 1, message))

        if not _title_matches(rel, note):
            title = str(note.frontmatter.get('title', '')).strip()
            h1 = _h1_of(note.body)
            stem = os.path.basename(rel)
            stem = stem[:-3] if stem.endswith('.md') else stem
            expected = f'the H1 {h1!r}' if h1 else f'the filename stem {stem!r}'
            out.append(Violation(
                'V-05', rel, 1,
                f'`title` {title!r} does not match {expected} (note-schema §Field rules)',
            ))

        note_type = note.note_type
        expected_dir = TYPE_TO_DIR.get(note_type or '')
        if expected_dir:
            top = _top_level_name(rel)
            # `Inbox/` is the pre-classification capture buffer: a note there carries
            # the type it will be promoted to (Principle III, FR-005/FR-018).
            if top != expected_dir and top != 'Inbox':
                out.append(Violation(
                    'V-05', rel, 1,
                    f'`type: {note_type}` belongs under `{expected_dir}/`, found under `{top}/`',
                ))
    return out


# --------------------------------------------------------------------------- V-06

def check_v06(ctx: LintContext) -> list[Violation]:
    out = []
    for rel, note in ctx.notes.items():
        if _top_level_name(rel) != 'Daily':
            continue
        name = os.path.basename(rel)
        stem = name[:-3] if name.endswith('.md') else name
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', stem):
            out.append(Violation(
                'V-06', rel, 1,
                f'daily filename `{name}` does not match YYYY-MM-DD.md',
            ))
            continue
        try:
            datetime.strptime(stem, '%Y-%m-%d')
        except ValueError:
            out.append(Violation('V-06', rel, 1, f'daily filename `{stem}` is not a calendar date'))
    return out


# --------------------------------------------------------------------------- V-07

def check_v07(ctx: LintContext) -> list[Violation]:
    out = []
    for rel, note in ctx.notes.items():
        if rel == 'Home.md':
            continue  # the entry panel navigates to folders; it is not a content note
        links = ctx.links_of(note)
        # Only a link that resolves to ANOTHER existing note counts (FR-024).
        resolving = [
            link for link in links
            if (resolved := ctx.resolve_target(link['target'])) and resolved != rel
        ]
        if not resolving:
            out.append(Violation(
                'V-07', rel, 1,
                'note has no outgoing wikilink to an existing note',
            ))
    return out


# --------------------------------------------------------------------------- V-08

def _mask_markdown_code(content: str) -> str:
    """Remove fenced and inline code so a link example is not linted as a link."""
    masked = re.sub(r'```[\s\S]*?```', '', content)
    return re.sub(r'`[^`]+`', '', masked)


def _markdown_destination(raw: str) -> str:
    """Extract the destination from a markdown link/image argument.

    Handles `<path with spaces>`, `path "title"` and bare paths.
    """
    raw = raw.strip()
    if raw.startswith('<') and '>' in raw:
        return raw[1:raw.find('>')]
    titled = re.match(r'(.+?)\s+["\']', raw)
    if titled:
        return titled.group(1)
    return raw


def _resolve_attachment_link(ctx: LintContext, note: NoteFile,
                             destination: str) -> str | None:
    """Return the vault-relative attachment path a markdown link points at."""
    destination = urllib.parse.unquote(destination.strip())
    if not destination or '://' in destination or destination.startswith('#'):
        return None
    path = destination.split('#', 1)[0]
    if not path or os.path.splitext(path)[1].lower() not in ATTACHMENT_EXTENSIONS:
        return None
    if path.startswith('/'):
        rel = path.lstrip('/')
    elif path.startswith('..') or path.startswith('./'):
        rel = os.path.normpath(
            os.path.join(os.path.dirname(note.path), path)).replace(os.sep, '/')
    else:
        rel = path
    return None if rel.startswith('..') else rel


def check_v08(ctx: LintContext) -> list[Violation]:
    out = []
    for rel, note in ctx.notes.items():
        for link in ctx.links_of(note):
            target = link['target']
            if not target:
                continue
            try:
                resolved = ctx.resolver.resolve(target)
            except LinkResolutionError as exc:
                out.append(Violation(
                    'V-08', rel, _line_of(note.content, link['raw']), str(exc),
                    target=target,
                ))
                continue
            if resolved is None:
                out.append(Violation(
                    'V-08', rel, _line_of(note.content, link['raw']),
                    f'broken wikilink [[{target}]] (no such note)',
                    target=target,
                ))
        body = _mask_markdown_code(note.body)
        for match in MARKDOWN_LINK_RE.finditer(body):
            destination = _markdown_destination(match.group(1))
            rel_target = _resolve_attachment_link(ctx, note, destination)
            if rel_target is None:
                continue
            if not os.path.isfile(ctx.full_path(rel_target)):
                out.append(Violation(
                    'V-08', rel, _line_of(note.content, match.group(0)),
                    f'broken attachment link `{match.group(0)}` (no such file)',
                    target=rel_target,
                ))
    return out


# --------------------------------------------------------------------------- V-09

def _has_outgoing_note_link(ctx: LintContext, note: NoteFile) -> bool:
    return any(
        (resolved := ctx.resolve_target(link['target'])) and resolved != note.path
        for link in ctx.links_of(note)
    )


def _has_inbound_note_link(ctx: LintContext, note: NoteFile) -> bool:
    no_ext = note.path[:-3] if note.path.lower().endswith('.md') else note.path
    stem = os.path.basename(no_ext)
    candidates = [_title_of(note), *note.aliases, stem, no_ext, note.path]
    for candidate in candidates:
        if any(src != note.path for src in ctx.resolver.find_backlinks(candidate)):
            return True
    return False


def check_v09(ctx: LintContext) -> list[Violation]:
    """Constitution II: an orphan has neither inbound nor outgoing note links.

    The earlier inbound-only reading made every brand-new note an orphan — even a
    template-born note that links `[[Home]]` — which would block every additive
    create at the post-write gate.
    """
    out = []
    for rel, note in ctx.notes.items():
        if rel == 'Home.md':
            continue  # entry panel; the vault is entered there
        if _has_inbound_note_link(ctx, note) or _has_outgoing_note_link(ctx, note):
            continue
        out.append(Violation(
            'V-09', rel, 1,
            'orphan: note has no inbound or outgoing wikilinks to a note',
        ))
    return out


# --------------------------------------------------------------------------- V-10

def check_v10(ctx: LintContext) -> list[Violation]:
    return [Violation('V-10', '.', 1, message) for message in ctx.resolver.check_duplicates()]


# --------------------------------------------------------------------------- V-11

def check_v11(ctx: LintContext) -> list[Violation]:
    out = []
    today = date.today()
    for rel, note in ctx.notes.items():
        if _top_level_name(rel) != 'Inbox':
            continue
        created = note.frontmatter.get('created')
        if not isinstance(created, str):
            continue
        try:
            created_date = date.fromisoformat(created)
        except ValueError:
            continue
        age = (today - created_date).days
        if age > INBOX_MAX_AGE_DAYS:
            out.append(Violation(
                'V-11', rel, 1,
                f'note is {age} days old (limit {INBOX_MAX_AGE_DAYS})',
            ))
    return out


# --------------------------------------------------------------------------- V-12

def check_v12(ctx: LintContext) -> list[Violation]:
    out = []
    for rel, note in ctx.notes.items():
        if note.note_type != 'project':
            continue
        if note.frontmatter.get('status') != 'active':
            continue
        if not _has_next_action(note.body):
            out.append(Violation(
                'V-12', rel, 1,
                'active project has no next action recorded '
                '(add a "## Next action" / "## Próxima acción" section with at least one item)',
            ))
    return out


def _has_next_action(body: str) -> bool:
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if not NEXT_ACTION_RE.match(line.strip()):
            continue
        for follow in lines[i + 1:]:
            stripped = follow.strip()
            if not stripped:
                continue
            if HEADING_RE.match(stripped):
                break
            return True
    return False


# --------------------------------------------------------------------------- V-13

def check_v13(ctx: LintContext) -> list[Violation]:
    out = []
    for rel in ctx._tracked_or_all_files():
        if rel in ctx.notes or rel in ctx.templates:
            content = ctx.read(rel)
        else:
            full = os.path.join(ctx.vault_root, rel)
            if not os.path.isfile(full):
                continue
            try:
                content = ctx.read(rel)
            except OSError:
                continue
        for match in CREDENTIAL_PATTERN.finditer(content):
            if not _looks_like_secret_value(match.group(2)):
                continue
            out.append(Violation(
                'V-13', rel, _line_of(content, match.group(0)),
                f'credential-shaped value next to `{match.group(1)}` '
                f'(if this is real, treat it as a leak and rotate it)',
            ))
        for match in STANDALONE_SECRET_PATTERN.finditer(content):
            # Avoid reporting the same line twice if CREDENTIAL_PATTERN already caught it
            line_no = _line_of(content, match.group(0))
            if any(v.path == rel and v.line == line_no for v in out):
                continue
            out.append(Violation(
                'V-13', rel, line_no,
                'standalone secret/token pattern detected '
                '(if this is real, treat it as a leak and rotate it)',
            ))
    return out


def _tracked_or_all_files(ctx: LintContext) -> Iterable[str]:
    """Files to scan for credentials: tracked files **and** untracked ones.

    V-13 runs in the post-write gate *before* the commit, so a new note is still
    untracked. Scanning only `git ls-files` would let a credential enter history
    before the tracked-file scan ever saw it (FR-023, FR-036, Constitution V).
    """
    tracked = ctx.git('ls-files')
    if tracked is None or tracked.returncode != 0:
        return [rel for rel in ctx.all_files]
    paths: list[str] = []
    for proc in (tracked, ctx.git('ls-files', '--others', '--exclude-standard')):
        if proc is None or proc.returncode != 0:
            continue
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith('vault/'):
                line = line[len('vault/'):]
            paths.append(line)
    return sorted(set(paths)) or [rel for rel in ctx.all_files]


# --------------------------------------------------------------------------- V-14

def check_v14(ctx: LintContext) -> list[Violation]:
    out: list[Violation] = []

    # A .gitkeep that outlived its purpose is clutter inside a P.A.R.A. category.
    # data-model.md §3 assigns this to V-14 (hygiene), not V-01: the closed-map rule
    # is about the shape of the map, not about a placeholder file's lifecycle.
    for rel in ctx.all_files:
        if os.path.basename(rel) != '.gitkeep':
            continue
        folder = os.path.dirname(rel)
        full_folder = os.path.join(ctx.vault_root, folder) if folder else ctx.vault_root
        try:
            contents = [c for c in os.listdir(full_folder) if c != '.gitkeep']
        except OSError:
            continue
        if contents:
            out.append(Violation(
                'V-14', rel, 1,
                f'`.gitkeep` remains in `{folder or "."}` which already holds content',
            ))

    proc = ctx.git('ls-files', '-ci', '--exclude-standard')
    if proc is not None and proc.returncode == 0:
        for line in proc.stdout.splitlines():
            rel = line.strip()
            if not rel:
                continue
            out.append(Violation(
                'V-14', rel, 1,
                'artefact is tracked by version control although an exclusion matches it '
                '(remove it from the index: `git rm --cached <path>`)',
            ))

    # No `--directory`: a collapsed directory entry hides the files inside it, so an
    # ignored folder could conceal a note or an attachment (FR-038).
    proc = ctx.git('ls-files', '--others', '--ignored', '--exclude-standard')
    if proc is not None and proc.returncode == 0:
        for line in proc.stdout.splitlines():
            rel = line.strip().rstrip('/')
            if not rel:
                continue
            lower = rel.lower()
            if lower.endswith('.md') or os.path.splitext(lower)[1] in ATTACHMENT_EXTENSIONS:
                out.append(Violation(
                    'V-14', rel, 1,
                    'an exclusion rule matches this content file — an exclusion must never hide '
                    'the user\'s own notes or attachments',
                ))
    return out


# --------------------------------------------------------------------------- V-15

def check_v15(ctx: LintContext) -> list[Violation]:
    out = []
    today = date.today()
    prefix = ctx.repo_prefix()
    for rel, note in ctx.notes.items():
        if _top_level_name(rel) != 'Daily':
            continue
        stem = os.path.basename(rel)
        stem = stem[:-3] if stem.endswith('.md') else stem
        try:
            entry_date = date.fromisoformat(stem)
        except ValueError:
            entry_date = None
        if entry_date is not None and entry_date >= today:
            continue  # today's entry is still open; only closed days are historical record
        proc = ctx.git('show', f'HEAD:{prefix}{rel}')
        if proc is None or proc.returncode != 0:
            continue  # untracked or not yet committed: nothing is closed
        committed = proc.stdout
        if committed == note.content:
            continue
        if not _is_valid_closed_day_append(committed, note.content):
            out.append(Violation(
                'V-15', rel, 1,
                'content above the agent marker was changed — a closed daily entry is '
                'append-only (add dated content below the marker instead)',
            ))
    return out


def _is_valid_closed_day_append(committed: str, current: str) -> bool:
    """True iff `current` preserves all `committed` content intact and only appends
    dated agent block(s) below it."""
    base = committed.rstrip('\r\n')
    updated = current.rstrip('\r\n')
    if updated == base:
        return True
    if not updated.startswith(base):
        return False
    added = updated[len(base):]
    return bool(re.match(r'^\s*(?:> \[!agent|<!--\s*agent:)', added, re.IGNORECASE))


# --------------------------------------------------------------------------- V-16

def check_v16(ctx: LintContext) -> list[Violation]:
    out = []
    for rel in ctx.all_files:
        if _is_config_path(rel) or rel == 'Home.md':
            continue
        top = _top_level_name(rel)
        if top not in CATEGORIES and top not in SYSTEM_DIRS:
            continue
        name = os.path.basename(rel).lower()
        if name in INSTRUCTION_FILENAMES:
            out.append(Violation(
                'V-16', rel, 1,
                'agent-instruction file inside a note folder — instructions do not belong in the '
                'data path; remove it and find out how it arrived',
            ))
    return out


# --------------------------------------------------------------------------- V-17

def check_v17(ctx: LintContext) -> list[Violation]:
    out = []
    for rel, note in ctx.notes.items():
        if not _is_derived_artefact(rel, note):
            continue
        if note.client:
            continue  # a single declared scope is exactly what the rule asks for
        slugs = _referenced_clients(ctx, note)
        if len(slugs) > 1:
            out.append(Violation(
                'V-17', rel, 1,
                f'derived artefact references {len(slugs)} client scopes '
                f'({", ".join(sorted(slugs))}) but declares none — either declare one `client:` '
                f'or remove the client-specific content (review decides)',
            ))
    return out


def _is_config_path(rel: str) -> bool:
    """Editor state is not user content (`.obsidian/`, `.trash/`)."""
    return _top_level_name(rel) in CONFIG_DIRS


def check_v18(ctx: LintContext) -> list[Violation]:
    """Constitution VI: binary attachments live in `Attachments/` and are linked."""
    out = []
    for rel in ctx.all_files:
        if _is_config_path(rel):
            continue
        extension = os.path.splitext(rel)[1].lower()
        if extension in V18_ATTACHMENT_EXTENSIONS and _top_level_name(rel) != 'Attachments':
            out.append(Violation(
                'V-18', rel, 1,
                'attachment lives outside `Attachments/` — binaries belong there '
                '(Constitution VI)',
            ))
    for rel, note in ctx.notes.items():
        if _is_config_path(rel):
            continue
        for link in ctx.links_of(note):
            if not link.get('embed'):
                continue
            target = link['target']
            if os.path.splitext(target)[1].lower() in V18_ATTACHMENT_EXTENSIONS:
                out.append(Violation(
                    'V-18', rel, _line_of(note.content, link['raw']),
                    f'attachment `![[{target}]]` is embedded; link it instead of '
                    'embedding it (Constitution VI)',
                ))
        body = _mask_markdown_code(note.body)
        for match in MARKDOWN_IMAGE_RE.finditer(body):
            destination = _markdown_destination(match.group(1))
            target = urllib.parse.unquote(destination).split('#', 1)[0]
            if not target or '://' in target:
                continue
            if os.path.splitext(target)[1].lower() in V18_ATTACHMENT_EXTENSIONS:
                out.append(Violation(
                    'V-18', rel, _line_of(note.content, match.group(0)),
                    f'attachment `{match.group(0)}` is embedded; link it instead of '
                    'embedding it (Constitution VI)',
                ))
    return out


def check_v19(ctx: LintContext) -> list[Violation]:
    """Constitution *Convención de nombrado*: forbidden filename characters."""
    out = []
    for rel in ctx.all_files:
        if _is_config_path(rel):
            continue
        name = os.path.basename(rel)
        bad = sorted(set(name) & FORBIDDEN_FILENAME_CHARS)
        if bad:
            rendered = ' '.join(f'`{char}`' for char in bad)
            out.append(Violation(
                'V-19', rel, 1,
                f'filename contains forbidden character(s): {rendered} '
                '(Constitution naming convention)',
            ))
    return out


def _is_derived_artefact(rel: str, note: NoteFile) -> bool:
    if note.note_type == 'moc':
        return True
    return rel.startswith('Resources/')


def _referenced_clients(ctx: LintContext, note: NoteFile) -> set[str]:
    slugs: set[str] = set()
    for link in ctx.links_of(note):
        resolved = ctx.resolve_target(link['target'])
        if resolved is None:
            continue
        target = ctx.notes.get(resolved)
        if target is not None and target.client:
            slugs.add(target.client)
    # A direct mention in the body also counts (e.g. a table of client work)
    for match in re.finditer(r'(?i)\bclient\s*:\s*([a-z0-9][a-z0-9-]*)', note.body):
        slugs.add(match.group(1))
    return slugs


# --------------------------------------------------------------------------- registry

RULE_FUNCTIONS: dict[str, Callable[[LintContext], list[Violation]]] = {
    'V-01': check_v01,
    'V-02': check_v02,
    'V-03': check_v03,
    'V-04': check_v04,
    'V-05': check_v05,
    'V-06': check_v06,
    'V-07': check_v07,
    'V-08': check_v08,
    'V-09': check_v09,
    'V-10': check_v10,
    'V-11': check_v11,
    'V-12': check_v12,
    'V-13': check_v13,
    'V-14': check_v14,
    'V-15': check_v15,
    'V-16': check_v16,
    'V-17': check_v17,
    'V-18': check_v18,
    'V-19': check_v19,
}


class UnknownRuleError(ValueError):
    """Raised for an unknown rule or family name, or an empty effective rule set."""


def expand_selection(names: Iterable[str] | None) -> set[str]:
    """Expand rule ids and family names into a set of rule ids."""
    if not names:
        return set()
    selected: set[str] = set()
    for name in names:
        part = name.strip()
        if not part:
            continue
        if part in FAMILIES:
            selected.update(FAMILIES[part])
        elif part in RULES:
            selected.add(part)
        elif part.upper() in RULES:
            selected.add(part.upper())
        else:
            raise UnknownRuleError(f'unknown rule or family: {name}')
    return selected


def effective_rules(only: Iterable[str] | None = None,
                    exclude: Iterable[str] | None = None) -> list[str]:
    """Compute the rules to run: `--check` selects, `--exclude` subtracts."""
    selected = expand_selection(only) or set(RULES)
    removed = expand_selection(exclude)
    return sorted(selected - removed)


def check_all(ctx: LintContext,
              only: Iterable[str] | None = None,
              exclude: Iterable[str] | None = None,
              changed_paths: set[str] | None = None,
              removed_targets: set[str] | None = None,
              affected_notes: set[str] | None = None) -> list[Violation]:
    """Run the selected rules and return violations sorted by path then rule.

    Raises:
        UnknownRuleError: when the effective rule set is empty or a name is unknown.
    """
    rules = effective_rules(only, exclude)
    if not rules:
        raise UnknownRuleError('no_rules_to_run')

    violations: list[Violation] = []
    for rule_id in rules:
        violations.extend(RULE_FUNCTIONS[rule_id](ctx))

    if changed_paths is not None:
        removed = removed_targets or set()
        affected = affected_notes or set()
        filtered = []
        for violation in violations:
            if _touches_changed(violation.path, changed_paths):
                filtered.append(violation)
            elif violation.target and violation.target.casefold() in removed:
                # The target was deleted, renamed or retitled: the broken link is new
                # even if the note that contains it was not touched.
                filtered.append(violation)
            elif violation.rule == 'V-09' and violation.path in affected:
                # A note that lost its only outgoing link to a deleted/renamed target
                # becomes a new orphan. V-08 is kept by target, not by note: a
                # pre-existing broken link on a backlinker is not a new violation.
                filtered.append(violation)
        violations = filtered

    return sorted(violations, key=lambda v: (v.path, v.rule, v.line, v.message))


def _touches_changed(path: str, changed_paths: set[str]) -> bool:
    if path in changed_paths or path == '.':
        return True
    if os.path.basename(path) == '.gitkeep':
        folder = os.path.dirname(path)
        prefix = f'{folder}/' if folder else ''
        if any(changed.startswith(prefix) for changed in changed_paths):
            return True
    return any(changed.startswith(path.rstrip('/') + '/') for changed in changed_paths)


# `_tracked_or_all_files` is defined as a module function so `check_v13` can call it;
# bind it as a method for convenience.
LintContext._tracked_or_all_files = lambda self: _tracked_or_all_files(self)