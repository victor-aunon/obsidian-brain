"""Flat frontmatter parser and validator for the vault.

This module implements a deliberately restricted parser for the flat frontmatter
schema defined in contracts/note-schema.md. Only three value shapes are accepted:
- Bare scalars
- Inline lists: [item1, item2]
- Block lists: one - item per line

Nested mappings, anchors, aliases, type tags, and multi-document streams are
explicitly rejected with clear errors.
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Any


class FrontmatterError(ValueError):
    """Raised when frontmatter parsing fails due to format violations."""
    pass


class ValidationError(ValueError):
    """Raised when frontmatter validation against the schema fails."""
    pass


# Valid note types per the schema
VALID_TYPES = {'daily', 'project', 'area', 'resource', 'archive', 'moc'}

# Valid project statuses
VALID_STATUSES = {'active', 'dormant', 'done', 'archived', 'draft'}

# Valid privacy values
VALID_PRIVACY = {'sensitive'}

# Client slug pattern: lowercase alphanumeric, hyphens allowed, must start with alphanumeric
CLIENT_SLUG_PATTERN = re.compile(r'^[a-z0-9][a-z0-9-]*$')

# Date pattern: YYYY-MM-DD
DATE_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}$')

# Keys whose empty form defaults to an empty list rather than None
LIST_KEYS = {'tags', 'aliases'}

# Scalar value that may need quoting
SPECIAL_START_CHARS = set('-[{}>|&*!%@`#')
SPECIAL_CHARS = set(':[]{}#,')
UNQUOTED_SPECIAL_IN_SCALAR = SPECIAL_START_CHARS | {':', '#'}


def parse_frontmatter(content: str) -> tuple[dict[str, Any], str]:
    """Parse frontmatter from markdown content.

    Args:
        content: Full markdown file content.

    Returns:
        Tuple of (frontmatter_dict, body_content).

    Raises:
        FrontmatterError: If frontmatter is missing, malformed, or uses
            out-of-contract YAML features.
    """
    # Frontmatter must start at the very beginning
    if not content.startswith('---'):
        raise FrontmatterError('Frontmatter must start at the beginning of the file with ---')

    # Find the closing ---
    lines = content.splitlines()
    if len(lines) < 2:
        raise FrontmatterError('Frontmatter not closed')

    closing_idx = None
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == '---':
            closing_idx = i
            break

    if closing_idx is None:
        raise FrontmatterError('Frontmatter not closed (missing ending ---)')

    # Extract frontmatter lines (between the delimiters)
    fm_lines = lines[1:closing_idx]
    body_lines = lines[closing_idx + 1:]

    # Check for multi-document stream (additional --- after closing)
    remaining = '\n'.join(body_lines)
    if remaining.lstrip().startswith('---'):
        raise FrontmatterError('Multi-document streams are not allowed')

    # Parse the frontmatter
    fm_dict = _parse_fm_lines(fm_lines)

    body = '\n'.join(body_lines)
    return fm_dict, body


def _parse_fm_lines(lines: list[str]) -> dict[str, Any]:
    """Parse frontmatter lines into a dictionary.

    Only accepts:
    - key: value (bare scalar, quoted if needed)
    - key: [item1, item2] (inline list)
    - key: followed by indented - item lines (block list)

    Rejects:
    - Nested mappings (key: with indented key: value)
    - Anchors (&name) and aliases (*name)
    - Type tags (!!type)
    """
    result = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip empty lines and comments
        if not stripped or stripped.startswith('#'):
            i += 1
            continue

        # Match key: value (allow hyphenated keys per Constitution's extra-fields clause)
        match = re.match(r'^([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$', line)
        if not match:
            raise FrontmatterError(f'Invalid frontmatter line: {line}')

        key, value = match.group(1), match.group(2)

        # Check for anchors, aliases, type tags in the value
        if '&' in value and not (value.startswith('"') or value.startswith("'")):
            # Could be an anchor if not in quotes
            if re.search(r'&\w+', value):
                raise FrontmatterError('YAML anchors (&) are not allowed')

        if '*' in value and not (value.startswith('"') or value.startswith("'")):
            # Could be an alias
            if re.search(r'\*\w+', value):
                raise FrontmatterError('YAML aliases (*) are not allowed')

        if '!!' in value:
            raise FrontmatterError('YAML type tags (!!) are not allowed')

        # Determine value type
        if value.startswith('[') and value.endswith(']'):
            # Inline list
            inner = value[1:-1].strip()
            if inner == '':
                result[key] = []
            else:
                # Split by comma, respecting quoted strings
                items = _split_inline_list(inner)
                result[key] = items
        elif value.strip() == '':
            # Empty value - could be start of block list, nested mapping, or empty field.
            # Look ahead to the next non-empty, non-comment line.
            j = i + 1
            while j < len(lines) and (not lines[j].strip() or lines[j].strip().startswith('#')):
                j += 1
            if j < len(lines):
                next_line = lines[j]
                next_stripped = next_line.lstrip()
                indent = len(next_line) - len(next_stripped)
                if next_stripped.startswith('- '):
                    items, new_i = _parse_block_list(lines, j)
                    result[key] = items
                    i = new_i
                elif indent > 0 and ':' in next_stripped:
                    raise FrontmatterError('Nested mappings are not allowed')
                else:
                    result[key] = [] if key in LIST_KEYS else None
            else:
                result[key] = [] if key in LIST_KEYS else None
        else:
            # Bare scalar - strip quotes if present
            scalar = _parse_scalar(value)
            result[key] = scalar

        i += 1

    return result


def _split_inline_list(inner: str) -> list[str]:
    """Split inline list content by comma, respecting quoted strings."""
    items = []
    current = []
    in_quotes = False
    quote_char = None

    for char in inner:
        if char in ('"', "'") and not in_quotes:
            in_quotes = True
            quote_char = char
        elif char == quote_char and in_quotes:
            in_quotes = False
            quote_char = None
        elif char == ',' and not in_quotes:
            items.append(''.join(current).strip())
            current = []
            continue
        current.append(char)

    if current:
        items.append(''.join(current).strip())

    # Strip quotes from each item
    return [_parse_scalar(item) for item in items]


def _parse_scalar(value: str) -> str:
    """Parse a scalar value, stripping surrounding quotes if present."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def _parse_block_list(lines: list[str], start_idx: int) -> tuple[list[str], int]:
    """Parse a block list starting at start_idx.

    Returns (items, last_index_processed).
    """
    items = []
    i = start_idx
    base_indent = None

    while i < len(lines):
        line = lines[i]
        stripped = line.lstrip()

        if not stripped.startswith('- '):
            break

        if base_indent is None:
            base_indent = len(line) - len(stripped)

        # Check consistent indentation
        current_indent = len(line) - len(stripped)
        if current_indent != base_indent:
            raise FrontmatterError(f'Inconsistent indentation in block list at line {i + 1}')

        item = stripped[2:].strip()  # Remove '- '
        # Check for nested mapping (key: value after dash)
        if ':' in item and not (item.startswith('"') or item.startswith("'")):
            # This looks like a nested mapping
            raise FrontmatterError('Nested mappings in block lists are not allowed')

        items.append(_parse_scalar(item))
        i += 1

    return items, i - 1


def validate_frontmatter(fm: dict[str, Any], path: str) -> list[str]:
    """Validate frontmatter against the note schema.

    Args:
        fm: Parsed frontmatter dictionary.
        path: File path for error context.

    Returns:
        List of error messages (empty if valid).
    """
    errors = []

    # Required fields for all notes
    required = ['title', 'created', 'type', 'tags']
    for field in required:
        if field not in fm or fm[field] is None:
            errors.append(f'{path}: missing required field `{field}`')
            # Don't continue validation for missing required fields
            return errors

    # Title: non-empty string
    if not isinstance(fm['title'], str) or not fm['title'].strip():
        errors.append(f'{path}: `title` must be a non-empty string')

    # Created: YYYY-MM-DD, not in future
    created = fm['created']
    if not isinstance(created, str) or not DATE_PATTERN.match(created):
        errors.append(f'{path}: `created` date must be YYYY-MM-DD format')
    else:
        try:
            created_date = date.fromisoformat(created)
            if created_date > date.today():
                errors.append(f'{path}: `created` date cannot be in the future')
        except ValueError:
            errors.append(f'{path}: `created` date is not a valid calendar date')

    # Type: valid enum
    note_type = fm['type']
    if not isinstance(note_type, str) or note_type not in VALID_TYPES:
        errors.append(f'{path}: `type` must be one of {sorted(VALID_TYPES)}')

    # Tags: list, non-empty unless daily
    tags = fm['tags']
    if not isinstance(tags, list):
        errors.append(f'{path}: `tags` must be a list')
    elif len(tags) == 0 and note_type != 'daily':
        errors.append(f'{path}: `tags` cannot be empty for type `{note_type}` (only daily notes may have empty tags)')
    else:
        for i, tag in enumerate(tags):
            if not isinstance(tag, str):
                errors.append(f'{path}: `tags[{i}]` must be a string')

    # Aliases: optional list, unique vault-wide (checked by V-10)
    if 'aliases' in fm and fm['aliases'] is not None:
        aliases = fm['aliases']
        if not isinstance(aliases, list):
            errors.append(f'{path}: `aliases` must be a list')
        else:
            for i, alias in enumerate(aliases):
                if not isinstance(alias, str):
                    errors.append(f'{path}: `aliases[{i}]` must be a string')

    # Status: required for project, valid enum
    if note_type == 'project':
        if 'status' not in fm or fm['status'] is None:
            errors.append(f'{path}: `status` is required for type `project`')
        else:
            status = fm['status']
            if not isinstance(status, str) or status not in VALID_STATUSES:
                errors.append(f'{path}: `status` must be one of {sorted(VALID_STATUSES)}')
    elif 'status' in fm and fm['status'] is not None:
        # Status present but not a project - warn but don't error (permissive)
        pass

    # Client: optional slug
    if 'client' in fm and fm['client'] is not None:
        client = fm['client']
        if not isinstance(client, str):
            errors.append(f'{path}: `client` must be a string')
        elif not CLIENT_SLUG_PATTERN.match(client):
            errors.append(f'{path}: `client` slug must match ^[a-z0-9][a-z0-9-]*$')

    # Privacy: optional, valid enum
    if 'privacy' in fm and fm['privacy'] is not None:
        privacy = fm['privacy']
        if not isinstance(privacy, str) or privacy not in VALID_PRIVACY:
            errors.append(f'{path}: `privacy` must be one of {sorted(VALID_PRIVACY)}')

    return errors


def load_and_validate(path: str) -> tuple[dict[str, Any], str, list[str]]:
    """Load a markdown file, parse frontmatter, and validate.

    Args:
        path: Path to markdown file.

    Returns:
        Tuple of (frontmatter_dict, body, errors_list).
    """
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    fm, body = parse_frontmatter(content)
    errors = validate_frontmatter(fm, path)
    return fm, body, errors