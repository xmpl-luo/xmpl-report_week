# 单聊关键词简报机器人

用户单聊“简报助手”，发送关键词，程序上传已有 Markdown 简报并作为附件回复该条消息。无需群 ID、群 Webhook、模型密钥或公网回调地址。截图中的数据助手是交互方式参考，不代表它已有本项目的功能。

第50周起如存在两份已生成附件，依次回复“游戏机制与产品设计”和“开发访谈与市场运营”；旧周次仍发送原完整文件。只存在其中一份时拒绝不完整回复，需先重新生成。同一消息的两次回复分别去重并保存进度，网络状态不确定时不盲目重发。

## Lark 后台配置

1. 在 https://open.larksuite.com/app 创建企业自建应用“简报助手”，添加机器人能力。
2. 在权限管理批量导入 `code/config/lark-bot-permissions.json`：读取单聊消息、以应用身份发消息、读取与上传文件。不需要读取群聊消息。
3. 将应用 App ID、App Secret 填入项目根目录 `.env` 的 `LARK_APP_ID`、`LARK_APP_SECRET`。Webhook签名密钥不能代替应用密钥。
4. 启动下面的监听命令。在“事件与回调”选择使用长连接接收事件，保存并订阅 `im.message.receive_v1`（接收消息事件）。部分后台需要先检测到已连接的客户端，才能保存长连接配置。
5. 创建并发布版本，将应用可用范围设为需要查询简报的人员，按组织要求完成审批。
6. Lark 中搜索“简报助手”，单聊发送 `2026第43周简报`，检查是否收到 `.md` 附件。

若使用现有应用，需要所有者配置相同的凭证、权限和事件；不要将不同的消息处理服务连接到同一应用，以免事件分流。

## 启动

在项目根目录运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r code/config/requirements-bot.txt
.\.venv\Scripts\python.exe -X utf8 code/cli.py serve-bot
```

进程必须持续运行，电脑需要开机联网，停止后不能即时回复。如需长期使用，可部署到持续运行的服务器；此命令不会注册开机任务。

## 关键词

| 输入 | 回复 |
| --- | --- |
| `2026第43周简报`、`2026年第43周简报` | 第43周附件 |
| `第43周简报` | 北京时间当前年份的第43周附件 |
| `最新简报`、`简报` | 本地周编号最新的附件 |
| `简报列表` | 已有简报名称列表 |
| 缺失或不支持的内容 | 查询提示，不重新采集网站 |

离线核对关键词，不连接 Lark、不上传附件：

```powershell
python -X utf8 code/cli.py serve-bot --dry-run --keyword "2026第43周简报"
```

同一消息事件重复投递会跳过已完成回复，接收新关键词消息则再次回复。网络结果不确定时在 `code/runtime/keyword_bot` 保留 pending 状态，不自动重复发附件；需先核对会话再处理状态。日志不输出密钥或消息正文。文件查询仅允许匹配 `report_add/week` 的现有简报，不能用聊天内容指定任意本地路径。

官方参考：[Python SDK](https://github.com/larksuite/oapi-sdk-python)、[消息与文件接口](https://open.larksuite.com/document/uAjLw4CM/ukTMukTMukTM/reference/im-v1/introduction)。
