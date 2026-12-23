# Zabbix 7.0 LTS → WxPusher 问题与恢复通知

单人自管 Linux 测试服务器可以用 Zabbix 的 **Script** 媒介类型给自己发两种通知。手机只显示固定提示，详情留在监控面板。

| 事件 | 手机收到的文字 |
| --- | --- |
| `PROBLEM` | Zabbix 检测到问题，请查看监控面板。 |
| `RECOVERY` | Zabbix 问题已恢复，请查看监控面板。 |

由 WxPusher 团队提供，AI 辅助编写。独立适配，未经 Zabbix 官方认证。仅供可信管理员在隔离的测试服务器上验收，要求专用的非特权 `zabbix` 用户和组。只支持一位接收者，不支持多人分流、任意正文、更新通知或事件去重。已做离线模拟，尚未在真实 Zabbix 实例和手机上联调。

## 1. 先离线看效果

在脚本所在目录执行。使用 Linux、Python 3.9+ 和标准库。两次预览都不读取凭据、不联网。单元测试模拟文件和 HTTPS 响应。

```sh
python3 -B -I zabbix_wxpusher.py --preview owner PROBLEM
python3 -B -I zabbix_wxpusher.py --preview owner RECOVERY
python3 -B -m unittest -v test_zabbix_wxpusher
```

预览输出应分别为 `Preview: ` 加上表中对应的短句。没有模式参数时脚本退出，只有明确指定 `--send` 才会进入发送流程。

## 两次预览都成功，为什么恢复时还显示问题？

脚本用第三项 `{ALERT.SUBJECT}` 的展开值选择提示。若恢复模板的 **Subject** 误填为 `PROBLEM`，这个值合法，预览会成功，却仍打印问题提示。只修改 **Message** 无法修复这种错配。若动作定义了自定义消息，也要检查它是否覆盖了默认模板。

| 事件 | Subject | Message | 预览应包含 |
| --- | --- | --- | --- |
| Problem | `PROBLEM` | `PROBLEM` | 检测到问题 |
| Problem recovery | `RECOVERY` | `RECOVERY` | 问题已恢复 |

可在源码根目录查看[离线检查器](./check_templates.py)，用[原始教学 JSON](./wxpusher-preview-7.0.json)复现。两个文件都是 v0.1.0 发布后新增的独立材料，旧版源码包中没有。仅使用公开演练文件的副本，不要输入实际系统导出或个人凭据。

```sh
python3 -B -I check_templates.py --demo
python3 -B -I check_templates.py --check < wxpusher-preview-7.0.json
```

第一条只展示三种映射。第二条从标准输入读入至多 64 KiB 的示例，核对预览模式、参数顺序、禁用状态、尝试次数及两对模板。返回 0 表示这些项符合教学预期，非 0 时按提示重新对照。可在练习副本里把恢复模板的 `"subject": "RECOVERY"` 改成 `"subject": "PROBLEM"` 再运行第二条，预期返回 1。修复后重新检查。不要导入改坏的文件。

检查器不执行媒介脚本、不联网，也不验证文件来源、导入兼容性、动作覆盖或收件。正式核对前应分别检查媒介模板和实际触发器的消息设置。

## 2. 在测试服务器上配置预览

由管理员核对 Zabbix **Server** 的 `AlertScriptsPath`，确认该目录及其上级由可信管理员维护，服务账号没有写权限。确认 `/usr/bin/python3` 可用。仅将 `zabbix_wxpusher.py` 放入该目录，属主和组设为 `root:zabbix`，权限设为 `0750`。无需安装测试文件或配置凭据。

**可以先导入预览配置。** 在隔离的 7.0 测试实例中，先确认没有名为 `WxPusher Lab` 的媒介类型。审阅并单独下载 [wxpusher-preview-7.0.json](./wxpusher-preview-7.0.json) 的原始文件。该配置单独提供，不在 v0.1.0 源码压缩包内。进入 **Alerts → Media types → Import**，只选 **Create new** 并取消 **Update existing**。若发现重名请取消，保留原配置。

导入后先检查新媒介是否处于**禁用**状态，脚本文件名和下面的三行参数是否正确，第一项应为 `--preview`。核对两个消息模板及一次尝试的限制，再手动启用并进行预览测试。配置不包含脚本本身、凭据、用户或动作。导入前仍需按上一段安装脚本。我们只做了本地 JSON 结构和命令行预览测试，尚未在实际 Zabbix 中导入。参见[官方导入与字段说明](https://www.zabbix.com/documentation/7.0/en/manual/xml_export_import/media)。

**手工配置和导入二选一。** 已导入的读者只需按下表核对。手工配置时，在 **Alerts → Media types → Create media type** 中取名 `WxPusher Lab`，类型选择 **Script**，Script name 填 `zabbix_wxpusher.py`。Script parameters 按以下顺序各填一行，不附加引号。

| 顺序 | 值 | 用途 |
| --- | --- | --- |
| 1 | `--preview` | 仅预览 |
| 2 | `{ALERT.SENDTO}` | 只接受固定别名 `owner` |
| 3 | `{ALERT.SUBJECT}` | 只接受表中两种事件 |

在 **Message templates** 里分别新增两条模板。把默认标题和正文全部替换为表内的大写英文，不添加宏或其他文字。脚本不接收正文。

| Message type | Subject | Message |
| --- | --- | --- |
| Problem | `PROBLEM` | `PROBLEM` |
| Problem recovery | `RECOVERY` | `RECOVERY` |

在 **Options** 把 **Attempts** 设为 `1`，保存并启用媒介类型。回到列表点 **Test**，在弹窗内将三项临时填为 `--preview`、`owner`、`PROBLEM`，再把第三项换成 `RECOVERY` 测一次。两次应均成功，此时手机不会收到通知。测试弹窗的修改只用于当次测试。

配置依据见 Zabbix 7.0 [自定义告警脚本](https://www.zabbix.com/documentation/7.0/en/manual/config/notifications/media/script)和[媒介类型、模板与重试](https://www.zabbix.com/documentation/7.0/en/manual/config/notifications/media)。

## 3. 可选，验证首次收件

如果只需要预览，到这里就可以结束。要收件，请先从 [WxPusher 官网](https://wxpusher.zjiecode.com/?utm_source=github&utm_medium=integration&utm_campaign=zabbix-script-202612&utm_content=home) 下载并登录客户端。在「我的 → SPT」获取自己的极简推送凭据，详见 [WxPusher 极简推送说明](https://wxpusher.zjiecode.com/docs/spt.html)。

仅通过测试机本地受保护的凭据文件提供 SPT。由管理员用可信的本地凭据管理方式写入。不要把它放进 Zabbix 界面、命令行、环境变量、代码、截图或日志。确认 `zabbix` 组只包含专用服务账号，路径各级均为真实目录或文件，不使用符号链接、额外访问授权或共享副本。

| 路径 | 要求 |
| --- | --- |
| `/etc` | root 拥有，组和其他用户均不可写 |
| `/etc/zabbix-wxpusher` | 专用目录，`root:zabbix`，`0750` |
| `/etc/zabbix-wxpusher/spt` | 普通文件，仅一个硬链接，`root:zabbix`，`0440` |

文件只放一行完整 SPT，不带引号、键名或空格。脚本接受 `SPT_` 后跟英文字母、数字、下划线或连字符，结尾可有一个 LF，总计最多 512 字节。运行进程的实际和有效用户、组都必须分别为非特权的 `zabbix` 用户与 `zabbix` 组。

确认接收者是自己且允许发送后，在 **Test** 弹窗里将三项临时填为 `--send`、`owner`、`PROBLEM`，点一次测试。打开同一账号的 WxPusher 消息列表，核对短句与时间。收到后再用 `RECOVERY` 测一次。此时保存的媒介参数仍应是 `--preview`。

## 4. 复用到一个测试触发器

1. 在 **Users → Users** 编辑自己有测试主机读取权限的用户，在 **Media** 添加一条 `WxPusher Lab`，**Send to** 只填 `owner`。确认已启用，时段和严重性覆盖测试事件。该别名固定，实际接收者由本机文件决定。
2. 在 **Alerts → Actions → Trigger actions** 新建仅匹配一个隔离测试触发器的动作，先保持禁用。在 **Operations** 和 **Recovery operations** 各配置一次 **Send message**，只选上述用户和媒介类型。不启用自定义消息、重复步骤、升级或更新操作。检查其他动作没有重复匹配。
3. 完成两次收件核对后，才将媒介类型保存的第一项改为 `--send`。确认该媒介只供这个测试动作使用，再启用动作。让测试触发器经历一次问题和一次恢复，按时间检查手机应分别收到一条。后续每次独立的状态变化都可能再发一条。

**停用**时先禁用测试动作，再禁用该媒介类型，将第一项改回 `--preview`。不再使用时由管理员按本地凭据管理流程撤下专用凭据。停用无法撤回已经发出的请求。

## 如何判断结果

- 预览退出码为 `0` 只表示参数有效。实发时脚本通过 HTTPS 直连 WxPusher 的极简推送接口，仅提交 SPT、固定正文和文本类型。脚本不跟随重定向，也不自动重试。
- 实发退出码为 `0` 要求 HTTP 200、外层和唯一一条收件结果的 `code` 都是整数 `1000`，且出现的 `success` 都为真。接口受理后仍需在手机上核对实际收件。
- 退出码 `1` 表示未确认受理。先检查收件箱与时间，再决定是否重试。退出码 `2` 时核对参数顺序、运行身份、目录权限和文件格式，不要打印凭据或请求内容。
- 脚本的网络操作超时设置为 5 秒，Zabbix 自身也有执行时限。需要代理、使用不同服务身份或无法满足上述条件时，请停留在离线预览。

**English.** Independent, unofficial Script media adapter for one recipient on a self-managed Zabbix 7.0 LTS Linux test server. Use the offline previews first. Only explicit `--send` with a protected local credential can send either of the two fixed messages. Live delivery has not been verified.
