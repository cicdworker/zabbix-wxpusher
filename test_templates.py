"""Offline checks for check_templates.py and the pinned teaching JSON."""
import contextlib
import io
import json
from pathlib import Path
import unittest

import check_templates as tool

SAMPLE = Path(__file__).with_name("wxpusher-preview-7.0.json").read_bytes()


class Checks(unittest.TestCase):
    def run_tool(self, data, args=None):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            result = tool.main(["--check"] if args is None else args, io.BytesIO(data))
        self.assertNotIn("do-not-print", buf.getvalue())
        return result, buf.getvalue()

    def test_demo(self):
        rc, out = self.run_tool(b"", ["--demo"])
        self.assertEqual(rc, 0)
        self.assertIn("RECOVERY → PROBLEM", out)
        self.assertEqual(self.run_tool(b"", [])[0], 2)

    def test_valid(self):
        self.assertEqual(self.run_tool(SAMPLE)[0], 0)
        doc = json.loads(SAMPLE)
        doc["zabbix_export"]["media_types"][0]["message_templates"].reverse()
        self.assertEqual(self.run_tool(json.dumps(doc).encode())[0], 0)

    def test_misleading_title(self):
        data = SAMPLE.replace(b'"subject": "RECOVERY"', b'"subject": "PROBLEM"')
        rc, out = self.run_tool(data)
        self.assertEqual(rc, 1)
        self.assertIn("Subject", out)

    def test_changes(self):
        for before, after in [
            ("--preview", "--send"), ("{ALERT.SUBJECT}", "{ALERT.MESSAGE}"),
            ("DISABLED", "ENABLED"), ('"attempts": "1"', '"attempts": "2"'),
            ('"sortorder": "0"', '"sortorder": "1"'), ("7.0", "6.0"),
            ('"message": "PROBLEM"', '"message": "do-not-print"'),
            ('"subject": "PROBLEM"', '"subject": "do-not-print"'),
            ('"operation_mode": "RECOVERY"', '"operation_mode": "PROBLEM"'),
            ('"version":', '"version": "do-not-print", "version":'),
            ('"description":', '"other": "do-not-print", "description":'),
            ("TRIGGERS", "DISCOVERY"), ("WxPusher Lab", "Other"),
        ]:
            with self.subTest(before=before):
                self.assertIn(before.encode(), SAMPLE)
                self.assertEqual(self.run_tool(SAMPLE.replace(before.encode(), after.encode()))[0], 1)

    def test_invalid(self):
        for bad in (b"", b"{}", b"[]", b"do-not-print", b"\xff", b"[" * 2000,
                    b" " * (tool.LIMIT + 1), b'{"zabbix_export":null}'):
            with self.subTest(size=len(bad)):
                self.assertNotEqual(self.run_tool(bad)[0], 0)
