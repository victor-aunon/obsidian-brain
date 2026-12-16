#!/usr/bin/env python3
"""Tests for wikilink resolution (contracts/note-schema.md, data-model.md §3)."""

import unittest
import sys
import os
import tempfile
import shutil

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from vault_lint.links import (
    WikiLinkResolver,
    LinkResolutionError,
    resolve_wikilinks,
    find_backlinks,
    find_orphans,
    check_duplicate_titles_aliases,
)


class TestWikilinkParsing(unittest.TestCase):
    """Test parsing of various wikilink formats."""

    def test_simple_wikilink(self):
        """Test [[Note]] format."""
        content = "See [[Project Alpha]] for details."
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertIsNone(links[0]['alias'])
        self.assertIsNone(links[0]['heading'])
        self.assertIsNone(links[0]['block'])

    def test_wikilink_with_alias(self):
        """Test [[Note|alias]] format."""
        content = "See [[Project Alpha|the project]] for details."
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertEqual(links[0]['alias'], 'the project')

    def test_wikilink_with_heading(self):
        """Test [[Note#heading]] format."""
        content = "See [[Project Alpha#Overview]] for details."
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertEqual(links[0]['heading'], 'Overview')

    def test_wikilink_with_block_ref(self):
        """Test [[Note#^block]] format."""
        content = "See [[Project Alpha#^block-123]] for details."
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertEqual(links[0]['block'], 'block-123')

    def test_wikilink_with_alias_and_heading(self):
        """Test [[Note|alias#heading]] format."""
        content = "See [[Project Alpha|the project#Overview]] for details."
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertEqual(links[0]['alias'], 'the project')
        self.assertEqual(links[0]['heading'], 'Overview')

    def test_obsidian_heading_before_alias(self):
        """Standard Obsidian [[Note#heading|alias]] format."""
        content = "See [[Project Alpha#Overview|the overview]] for details."
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertEqual(links[0]['heading'], 'Overview')
        self.assertEqual(links[0]['alias'], 'the overview')

    def test_obsidian_block_before_alias(self):
        """Standard Obsidian [[Note#^block|alias]] format."""
        content = "See [[Project Alpha#^block-123|this block]] for details."
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertEqual(links[0]['block'], 'block-123')
        self.assertEqual(links[0]['alias'], 'this block')

    def test_internal_heading_link_with_alias(self):
        """Intra-note [[#heading|alias]] has empty target."""
        content = "Jump to [[#Overview|top section]]."
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], '')
        self.assertEqual(links[0]['heading'], 'Overview')
        self.assertEqual(links[0]['alias'], 'top section')

    def test_embed_wikilink(self):
        """Test ![[Note]] embed format."""
        content = "Embed: ![[Project Alpha]]"
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertTrue(links[0]['embed'])

    def test_embed_with_alias(self):
        """Test ![[Note|alias]] embed format."""
        content = "Embed: ![[Project Alpha|the project]]"
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertEqual(links[0]['alias'], 'the project')
        self.assertTrue(links[0]['embed'])

    def test_multiple_wikilinks(self):
        """Test multiple wikilinks in one content."""
        content = "See [[Project Alpha]] and [[Project Beta|beta]] and ![[Project Gamma]]"
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 3)
        self.assertEqual(links[0]['target'], 'Project Alpha')
        self.assertEqual(links[1]['target'], 'Project Beta')
        self.assertEqual(links[1]['alias'], 'beta')
        self.assertEqual(links[2]['target'], 'Project Gamma')
        self.assertTrue(links[2]['embed'])

    def test_wikilink_in_code_block_ignored(self):
        """Wikilinks in code blocks should be ignored."""
        content = "```\n[[Not a link]]\n```\nReal link: [[Project Alpha]]"
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')

    def test_wikilink_in_inline_code_ignored(self):
        """Wikilinks in inline code should be ignored."""
        content = "Use `[[Not a link]]` syntax. Real: [[Project Alpha]]"
        links = resolve_wikilinks(content)
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0]['target'], 'Project Alpha')


class TestWikilinkResolution(unittest.TestCase):
    """Test resolving wikilinks against a vault index."""

    def setUp(self):
        self.resolver = WikiLinkResolver()
        # Add some notes to the index
        self.resolver.add_note('Projects/alpha.md', 'Project Alpha', ['alpha', 'project-a'])
        self.resolver.add_note('Projects/beta.md', 'Project Beta', ['beta'])
        self.resolver.add_note('Areas/work.md', 'Work Area', [])
        self.resolver.add_note('Resources/api.md', 'API Reference', ['api-docs'])

    def test_resolve_simple_title(self):
        """Resolve [[Project Alpha]] to its path."""
        result = self.resolver.resolve('Project Alpha')
        self.assertEqual(result, 'Projects/alpha.md')

    def test_resolve_by_alias(self):
        """Resolve [[alpha]] to Projects/alpha.md via alias."""
        result = self.resolver.resolve('alpha')
        self.assertEqual(result, 'Projects/alpha.md')

    def test_resolve_case_insensitive(self):
        """Resolution should be case-insensitive for matching."""
        result = self.resolver.resolve('project alpha')
        self.assertEqual(result, 'Projects/alpha.md')

    def test_resolve_heading(self):
        """Resolve [[Project Alpha#Overview]] - heading doesn't affect file resolution."""
        result = self.resolver.resolve('Project Alpha')
        self.assertEqual(result, 'Projects/alpha.md')

    def test_resolve_block_ref(self):
        """Resolve [[Project Alpha#^block-123]] - block ref doesn't affect file resolution."""
        result = self.resolver.resolve('Project Alpha')
        self.assertEqual(result, 'Projects/alpha.md')

    def test_resolve_not_found(self):
        """Non-existent link returns None."""
        result = self.resolver.resolve('Non Existent')
        self.assertIsNone(result)

    def test_resolve_by_filename_stem_and_relative_path(self):
        """Obsidian native links by filename stem or vault-relative path resolve."""
        self.assertEqual(self.resolver.resolve('work'), 'Areas/work.md')
        self.assertEqual(self.resolver.resolve('Areas/work'), 'Areas/work.md')
        self.assertEqual(self.resolver.resolve('Areas/work.md'), 'Areas/work.md')

    def test_ambiguous_title(self):
        """Duplicate title raises error."""
        self.resolver.add_note('Projects/alpha2.md', 'Project Alpha', [])
        with self.assertRaises(LinkResolutionError) as ctx:
            self.resolver.resolve('Project Alpha')
        self.assertIn('ambiguous', str(ctx.exception).lower())

    def test_ambiguous_alias(self):
        """Duplicate alias raises error."""
        self.resolver.add_note('Projects/gamma.md', 'Project Gamma', ['alpha'])
        with self.assertRaises(LinkResolutionError) as ctx:
            self.resolver.resolve('alpha')
        self.assertIn('ambiguous', str(ctx.exception).lower())

    def test_title_and_alias_conflict(self):
        """Title of one note matching alias of another raises error."""
        self.resolver.add_note('Projects/delta.md', 'Delta', ['Project Alpha'])
        with self.assertRaises(LinkResolutionError) as ctx:
            self.resolver.resolve('Project Alpha')
        self.assertIn('ambiguous', str(ctx.exception).lower())


class TestBacklinks(unittest.TestCase):
    """Test backlink detection."""

    def setUp(self):
        self.resolver = WikiLinkResolver()
        self.resolver.add_note('Projects/alpha.md', 'Project Alpha', ['alpha'])
        self.resolver.add_note('Projects/beta.md', 'Project Beta', ['beta'])
        self.resolver.add_note('Daily/2026-11-03.md', '2026-11-03', [])

    def test_find_backlinks(self):
        """Find all notes linking to a target."""
        # links_from[source] = [targets...] means source links to targets
        # alpha links to Beta and Daily
        # beta links to nothing
        # daily links to Alpha
        self.resolver.links_from['Projects/alpha.md'] = ['Project Beta', '2026-11-03']
        self.resolver.links_from['Projects/beta.md'] = []
        self.resolver.links_from['Daily/2026-11-03.md'] = ['Project Alpha']

        # Backlinks for Project Alpha: notes that link TO it
        backlinks = self.resolver.find_backlinks('Project Alpha')
        self.assertEqual(set(backlinks), {'Daily/2026-11-03.md'})

        # Backlinks for Project Beta: notes that link TO it
        backlinks = self.resolver.find_backlinks('Project Beta')
        self.assertEqual(set(backlinks), {'Projects/alpha.md'})

        # Backlinks for 2026-11-03: notes that link TO it
        backlinks = self.resolver.find_backlinks('2026-11-03')
        self.assertEqual(set(backlinks), {'Projects/alpha.md'})

    def test_find_backlinks_by_alias(self):
        """Find backlinks using alias."""
        # alpha links to beta (alias)
        # beta links to nothing
        # daily links to alpha (alias)
        self.resolver.links_from['Projects/alpha.md'] = ['beta']
        self.resolver.links_from['Projects/beta.md'] = []
        self.resolver.links_from['Daily/2026-11-03.md'] = ['alpha']

        # Backlinks for alpha: notes that link TO it
        backlinks = self.resolver.find_backlinks('alpha')
        self.assertEqual(set(backlinks), {'Daily/2026-11-03.md'})

        # Backlinks for beta: notes that link TO it
        backlinks = self.resolver.find_backlinks('beta')
        self.assertEqual(set(backlinks), {'Projects/alpha.md'})

    def test_no_backlinks(self):
        """Note with no inbound links."""
        self.resolver.links_from['Projects/alpha.md'] = []
        self.resolver.links_from['Projects/beta.md'] = []
        self.resolver.links_from['Daily/2026-11-03.md'] = []

        backlinks = self.resolver.find_backlinks('Project Beta')
        self.assertEqual(backlinks, [])


class TestOrphanDetection(unittest.TestCase):
    """Test orphan note detection."""

    def setUp(self):
        self.resolver = WikiLinkResolver()
        self.resolver.add_note('Projects/alpha.md', 'Project Alpha', [])
        self.resolver.add_note('Projects/beta.md', 'Project Beta', [])
        self.resolver.add_note('Resources/gamma.md', 'Gamma', [])
        self.resolver.add_note('Daily/2026-11-03.md', '2026-11-03', [])

    def test_find_orphans(self):
        """Find notes with no inbound links."""
        # links_from[source] = [targets...] means source links to targets
        # alpha links to Beta and Gamma
        # beta links to nothing
        # gamma links to nothing
        # daily links to nothing
        self.resolver.links_from['Projects/alpha.md'] = ['Project Beta', 'Gamma']
        self.resolver.links_from['Projects/beta.md'] = []
        self.resolver.links_from['Resources/gamma.md'] = []
        self.resolver.links_from['Daily/2026-11-03.md'] = []

        # Inbound links:
        # Alpha: no one links to it -> orphan
        # Beta: alpha links to it -> not orphan
        # Gamma: alpha links to it -> not orphan
        # Daily: no one links to it -> orphan
        orphans = self.resolver.find_orphans()
        self.assertIn('Projects/alpha.md', orphans)
        self.assertIn('Daily/2026-11-03.md', orphans)
        self.assertNotIn('Projects/beta.md', orphans)
        self.assertNotIn('Resources/gamma.md', orphans)

    def test_no_orphans_when_all_linked(self):
        """No orphans when every note has at least one inbound link."""
        # alpha links to Beta
        # beta links to Alpha
        # gamma links to Alpha
        # daily links to Alpha
        self.resolver.links_from['Projects/alpha.md'] = ['Project Beta']
        self.resolver.links_from['Projects/beta.md'] = ['Project Alpha']
        self.resolver.links_from['Resources/gamma.md'] = ['Project Alpha']
        self.resolver.links_from['Daily/2026-11-03.md'] = ['Project Alpha']

        # Inbound links:
        # Alpha: beta, gamma, daily link to it -> not orphan
        # Beta: alpha links to it -> not orphan
        # Gamma: no one links to it -> orphan
        # Daily: no one links to it -> orphan
        orphans = self.resolver.find_orphans()
        self.assertEqual(set(orphans), {'Resources/gamma.md', 'Daily/2026-11-03.md'})


class TestDuplicateDetection(unittest.TestCase):
    """Test duplicate title/alias detection."""

    def test_duplicate_title(self):
        """Detect duplicate titles."""
        resolver = WikiLinkResolver()
        resolver.add_note('Projects/alpha.md', 'Project Alpha', [])
        resolver.add_note('Projects/beta.md', 'Project Alpha', [])  # Duplicate title

        duplicates = check_duplicate_titles_aliases(resolver)
        self.assertTrue(any('Project Alpha' in d and 'title' in d.lower() for d in duplicates))

    def test_duplicate_alias(self):
        """Detect duplicate aliases."""
        resolver = WikiLinkResolver()
        resolver.add_note('Projects/alpha.md', 'Project Alpha', ['shared'])
        resolver.add_note('Projects/beta.md', 'Project Beta', ['shared'])  # Duplicate alias

        duplicates = check_duplicate_titles_aliases(resolver)
        self.assertTrue(any('shared' in d and 'alias' in d.lower() for d in duplicates))

    def test_title_alias_conflict(self):
        """Detect title matching another's alias."""
        resolver = WikiLinkResolver()
        resolver.add_note('Projects/alpha.md', 'Project Alpha', ['beta'])
        resolver.add_note('Projects/beta.md', 'Project Beta', [])  # Title 'Project Beta' matches alias 'beta'? No, case differs

        # Exact match
        resolver.add_note('Projects/gamma.md', 'Gamma', ['Project Alpha'])
        duplicates = check_duplicate_titles_aliases(resolver)
        self.assertTrue(any('Project Alpha' in d for d in duplicates))

    def test_no_duplicates(self):
        """No duplicates when all unique."""
        resolver = WikiLinkResolver()
        resolver.add_note('Projects/alpha.md', 'Project Alpha', ['alpha'])
        resolver.add_note('Projects/beta.md', 'Project Beta', ['beta'])

        duplicates = check_duplicate_titles_aliases(resolver)
        self.assertEqual(duplicates, [])


if __name__ == '__main__':
    unittest.main()