"""Local contract checks for the optional Zabbix 7.0 JSON example."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent


class ImportExample(unittest.TestCase):
    def setUp(self):
        doc = json.loads((HERE / "wxpusher-preview-7.0.json").read_text(encoding="utf-8"))
        self.assertEqual(set(doc), {"zabbix_export"})
        root = doc["zabbix_export"]
        self.assertEqual(set(root), {"version", "media_types"})
        self.assertEqual(root["version"], "7.0")
        self.assertEqual(len(root["media_types"]), 1)
        self.media = root["media_types"][0]

    def test_disabled_single_script(self):
        self.assertEqual(set(self.media), {"name", "type", "script_name", "parameters",
                                          "status", "attempts", "description", "message_templates"})
        self.assertEqual(self.media["name"], "WxPusher Lab")
        self.assertEqual(self.media["type"], "SCRIPT")
        self.assertEqual(self.media["status"], "DISABLED")
        self.assertEqual(self.media["attempts"], "1")
        self.assertEqual(self.media["script_name"], "zabbix_wxpusher.py")
        self.assertNotIn("SPT_", json.dumps(self.media))

    def test_local_previews_with_simulated_macro_values(self):
        params = self.media["parameters"]
        self.assertEqual(params, [
            {"sortorder": "0", "value": "--preview"},
            {"sortorder": "1", "value": "{ALERT.SENDTO}"},
            {"sortorder": "2", "value": "{ALERT.SUBJECT}"},
        ])
        templates = self.media["message_templates"]
        expected = {"PROBLEM": "Zabbix 检测到问题，请查看监控面板。",
                    "RECOVERY": "Zabbix 问题已恢复，请查看监控面板。"}
        self.assertEqual([m["operation_mode"] for m in templates], list(expected))
        for t in templates:
            mode = t["operation_mode"]
            self.assertEqual(t, {"event_source": "TRIGGERS", "operation_mode": mode,
                                 "subject": mode, "message": mode})
            fake = {"{ALERT.SENDTO}": "owner", "{ALERT.SUBJECT}": t["subject"]}
            args = [fake.get(p["value"], p["value"]) for p in params]
            self.assertEqual(args, ["--preview", "owner", mode])
            result = subprocess.run([sys.executable, "-B", "-I", str(HERE / "zabbix_wxpusher.py"), *args],
                                    capture_output=True, check=True, timeout=5)
            self.assertEqual(result.stdout.decode().strip(), "Preview: " + expected[mode])
            self.assertEqual(result.stderr, b"")


if __name__ == "__main__":
    unittest.main()
