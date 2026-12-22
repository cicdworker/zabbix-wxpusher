"""Synthetic events, file descriptors and HTTPS replies. No live credentials."""
import contextlib
import io
import json
import os
import ssl
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import zabbix_wxpusher as hook

DUMMY = "SPT_" + "synthetic_only"
OK = {"code": 1000, "data": [{"code": 1000}]}
PROBLEM = ["--send", "owner", "PROBLEM"]


class AdapterTests(unittest.TestCase):
    def setUp(self):
        def mock(obj, key, **kwargs):
            change = patch.object(obj, key, **kwargs)
            self.addCleanup(change.stop)
            return change.start()
        self.http = mock(hook.http.client, "HTTPSConnection")
        self.conn = self.http.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = json.dumps(OK).encode()
        self.lookup = mock(hook.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=123))
        mock(hook.grp, "getgrnam", return_value=SimpleNamespace(gr_gid=345))
        self.user = mock(hook.os, "getuid", return_value=123)
        self.euser = mock(hook.os, "geteuid", return_value=123)
        self.group = mock(hook.os, "getgid", return_value=345)
        self.egroup = mock(hook.os, "getegid", return_value=345)
        mock(hook.sys, "platform", new="linux")
        self.fds = {
            40: SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o755),
            41: SimpleNamespace(st_uid=0, st_gid=345, st_mode=stat.S_IFDIR | 0o750),
            42: SimpleNamespace(st_uid=0, st_gid=345, st_mode=stat.S_IFREG | 0o440, st_nlink=1),
        }
        self.open = mock(hook.os, "open", side_effect=self.synthetic_open)
        self.close = mock(hook.os, "close")
        mock(hook.os, "fstat", side_effect=self.fds.__getitem__)
        self.fdopen = mock(hook.os, "fdopen", side_effect=lambda *_: io.BytesIO((DUMMY + "\n").encode()))
        env = patch.dict(os.environ, {"SSLKEYLOGFILE": "unused", "SSL_CERT_FILE": "unused",
                                      "SSL_CERT_DIR": "unused"}, clear=True)
        self.addCleanup(env.stop)
        env.start()

    @staticmethod
    def synthetic_open(name, flags, dir_fd=None):
        return {("/etc", None): 40, ("zabbix-wxpusher", 40): 41, ("spt", 41): 42}[name, dir_fd]

    def invoke(self, args=PROBLEM):
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = hook.main(args)
        out.flush()
        text = out.buffer.getvalue().decode()
        for private in (DUMMY, "private-note", "private-error", "raw-response"):
            self.assertNotIn(private, text)
        return code, text

    def test_preview_both_messages(self):
        for event, expected in hook.MESSAGES.items():
            code, text = self.invoke(["--preview", "owner", event])
            self.assertEqual(code, 0)
            self.assertIn(expected, text)
        self.lookup.assert_not_called()
        self.open.assert_not_called()
        self.http.assert_not_called()

    def test_reject_unknowns_before_reading(self):
        for args in ([], ["--send"], ["--send", "other", "PROBLEM"],
                     ["--send", "owner", "private-note"], ["--send", "owner", "UPDATE"],
                     ["--send", "owner", "RECOVERY\n"], ["owner", "PROBLEM"],
                     ["--send", "owner", "PROBLEM", "private-note"], ["-s", "owner", "PROBLEM"]):
            self.assertEqual(self.invoke(args)[0], 2)
        self.lookup.assert_not_called()
        self.http.assert_not_called()

    def test_only_nonprivileged_service_account(self):
        for field in (self.user, self.euser, self.group, self.egroup):
            prior = field.return_value
            for bad in (0, 987):
                field.return_value = bad
                self.assertEqual(self.invoke()[0], 2)
            field.return_value = prior
        self.open.assert_not_called()
        self.http.assert_not_called()

    def test_parent_and_directory_checks(self):
        for fd, key, value in [(40, "st_uid", 123), (40, "st_mode", 0o775),
                               (41, "st_mode", 0o755), (41, "st_mode", 0o2770),
                               (41, "st_uid", 123), (41, "st_gid", 999)]:
            with patch.object(self.fds[fd], key, value):
                self.assertEqual(self.invoke()[0], 2)
        self.http.assert_not_called()

    def test_token_permissions_and_file_type(self):
        for key, value in [("st_uid", 123), ("st_gid", 999), ("st_nlink", 2),
                           ("st_mode", stat.S_IFREG | 0o640), ("st_mode", stat.S_IFREG | 0o444),
                           ("st_mode", stat.S_IFIFO | 0o440), ("st_mode", stat.S_IFDIR | 0o440)]:
            with patch.object(self.fds[42], key, value):
                self.assertEqual(self.invoke()[0], 2)
        self.http.assert_not_called()

    def test_no_symlinks_and_directory_flags(self):
        self.assertEqual(hook.read_spt(), DUMMY)
        self.assertEqual(self.open.call_count, 3)
        for i, call in enumerate(self.open.call_args_list):
            self.assertTrue(call.args[1] & os.O_NOFOLLOW)
            self.assertTrue(call.args[1] & (os.O_DIRECTORY if i < 2 else os.O_NONBLOCK))
        self.assertEqual([c.args[0] for c in self.close.call_args_list], [40, 41])
        self.http.assert_not_called()

    def test_open_error(self):
        self.open.side_effect = PermissionError("private-error")
        self.assertEqual(self.invoke()[0], 2)
        self.http.assert_not_called()

    def test_malformed_token(self):
        for data in [b"", b"SPT_", b"SPT_!", b"SPT_a\n\n", b"SPT_" + b"a" * 509, b"\xff"]:
            self.fdopen.side_effect = lambda *_: io.BytesIO(data)
            self.assertEqual(self.invoke()[0], 2)
        self.http.assert_not_called()

    def test_direct_fixed_request_and_recovery(self):
        for event, expected in hook.MESSAGES.items():
            self.http.reset_mock()
            self.assertEqual(self.invoke(["--send", "owner", event])[0], 0)
            self.http.assert_called_once()
            self.assertEqual(self.http.call_args.args, ("wxpusher.zjiecode.com",))
            options = self.http.call_args.kwargs
            self.assertEqual(options["timeout"], 5)
            self.assertTrue(options["context"].check_hostname)
            self.assertEqual(options["context"].verify_mode, ssl.CERT_REQUIRED)
            self.conn.request.assert_called_once()
            request = self.conn.request.call_args
            self.assertEqual(request.args, ("POST", "/api/send/message/simple-push"))
            self.assertEqual(request.kwargs["headers"], {"Content-Type": "application/json"})
            self.assertEqual(json.loads(request.kwargs["body"]),
                             {"spt": DUMMY, "content": expected, "contentType": 1})
            self.conn.close.assert_called_once()

    def test_no_retry_or_redirect(self):
        for status in (204, 301, 302, 307, 308, 401, 429, 500):
            self.response.status = status
            self.conn.reset_mock()
            self.assertEqual(self.invoke()[0], 1)
            self.conn.request.assert_called_once()
            self.response.read.assert_not_called()
            self.conn.close.assert_called_once()

    def test_both_codes_and_one_recipient(self):
        for body in (None, 1000, {}, {"code": 1000}, dict(OK, code=1001), dict(OK, code=1000.0),
                     dict(OK, success=False), dict(OK, data=[]), dict(OK, data=OK["data"] * 2),
                     dict(OK, data=[{"code": 1001}]), dict(OK, data=[{"code": 1000, "success": False}])):
            self.response.read.return_value = json.dumps(body).encode()
            self.assertEqual(self.invoke()[0], 1)

    def test_bad_or_large_response(self):
        for data in (b"raw-response", b"\xff", json.dumps(OK).encode() + b" " * 16384):
            self.response.read.return_value = data
            self.assertEqual(self.invoke()[0], 1)
            self.response.read.assert_called_with(16385)

    def test_timeout(self):
        self.conn.request.side_effect = TimeoutError("private-error")
        self.assertEqual(self.invoke()[0], 1)
        self.conn.request.assert_called_once()
        self.conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
