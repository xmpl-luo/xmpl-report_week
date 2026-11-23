"""Private-chat keyword bot. Long connection needs an enabled custom app bot."""
import hashlib
import json
import logging
import os
import queue
import threading
import uuid

from common.settings import RUNTIME, read_json, write_json
from interactions.keywords import resolve_keyword


class BriefResponder:
    def __init__(self, sender, state_dir=None, report_dir=None):
        self.sender = sender
        self.state_dir = state_dir or RUNTIME / "keyword_bot"
        self.report_dir = report_dir
        self.lock = threading.Lock()

    def handle(self, message):
        # Reply only to private text messages. Never forward a file to another chat.
        if message.get("chat_type") != "p2p" or message.get("message_type") != "text":
            return
        message_id = message.get("message_id")
        if not isinstance(message_id, str) or not message_id:
            return
        try:
            text = json.loads(message.get("content", "{}"))["text"]
        except (ValueError, KeyError, TypeError):
            return
        if not isinstance(text, str):
            return
        with self.lock:
            self._respond(message_id, text)

    def _respond(self, message_id, text):
        path, reply_text = resolve_keyword(text, self.report_dir)
        state_path = self.state_dir / (hashlib.sha256(message_id.encode()).hexdigest() + ".json")
        state = read_json(state_path, {})
        if state.get("complete"):
            return
        # The same UUID lets Lark deduplicate a response if an event is redelivered.
        request_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, "xmpl-brief:" + message_id))
        if state.get("pending"):
            raise RuntimeError("上次回复结果不确定，请核对机器人会话后处理 keyword_bot 状态")
        if "content" not in state:
            if path:
                state["content"] = {"file_key": self.sender.upload(path)}
                state["msg_type"] = "file"
            else:
                state["content"] = {"text": reply_text}
                state["msg_type"] = "text"
            write_json(state_path, state)
        state["pending"] = True
        write_json(state_path, state)
        response_id = self.sender.reply(message_id, state["msg_type"], state["content"], request_uuid)
        state.update(complete=True, pending=False, response_id=response_id)
        write_json(state_path, state)
        print("已回复简报附件" if state["msg_type"] == "file" else "已回复简报查询提示", flush=True)


def run():
    app_id, app_secret = os.getenv("LARK_APP_ID"), os.getenv("LARK_APP_SECRET")
    if not app_id or not app_secret:
        raise ValueError("单聊机器人需要配置 LARK_APP_ID 和 LARK_APP_SECRET；Webhook密钥不能代替应用密钥")
    try:
        import lark_oapi as lark
        from publishing.attachments import AttachmentSender
    except ImportError:
        raise RuntimeError("请先安装 code/config/requirements-bot.txt 中的官方SDK") from None
    domain = "https://open.larksuite.com"
    client = lark.Client.builder().app_id(app_id).app_secret(app_secret).domain(domain).build()
    responder = BriefResponder(AttachmentSender(client))
    jobs = queue.Queue(maxsize=100)

    def worker():
        while True:
            item = jobs.get()
            try:
                responder.handle(item)
            except Exception as error:
                # Keep credentials/content out of logs, including SDK exception text.
                print(f"简报回复失败（{type(error).__name__}），请检查应用权限及发送状态", flush=True)
            finally:
                jobs.task_done()

    def receive(data):
        event = data.event
        if event.sender.sender_type != "user":
            return
        message = event.message
        if message.chat_type == "p2p" and message.message_type == "text":
            # Return quickly so file upload cannot delay the event acknowledgement.
            jobs.put_nowait({"chat_type": message.chat_type, "message_type": message.message_type,
                            "message_id": message.message_id, "content": message.content})

    threading.Thread(target=worker, daemon=True).start()
    handler = lark.EventDispatcherHandler.builder("", "").register_p2_im_message_receive_v1(receive).build()
    logging.getLogger("Lark").setLevel(logging.CRITICAL)
    connection = lark.ws.Client(app_id, app_secret, domain=domain, event_handler=handler,
                                log_level=lark.LogLevel.CRITICAL)
    print("简报机器人启动中；请在应用后台启用长连接并订阅接收消息事件。", flush=True)
    connection.start()
