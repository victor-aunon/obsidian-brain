#!/usr/bin/env python3
"""Tests for the flat frontmatter parser (contracts/note-schema.md)."""

import unittest
import sys
import os

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from vault_lint.frontmatter import (
    parse_frontmatter,
    FrontmatterError,
    validate_frontmatter,
    ValidationError,
)


class TestFrontmatterParsing(unittest.TestCase):
    """Test parsing of valid frontmatter formats."""

    def test_bare_scalar(self):
        """Test parsing of bare scalar values."""
        content = """---
title: Simple Title
created: 2026-11-03
type: project
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['title'], 'Simple Title')
        self.assertEqual(fm['created'], '2026-11-03')
        self.assertEqual(fm['type'], 'project')
        self.assertEqual(body.strip(), 'Body')

    def test_scalar_with_colon_needs_quotes(self):
        """Scalars containing ':' must be quoted."""
        content = """---
title: "Title: With Colon"
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['title'], 'Title: With Colon')

    def test_scalar_with_special_start_needs_quotes(self):
        """Scalars starting with special chars must be quoted."""
        content = """---
title: "- starts with dash"
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['title'], '- starts with dash')

    def test_inline_list(self):
        """Test parsing of inline list syntax."""
        content = """---
tags: [cliente, onboarding, urgente]
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['tags'], ['cliente', 'onboarding', 'urgente'])

    def test_inline_list_with_spaces(self):
        """Inline lists can have spaces after commas."""
        content = """---
tags: [cliente, onboarding, urgente]
aliases: [Name One, Name Two]
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['tags'], ['cliente', 'onboarding', 'urgente'])
        self.assertEqual(fm['aliases'], ['Name One', 'Name Two'])

    def test_block_list(self):
        """Test parsing of block list syntax."""
        content = """---
tags:
  - cliente
  - onboarding
  - urgente
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['tags'], ['cliente', 'onboarding', 'urgente'])

    def test_block_list_with_indentation(self):
        """Block lists use consistent indentation."""
        content = """---
aliases:
  - Alternative Name
  - Another Name
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['aliases'], ['Alternative Name', 'Another Name'])

    def test_mixed_scalar_and_lists(self):
        """Test a full frontmatter with all value types."""
        content = """---
title: Test Project
created: 2026-11-03
type: project
tags: [cliente, onboarding]
aliases:
  - Project Alpha
  - PA
status: active
client: acme
---
# Test Project

Body content here."""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['title'], 'Test Project')
        self.assertEqual(fm['created'], '2026-11-03')
        self.assertEqual(fm['type'], 'project')
        self.assertEqual(fm['tags'], ['cliente', 'onboarding'])
        self.assertEqual(fm['aliases'], ['Project Alpha', 'PA'])
        self.assertEqual(fm['status'], 'active')
        self.assertEqual(fm['client'], 'acme')
        self.assertIn('# Test Project', body)

    def test_empty_block_list(self):
        """Empty block list is allowed (only for daily notes per contract)."""
        content = """---
tags:
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['tags'], [])

    def test_empty_inline_list(self):
        """Empty inline list is allowed."""
        content = """---
tags: []
---
Body"""
        fm, body = parse_frontmatter(content)
        self.assertEqual(fm['tags'], [])

    def test_empty_field_before_another_top_level_key(self):
        """Obsidian Properties leaves empty keys blank above sibling keys."""
        content = """---
title: Test
created: 2026-11-03
type: resource
tags: [a]
aliases:
client: acme
---
Body"""
        fm, _ = parse_frontmatter(content)
        self.assertEqual(fm['aliases'], [])
        self.assertEqual(fm['client'], 'acme')

    def test_empty_optional_scalar_at_end_is_none(self):
        """An empty scalar key at the end of frontmatter must not become a list."""
        content = """---
title: Test
created: 2026-11-03
type: resource
tags: [a]
client:
---
Body"""
        fm, _ = parse_frontmatter(content)
        self.assertIsNone(fm['client'])
        self.assertEqual(validate_frontmatter(fm, 'Resources/test.md'), [])

    def test_hyphenated_extra_key_allowed(self):
        """Constitution allows extra flat keys, including standard hyphenated names."""
        content = """---
title: Test
created: 2026-11-03
type: resource
tags: [a]
source-url: "https://example.com"
---
Body"""
        fm, _ = parse_frontmatter(content)
        self.assertEqual(fm['source-url'], 'https://example.com')

    def test_no_frontmatter_raises_error(self):
        """Content without frontmatter delimiter raises error."""
        content = "# Just a heading\n\nBody"
        with self.assertRaises(FrontmatterError):
            parse_frontmatter(content)

    def test_frontmatter_not_at_start_raises_error(self):
        """Frontmatter must be at the very start (no BOM, no blank line)."""
        content = "\n---\ntitle: Test\n---\nBody"
        with self.assertRaises(FrontmatterError):
            parse_frontmatter(content)

    def test_missing_closing_delimiter_raises_error(self):
        """Missing closing --- raises error."""
        content = """---
title: Test
Body"""
        with self.assertRaises(FrontmatterError):
            parse_frontmatter(content)


class TestFrontmatterRejection(unittest.TestCase):
    """Test that non-conforming frontmatter is explicitly rejected."""

    def test_nested_mapping_rejected(self):
        """Nested mappings are out of contract."""
        content = """---
title: Test
nested:
  key: value
---
Body"""
        with self.assertRaises(FrontmatterError) as ctx:
            parse_frontmatter(content)
        self.assertIn('nested', str(ctx.exception).lower())

    def test_anchor_rejected(self):
        """YAML anchors are out of contract."""
        content = """---
title: &anchor Test
aliased: *anchor
---
Body"""
        with self.assertRaises(FrontmatterError) as ctx:
            parse_frontmatter(content)
        self.assertIn('anchor', str(ctx.exception).lower())

    def test_alias_rejected(self):
        """YAML aliases are out of contract."""
        content = """---
title: Test
ref: *anchor
---
Body"""
        with self.assertRaises(FrontmatterError) as ctx:
            parse_frontmatter(content)
        self.assertIn('alias', str(ctx.exception).lower())

    def test_type_tag_rejected(self):
        """YAML type tags (!!str, !!date) are out of contract."""
        content = """---
title: !!str Test
created: !!date 2026-11-03
---
Body"""
        with self.assertRaises(FrontmatterError) as ctx:
            parse_frontmatter(content)
        self.assertIn('type tag', str(ctx.exception).lower())

    def test_multi_document_rejected(self):
        """Multi-document streams are out of contract."""
        content = """---
title: Test
---
---
title: Second
---
Body"""
        with self.assertRaises(FrontmatterError) as ctx:
            parse_frontmatter(content)
        self.assertIn('multi', str(ctx.exception).lower())


class TestFrontmatterValidation(unittest.TestCase):
    """Test validation against the note schema."""

    def test_valid_project_note(self):
        """A complete project note passes validation."""
        fm = {
            'title': 'Test Project',
            'created': '2026-11-03',
            'type': 'project',
            'tags': ['cliente', 'onboarding'],
            'status': 'active',
            'client': 'acme',
        }
        errors = validate_frontmatter(fm, 'Projects/acme/test.md')
        self.assertEqual(errors, [])

    def test_valid_daily_note(self):
        """A daily note with empty tags passes validation."""
        fm = {
            'title': '2026-11-03',
            'created': '2026-11-03',
            'type': 'daily',
            'tags': [],
        }
        errors = validate_frontmatter(fm, 'Daily/2026-11-03.md')
        self.assertEqual(errors, [])

    def test_valid_resource_note(self):
        """A resource note passes validation."""
        fm = {
            'title': 'API Reference',
            'created': '2026-11-03',
            'type': 'resource',
            'tags': ['api', 'reference'],
        }
        errors = validate_frontmatter(fm, 'Resources/api/reference.md')
        self.assertEqual(errors, [])

    def test_missing_required_field(self):
        """Missing required field is an error."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'project',
            # missing tags
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('tags' in e for e in errors))

    def test_empty_tags_on_non_daily_rejected(self):
        """Empty tags list is only allowed for daily notes."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'project',
            'tags': [],
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('tags' in e and 'daily' in e.lower() for e in errors))

    def test_invalid_type_rejected(self):
        """Invalid type enum value is rejected."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'invalid',
            'tags': ['test'],
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('type' in e for e in errors))

    def test_future_date_rejected(self):
        """Future dates are rejected."""
        fm = {
            'title': 'Test',
            'created': '2099-12-31',
            'type': 'project',
            'tags': ['test'],
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('future' in e.lower() for e in errors))

    def test_invalid_date_format_rejected(self):
        """Invalid date format is rejected."""
        fm = {
            'title': 'Test',
            'created': '03-11-2026',
            'type': 'project',
            'tags': ['test'],
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('date' in e.lower() for e in errors))

    def test_status_required_for_project(self):
        """Status is required for project type."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'project',
            'tags': ['test'],
            # missing status
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('status' in e for e in errors))

    def test_status_not_required_for_other_types(self):
        """Status is not required for non-project types."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'resource',
            'tags': ['test'],
        }
        errors = validate_frontmatter(fm, 'Resources/test.md')
        self.assertFalse(any('status' in e for e in errors))

    def test_invalid_status_rejected(self):
        """Invalid status value is rejected."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'project',
            'tags': ['test'],
            'status': 'invalid',
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('status' in e for e in errors))

    def test_client_slug_format(self):
        """Client slug must match pattern."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'project',
            'tags': ['test'],
            'status': 'active',
            'client': 'Acme',  # uppercase not allowed
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('client' in e for e in errors))

    def test_valid_client_slug(self):
        """Valid client slug passes."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'project',
            'tags': ['test'],
            'status': 'active',
            'client': 'acme-corp',
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertFalse(any('client' in e for e in errors))

    def test_privacy_enum(self):
        """Privacy field accepts only 'sensitive'."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'project',
            'tags': ['test'],
            'status': 'active',
            'privacy': 'sensitive',
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertFalse(any('privacy' in e for e in errors))

    def test_invalid_privacy_rejected(self):
        """Invalid privacy value is rejected."""
        fm = {
            'title': 'Test',
            'created': '2026-11-03',
            'type': 'project',
            'tags': ['test'],
            'status': 'active',
            'privacy': 'secret',
        }
        errors = validate_frontmatter(fm, 'Projects/test.md')
        self.assertTrue(any('privacy' in e for e in errors))


if __name__ == '__main__':
    unittest.main()