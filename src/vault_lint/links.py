"""Wikilink resolution and link analysis for the vault.

This module handles:
- Parsing wikilinks in various formats: [[Note]], [[Note|alias]], [[Note#heading]], [[Note#^block]], ![[Note]]
- Single-pass index building of titles and aliases
- Link resolution with ambiguity detection
- Backlink computation
- Orphan detection
- Duplicate title/alias detection
"""

import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


class LinkResolutionError(ValueError):
    """Raised when a wikilink cannot be uniquely resolved."""
    pass


@dataclass
class WikiLink:
    """A parsed wikilink."""
    target: str           # The note title or alias being linked
    alias: str | None = None    # Optional display alias
    heading: str | None = None  # Optional heading reference (#heading)
    block: str | None = None    # Optional block reference (#^block)
    embed: bool = False         # True for ![[...]] embeds
    raw: str = ''               # Original matched text

    def __str__(self) -> str:
        parts = [self.target]
        if self.alias:
            parts.append(f'|{self.alias}')
        if self.heading:
            parts.append(f'#{self.heading}')
        if self.block:
            parts.append(f'#^{self.block}')
        prefix = '!' if self.embed else ''
        inner = ''.join(parts)
        return f'{prefix}[[{inner}]]'


@dataclass
class NoteIndexEntry:
    """An entry in the note index."""
    path: str
    title: str
    aliases: list[str] = field(default_factory=list)


class WikiLinkResolver:
    """Single-pass index builder and resolver for wikilinks."""

    def __init__(self):
        self.notes: dict[str, NoteIndexEntry] = {}  # path -> NoteIndexEntry
        # Maps lowercased title/alias/stem -> list of (original_label, path)
        self.title_index: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.alias_index: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.stem_index: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.path_index: dict[str, str] = {}
        self.links_from: dict[str, list[str]] = defaultdict(list)  # source_path -> [target_titles]
        self.links_to: dict[str, list[str]] = defaultdict(list)    # target_title_lower -> [source_paths]
        self._links_to_built = False

    def add_note(self, path: str, title: str, aliases: list[str] | None = None) -> None:
        """Add a note to the index.

        Args:
            path: Relative path from vault root.
            title: Note title (from frontmatter or H1).
            aliases: List of aliases from frontmatter.
        """
        aliases = aliases or []
        entry = NoteIndexEntry(path=path, title=title, aliases=aliases)
        self.notes[path] = entry

        # Index by title (case-insensitive, but store original for error messages)
        self.title_index[title.lower()].append((title, path))

        # Index by aliases (case-insensitive, but store original for error messages)
        for alias in aliases:
            self.alias_index[alias.lower()].append((alias, path))

        # Index by vault-relative path and filename stem (Obsidian native resolution)
        norm_path = path.replace('\\', '/').lstrip('/')
        no_ext = norm_path[:-3] if norm_path.lower().endswith('.md') else norm_path
        stem = os.path.basename(no_ext)
        self.path_index[norm_path.lower()] = path
        self.path_index[no_ext.lower()] = path
        if stem:
            self.stem_index[stem.lower()].append((stem, path))

    def _ensure_links_to_built(self) -> None:
        """Build reverse link index from links_from if not already built."""
        if self._links_to_built:
            return
        self.links_to.clear()
        for source_path, targets in self.links_from.items():
            for target in targets:
                self.links_to[target.lower()].append(source_path)
        self._links_to_built = True

    def build_link_graph(self, vault_root: str,
                         contents: dict[str, str] | None = None) -> None:
        """Build the link graph by scanning all notes for wikilinks.

        Args:
            vault_root: Absolute path to vault root.
            contents: Optional pre-read note contents keyed by relative path. Passing
                this avoids a second read of every file — the linter reads each note
                once and hands the text over (performance contract: one pass).
        """
        self.links_from.clear()
        self.links_to.clear()
        self._links_to_built = True

        for path, entry in self.notes.items():
            content = None
            if contents is not None:
                content = contents.get(path)
            if content is None:
                full_path = f'{vault_root}/{path}' if not path.startswith('/') else path
                try:
                    with open(full_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                except (OSError, UnicodeDecodeError):
                    continue

            # Extract wikilinks
            links = resolve_wikilinks(content)
            targets = []
            for link in links:
                target = link['target']
                targets.append(target)
                # Record reverse link
                self.links_to[target.lower()].append(path)

            self.links_from[path] = targets

    def resolve(self, target: str) -> str | None:
        """Resolve a link target to a note path.

        Args:
            target: The link target (title or alias).

        Returns:
            The resolved note path, or None if not found.

        Raises:
            LinkResolutionError: If the target is ambiguous (matches multiple notes).
        """
        target_lower = target.lower()
        target_norm = target.replace('\\', '/').lstrip('/').lower()

        if target_norm in self.path_index:
            return self.path_index[target_norm]

        # Check titles first
        title_matches = self.title_index.get(target_lower, [])
        # Check aliases
        alias_matches = self.alias_index.get(target_lower, [])

        all_matches = title_matches + alias_matches

        if not all_matches:
            all_matches = self.stem_index.get(target_lower, [])

        if not all_matches:
            return None

        if len(all_matches) > 1:
            # Check if they're actually the same file (shouldn't happen but be safe)
            unique_paths = set(path for _, path in all_matches)
            if len(unique_paths) > 1:
                # Use original case from first match for error message
                orig_target = all_matches[0][0]
                raise LinkResolutionError(
                    f'Ambiguous link target "{orig_target}" matches: {", ".join(sorted(unique_paths))}'
                )

        return all_matches[0][1]

    def find_backlinks(self, target: str) -> list[str]:
        """Find all notes that link to the given target.

        Args:
            target: The link target (title or alias).

        Returns:
            List of source note paths that link to the target.
        """
        self._ensure_links_to_built()
        target_lower = target.lower()
        return self.links_to.get(target_lower, []).copy()

    def find_orphans(self) -> list[str]:
        """Find notes with no inbound links.

        Returns:
            List of note paths that have no backlinks.
        """
        self._ensure_links_to_built()
        orphans = []
        for path in self.notes:
            entry = self.notes[path]
            has_backlinks = False

            # Check by title
            if self.links_to.get(entry.title.lower()):
                has_backlinks = True

            # Check by aliases
            for alias in entry.aliases:
                if self.links_to.get(alias.lower()):
                    has_backlinks = True
                    break

            # Check by filename stem and relative path
            if not has_backlinks:
                norm_path = path.replace('\\', '/').lstrip('/')
                no_ext = norm_path[:-3] if norm_path.lower().endswith('.md') else norm_path
                stem = os.path.basename(no_ext)
                for candidate in (stem.lower(), no_ext.lower(), norm_path.lower()):
                    if candidate and self.links_to.get(candidate):
                        has_backlinks = True
                        break

            if not has_backlinks:
                orphans.append(path)

        return orphans

    def check_duplicates(self) -> list[str]:
        """Check for duplicate titles and aliases.

        Returns:
            List of error messages describing duplicates.
        """
        errors = []

        # Check duplicate titles
        for title_lower, entries in self.title_index.items():
            if len(entries) > 1:
                orig_title = entries[0][0]
                paths = [p for _, p in entries]
                errors.append(f'Duplicate title "{orig_title}": {", ".join(sorted(paths))}')

        # Check duplicate aliases
        for alias_lower, entries in self.alias_index.items():
            if len(entries) > 1:
                orig_alias = entries[0][0]
                paths = [p for _, p in entries]
                errors.append(f'Duplicate alias "{orig_alias}": {", ".join(sorted(paths))}')

        # Check title-alias conflicts
        for title_lower, title_entries in self.title_index.items():
            alias_entries = self.alias_index.get(title_lower, [])
            if alias_entries:
                all_paths = set(p for _, p in title_entries + alias_entries)
                if len(all_paths) > 1:
                    orig_title = title_entries[0][0]
                    errors.append(
                        f'Title "{orig_title}" conflicts with alias on: {", ".join(sorted(all_paths))}'
                    )

        return errors


# Regex for wikilinks
# Matches: [[target]], [[target|alias]], [[target#heading]], [[target#^block]], ![[target]]
# Does not match inside code blocks or inline code
WIKILINK_PATTERN = re.compile(
    r'(?<!`)'                    # Not preceded by backtick
    r'(?<!\\)'                   # Not escaped
    r'(!?)'                      # Optional ! for embed
    r'\[\[([^\]]+)\]\]'          # [[content]]
    r'(?!`)'                     # Not followed by backtick
)


def resolve_wikilinks(content: str) -> list[dict[str, Any]]:
    """Extract all wikilinks from markdown content.

    Args:
        content: Markdown content to scan.

    Returns:
        List of dicts with keys: target, alias, heading, block, embed, raw.
    """
    # First, mask code blocks and inline code
    masked_content, code_blocks = _mask_code(content)

    links = []
    for match in WIKILINK_PATTERN.finditer(masked_content):
        embed = bool(match.group(1))
        inner = match.group(2)

        # Parse inner content: target|alias#heading#^block
        link = _parse_wikilink_inner(inner)
        link['embed'] = embed
        link['raw'] = match.group(0)
        links.append(link)

    return links


def _mask_code(content: str) -> tuple[str, list[str]]:
    """Mask code blocks and inline code to avoid matching wikilinks inside them.

    Returns:
        Tuple of (masked_content, code_blocks_list).
    """
    code_blocks = []
    masked = content

    # Mask fenced code blocks
    def replace_fenced(match):
        code_blocks.append(match.group(0))
        return f'<<<CODE_BLOCK_{len(code_blocks)-1}>>>'

    masked = re.sub(r'```[\s\S]*?```', replace_fenced, masked)

    # Mask inline code
    def replace_inline(match):
        code_blocks.append(match.group(0))
        return f'<<<INLINE_CODE_{len(code_blocks)-1}>>>'

    masked = re.sub(r'`[^`]+`', replace_inline, masked)

    return masked, code_blocks


def _split_anchor(text: str, result: dict[str, Any]) -> str:
    """Split `#heading` or `#^block` from `text`, populating `result`."""
    if '#' not in text:
        return text.strip()
    before, after_hash = text.split('#', 1)
    if after_hash.startswith('^'):
        result['block'] = after_hash[1:]
    else:
        result['heading'] = after_hash
    return before.strip()


def _parse_wikilink_inner(inner: str) -> dict[str, Any]:
    """Parse the inner content of a wikilink.

    Supports standard Obsidian formats (`[[target#heading|alias]]`,
    `[[target#^block|alias]]`, `[[#heading|alias]]`) as well as
    `[[target|alias]]`, `[[target#heading]]`, `[[target#^block]]`,
    and legacy `[[target|alias#heading]]`.
    """
    result = {'target': '', 'alias': None, 'heading': None, 'block': None}

    if '|' in inner:
        target_part, alias_part = inner.split('|', 1)
        alias_part = alias_part.strip()
        if '#' in target_part:
            result['target'] = _split_anchor(target_part, result)
            result['alias'] = alias_part
        elif '#' in alias_part:
            result['target'] = target_part.strip()
            result['alias'] = _split_anchor(alias_part, result)
        else:
            result['target'] = target_part.strip()
            result['alias'] = alias_part
    else:
        result['target'] = _split_anchor(inner, result)

    return result


def find_backlinks(resolver: WikiLinkResolver, target: str) -> list[str]:
    """Find all notes linking to target (convenience function)."""
    return resolver.find_backlinks(target)


def find_orphans(resolver: WikiLinkResolver) -> list[str]:
    """Find all orphan notes (convenience function)."""
    return resolver.find_orphans()


def check_duplicate_titles_aliases(resolver: WikiLinkResolver) -> list[str]:
    """Check for duplicate titles and aliases (convenience function)."""
    return resolver.check_duplicates()