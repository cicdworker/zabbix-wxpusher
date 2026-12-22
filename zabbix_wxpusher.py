#!/usr/bin/python3 -I
"""One-recipient Zabbix Script media type. Linux, Python 3.9 or later."""
import grp
import http.client
import json
import os
import pwd
import re
import ssl
import stat
import sys

MESSAGES = {
    "PROBLEM": "Zabbix 检测到问题，请查看监控面板。",
    "RECOVERY": "Zabbix 问题已恢复，请查看监控面板。",
}


def read_spt():
    user = pwd.getpwnam("zabbix").pw_uid
    group = grp.getgrnam("zabbix").gr_gid
    if (not sys.platform.startswith("linux") or not user or not group
            or os.getuid() != user or os.geteuid() != user
            or os.getgid() != group or os.getegid() != group):
        raise PermissionError
    # Open each component relative to the already checked directory.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    etc = os.open("/etc", flags)
    try:
        parent = os.fstat(etc)
        if parent.st_uid != 0 or parent.st_mode & 0o022:
            raise PermissionError
        directory = os.open("zabbix-wxpusher", flags, dir_fd=etc)
    finally:
        os.close(etc)
    try:
        meta = os.fstat(directory)
        if meta.st_uid != 0 or meta.st_gid != group or stat.S_IMODE(meta.st_mode) != 0o750:
            raise PermissionError
        file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY
        fd = os.open("spt", file_flags, dir_fd=directory)
    finally:
        os.close(directory)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(fd)
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0 or meta.st_gid != group
                or stat.S_IMODE(meta.st_mode) != 0o440 or meta.st_nlink != 1):
            raise PermissionError
        raw = stream.read(513)
    if len(raw) > 512 or not re.fullmatch(rb"SPT_[a-zA-Z0-9_-]+\n?", raw):
        raise ValueError
    return raw.rstrip(b"\n").decode("ascii")


def accepted(obj):
    def success(value):
        return (isinstance(value, dict) and type(value.get("code")) is int
                and value["code"] == 1000 and value.get("success", True) is True)
    if not success(obj):
        return False
    rows = obj.get("data")
    return isinstance(rows, list) and len(rows) == 1 and success(rows[0])


def send(spt, event):
    data = {"spt": spt, "content": MESSAGES[event], "contentType": 1}
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    for key in ("SSLKEYLOGFILE", "SSL_CERT_FILE", "SSL_CERT_DIR"):
        os.environ.pop(key, None)
    conn = http.client.HTTPSConnection("wxpusher.zjiecode.com", timeout=5,
                                       context=ssl.create_default_context())
    try:
        conn.request("POST", "/api/send/message/simple-push", body=body,
                     headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            return False
        raw = response.read(16385)
        return len(raw) <= 16384 and accepted(json.loads(raw.decode("utf-8")))
    finally:
        conn.close()


def main(args):
    if (len(args) != 3 or args[0] not in ("--preview", "--send")
            or args[1] != "owner" or args[2] not in MESSAGES):
        print("Expected --preview or --send, owner, PROBLEM or RECOVERY.", file=sys.stderr)
        return 2
    if args[0] == "--preview":
        sys.stdout.buffer.write(("Preview: " + MESSAGES[args[2]] + "\n").encode("utf-8"))
        return 0
    try:
        spt = read_spt()
    except Exception:
        print("WxPusher: check the service identity and local token file.", file=sys.stderr)
        return 2
    try:
        if send(spt, args[2]):
            print("WxPusher: accepted. Check your inbox.")
            return 0
    except Exception:
        # Do not include exception text, request bodies or response bodies in output.
        pass
    print("WxPusher: acceptance unconfirmed. Check your inbox first.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
