"""vault_lint - Vault linter for P.A.R.A. structured Obsidian vaults."""

from .frontmatter import (
    parse_frontmatter,
    validate_frontmatter,
    load_and_validate,
    FrontmatterError,
    ValidationError,
)
from .links import (
    WikiLinkResolver,
    LinkResolutionError,
    resolve_wikilinks,
    find_backlinks,
    find_orphans,
    check_duplicate_titles_aliases,
)

__all__ = [
    'parse_frontmatter',
    'validate_frontmatter',
    'load_and_validate',
    'FrontmatterError',
    'ValidationError',
    'WikiLinkResolver',
    'LinkResolutionError',
    'resolve_wikilinks',
    'find_backlinks',
    'find_orphans',
    'check_duplicate_titles_aliases',
]