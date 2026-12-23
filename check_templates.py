"""Check the independent WxPusher Lab preview JSON offline. Python 3.9+.

WxPusher team, AI-assisted. This checks a specific teaching example, not
the Zabbix import schema or whether notifications will reach a device.
No network, no subprocesses, no tokens, no display of input values.
"""
import json
import sys

LIMIT = 64 * 1024
MODES = ("PROBLEM", "RECOVERY")
EXPECTED = [
    {"sortorder": str(i), "value": value}
    for i, value in enumerate(("--preview", "{ALERT.SENDTO}", "{ALERT.SUBJECT}"))
]


class Mismatch(ValueError):
    pass


def unique(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise Mismatch("JSON 键名重复，请从原始示例重新开始。")
        obj[key] = value
    return obj


def require(ok, hint):
    if not ok:
        raise Mismatch(hint)


def check(data):
    require(len(data) <= LIMIT, "输入超过 64 KiB。仅检查单个教学示例。")
    doc = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    root = doc["zabbix_export"]
    require(set(doc) == {"zabbix_export"} and set(root) == {"version", "media_types"}
            and root["version"] == "7.0", "需要 7.0 版单媒介示例。")
    media = root["media_types"]
    require(isinstance(media, list) and len(media) == 1, "示例只含一个媒介。")
    item = media[0]
    require(set(item) == {"name", "type", "script_name", "parameters", "status",
                          "attempts", "description", "message_templates"}
            and isinstance(item["description"], str)
            and item["name"] == "WxPusher Lab" and item["type"] == "SCRIPT"
            and item["script_name"] == "zabbix_wxpusher.py", "请核对媒介名、脚本名及字段。")
    require(item["status"] == "DISABLED" and item["attempts"] == "1",
            "练习文件应禁用，尝试次数为 1。")
    require(item["parameters"] == EXPECTED,
            "检查参数及顺序。预览模式、收件人宏、标题宏各占一行。")
    templates = item["message_templates"]
    require(isinstance(templates, list) and len(templates) == 2,
            "需要问题与恢复两种模板。")
    seen = set()
    for t in templates:
        require(set(t) == {"event_source", "operation_mode", "subject", "message"}
                and t["event_source"] == "TRIGGERS", "只检查触发器模板。")
        mode = t["operation_mode"]
        require(mode in MODES and mode not in seen, "模板类型缺失、重复或不支持。")
        seen.add(mode)
        if mode == "RECOVERY" and t["subject"] == "PROBLEM":
            raise Mismatch("恢复模板的 Subject 仍是 PROBLEM。改成 RECOVERY。")
        require(t["subject"] == mode, mode + " 的 Subject 必须与事件类型一致。")
        require(t["message"] == mode, mode + " 的 Message 与示例不一致。")


def main(argv, stream):
    if argv == ["--demo"]:
        print("模拟映射 | 事件 → 标题 → 提示")
        for kind, title in (("PROBLEM", "PROBLEM"), ("RECOVERY", "PROBLEM"),
                            ("RECOVERY", "RECOVERY")):
            label = "问题" if title == "PROBLEM" else "已恢复"
            print(("OK    " if kind == title else "错配  ") + f"{kind} → {title} → {label}")
        print("合法的标题也可能指向错误状态。用 --check 对照演练文件。")
        return 0
    if argv != ["--check"]:
        print("Use --demo or --check < wxpusher-preview-7.0.json", file=sys.stderr)
        return 2
    try:
        check(stream.read(LIMIT + 1))
    except Mismatch as e:
        print("不匹配：" + str(e), file=sys.stderr)
        return 1
    except (KeyError, TypeError, ValueError, RecursionError, OSError, IndexError):
        print("请检查 JSON 编码、格式和必填字段。", file=sys.stderr)
        return 2
    print("OK  PROBLEM → PROBLEM")
    print("OK  RECOVERY → RECOVERY")
    print("仅检查教学配置，未执行脚本、导入或发送。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer))
