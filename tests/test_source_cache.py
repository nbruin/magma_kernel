import unittest

from magmakernel.source_cache import CellSourceCache


class CellSourceCacheTest(unittest.TestCase):
    def cache(self, **limits):
        cache = CellSourceCache(**limits)
        self.addCleanup(cache.close)
        return cache

    def submit(self, cache, source, cell_id=None):
        with cache.source(source, cell_id) as path:
            self.assertEqual(path.read_bytes(), source)
            return path

    def test_execution_count_belongs_to_source_revision(self):
        cache = self.cache()
        with cache.source(b"original", "edited", execution_count=17) as original:
            self.assertTrue(original.name.startswith("17-"))
        with cache.source(b"modified", "edited", execution_count=19) as modified:
            self.assertTrue(modified.name.startswith("19-"))
        with cache.source(b"original", "edited", execution_count=23) as repeated:
            self.assertEqual(repeated, original)
        with cache.source(b"original", "edited") as repeated_without_history:
            self.assertEqual(repeated_without_history, original)
        self.assertEqual(
            cache.execution_counts(f"at {original}:6\n at {modified}:8"),
            {str(original): 23, str(modified): 19},
        )

    def test_superseded_revision_is_evicted_before_older_current_revision(self):
        cache = self.cache(max_files=3)
        other = self.submit(cache, b"other", "other")
        original = self.submit(cache, b"old", "edited")
        edited = self.submit(cache, b"new", "edited")
        self.assertEqual(original.read_bytes(), b"old")
        self.assertEqual(self.submit(cache, b"new", "edited"), edited)

        self.submit(cache, b"third", "third")
        self.assertFalse(original.exists())
        self.assertTrue(other.exists())
        self.assertTrue(edited.exists())

    def test_anonymous_sources_use_lru_at_byte_limit(self):
        cache = self.cache(max_bytes=6)
        kept = self.submit(cache, b"one")
        evicted = self.submit(cache, b"two")
        self.assertEqual(self.submit(cache, b"one"), kept)
        self.submit(cache, b"new")
        self.assertFalse(evicted.exists())
        self.assertTrue(kept.exists())

    def test_oversized_submission_is_temporary_and_supersedes_previous_source(self):
        cache = self.cache(max_bytes=6)
        kept = self.submit(cache, b"one", "other")
        original = self.submit(cache, b"two", "edited")
        oversized = self.submit(cache, b"too large", "edited")
        self.assertFalse(oversized.exists())
        self.assertTrue(original.exists())

        self.submit(cache, b"new", "third")
        self.assertFalse(original.exists())
        self.assertTrue(kept.exists())
        cache.close()
        self.assertFalse(kept.exists())
