import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import logrot


class CliTest(unittest.TestCase):
    def test_defaults(self):
        args = logrot.build_parser().parse_args(["--dir", "."])
        self.assertEqual(args.keep, 7)
        self.assertEqual(logrot.parse_size(args.max_bytes), logrot.DEFAULT_MAX_BYTES)

    def test_json_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "access.log").write_bytes(b"x" * 2048)
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = logrot.main(["--dir", tmp, "--max-bytes", "1024", "--json"])
            self.assertEqual(code, 0)
            report = json.loads(buffer.getvalue())
            self.assertEqual(len(report["rotated"]), 1)
            self.assertEqual(report["skipped"], 0)

    def test_dry_run_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "access.log").write_bytes(b"x" * 2048)
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = logrot.main(["--dir", tmp, "--max-bytes", "1024", "--dry-run", "--json"])
            self.assertEqual(code, 0)
            report = json.loads(buffer.getvalue())
            self.assertEqual(len(report["planned"]), 1)
            self.assertEqual(report["rotated"], [])

    def test_missing_dir(self):
        code = logrot.main(["--dir", "/nonexistent-logrot-dir"])
        self.assertEqual(code, 2)

    def test_keep_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = logrot.main(["--dir", tmp, "--keep", "0"])
            self.assertEqual(code, 2)
