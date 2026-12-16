"""Metadata query over the vault (FR-012, research.md §R2).

The flat frontmatter schema exists so metadata can be filtered and **aggregated**
without a database. `vault-lint list` is the mechanism: it reads the notes once
(the same `LintContext` the rules use), applies the requested filters and returns
both the matching notes and counts per dimension.

Why aggregation matters: "which client has how many open projects" is a question
the skill cannot answer with `grep` and a human reading the output. The counts are
computed over the *matched* set, so `--type project --status active` gives per-client
counts of active projects, not a global histogram.
"""

from collections import Counter
from typing import Any, Iterable

from .rules import LintContext, NoteFile

# Fields that may be filtered on. Kept explicit so a typo in a flag name is caught
# instead of silently returning everything.
FILTER_FIELDS = ('type', 'status', 'tag', 'client')

_AGGREGATE_LABELS = {
    'type': 'byType',
    'status': 'byStatus',
    'tag': 'byTag',
    'client': 'byClient',
}


def _split_filter(value: Iterable[str] | str | None) -> set[str]:
    """Normalise a filter value into a set of casefolded tokens."""
    if value is None:
        return set()
    if isinstance(value, str):
        parts = value.split(',')
    else:
        parts = value
    return {part.strip().casefold() for part in parts if part.strip()}


def _matches(note: NoteFile, filters: dict[str, set[str]]) -> bool:
    """All requested filters must match; within one filter, any value may match."""
    fm = note.frontmatter

    if filters['type']:
        note_type = fm.get('type')
        if not isinstance(note_type, str) or note_type.casefold() not in filters['type']:
            return False

    if filters['status']:
        status = fm.get('status')
        if not isinstance(status, str) or status.casefold() not in filters['status']:
            return False

    if filters['client']:
        client = fm.get('client')
        if not isinstance(client, str) or client.casefold() not in filters['client']:
            return False

    if filters['tag']:
        tags = fm.get('tags')
        if not isinstance(tags, list):
            return False
        present = {str(tag).casefold().lstrip('#') for tag in tags}
        if not present & filters['tag']:
            return False

    return True


def _record(rel: str, note: NoteFile) -> dict[str, Any]:
    fm = note.frontmatter
    tags = fm.get('tags')
    return {
        'path': rel,
        'title': note.title,
        'type': fm.get('type'),
        'status': fm.get('status'),
        'client': fm.get('client'),
        'privacy': fm.get('privacy'),
        'tags': [str(tag) for tag in tags] if isinstance(tags, list) else [],
        'created': fm.get('created'),
    }


def _aggregate(records: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Counts over the matched set, per dimension.

    A note without a value in a dimension does not contribute to that dimension's
    histogram; the total is always the length of the matched set.
    """
    by_type: Counter = Counter()
    by_status: Counter = Counter()
    by_tag: Counter = Counter()
    by_client: Counter = Counter()

    for record in records:
        if record['type']:
            by_type[record['type']] += 1
        if record['status']:
            by_status[record['status']] += 1
        if record['client']:
            by_client[record['client']] += 1
        for tag in record['tags']:
            by_tag[tag] += 1

    return {
        'byType': dict(sorted(by_type.items())),
        'byStatus': dict(sorted(by_status.items())),
        'byTag': dict(sorted(by_tag.items())),
        'byClient': dict(sorted(by_client.items())),
    }


def query_notes(ctx: LintContext,
                note_type: Iterable[str] | str | None = None,
                status: Iterable[str] | str | None = None,
                tag: Iterable[str] | str | None = None,
                client: Iterable[str] | str | None = None) -> dict[str, Any]:
    """Return matching notes and per-dimension aggregation counts.

    The result is JSON-ready: the caller decides whether to render it as text or
    hand it to an agent. No filtering argument means "all notes".
    """
    filters = {
        'type': _split_filter(note_type),
        'status': _split_filter(status),
        'tag': _split_filter(tag),
        'client': _split_filter(client),
    }

    records = [
        _record(rel, note)
        for rel, note in sorted(ctx.notes.items())
        if _matches(note, filters)
    ]

    return {
        'vault': ctx.vault_root,
        'filters': {name: sorted(values) for name, values in filters.items()},
        'count': len(records),
        'notes': records,
        'aggregates': _aggregate(records),
    }
