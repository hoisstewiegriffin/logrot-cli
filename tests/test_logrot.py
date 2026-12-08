import gzip
import tempfile
import unittest
from pathlib import Path

import logrot


class SizeParseTest(unittest.TestCase):
    def test_plain_bytes(self):
        self.assertEqual(logrot.parse_size("4096"), 4096)

    def test_suffixes(self):
        self.assertEqual(logrot.parse_size("10M"), 10 * 1024 * 1024)
        self.assertEqual(logrot.parse_size("2k"), 2048)

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            logrot.parse_size("-1")

    def test_garbage_rejected(self):
        with self.assertRaises(ValueError):
            logrot.parse_size("lots")


class RotationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write_log(self, name="access.log", size=4096):
        path = self.dir / name
        path.write_bytes(b"x" * size)
        return path

    def test_small_file_untouched(self):
        path = self.write_log(size=10)
        result = logrot.rotate_file(path, max_bytes=1024, keep=3)
        self.assertFalse(result["rotated"])
        self.assertTrue(path.exists())

    def test_rotate_compresses(self):
        path = self.write_log()
        result = logrot.rotate_file(path, max_bytes=1024, keep=3)
        archive = self.dir / "access.log.1.gz"
        self.assertTrue(result["rotated"])
        self.assertFalse(path.exists())
        with gzip.open(archive, "rb") as handle:
            self.assertEqual(len(handle.read()), 4096)

    def test_keep_prunes_oldest(self):
        self.write_log("access.log.3.gz", 4)
        self.write_log("access.log.4.gz", 4)
        path = self.write_log()
        result = logrot.rotate_file(path, max_bytes=1024, keep=3)
        names = [item.name for item in self.dir.iterdir()]
        self.assertEqual(names, ["access.log.1.gz"])
        self.assertEqual(result["pruned"], ["access.log.4.gz", "access.log.3.gz"])

    def test_dry_run_keeps_files(self):
        path = self.write_log()
        result = logrot.rotate_file(path, max_bytes=1024, keep=3, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertTrue(path.exists())
        self.assertEqual([item.name for item in self.dir.iterdir()], ["access.log"])

    def test_run_skips_archives(self):
        self.write_log("access.log.2.gz", 4096)
        self.write_log("access.log", 4096)
        results = logrot.run(self.dir, max_bytes=1024, keep=5)
        self.assertEqual(len(results), 1)
        summary = logrot.summarize(results)
        self.assertEqual(len(summary["rotated"]), 1)
        self.assertEqual(summary["skipped"], 0)
