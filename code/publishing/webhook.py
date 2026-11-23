"""Send weekly Markdown to a Lark group custom bot; no cloud document required."""
import base64
import hashlib
import hmac
import os
import time

from common.http import api
from common.settings import RUNTIME, read_json, write_json


def split_markdown(markdown, limit=12000):
    """Split by UTF-8 bytes, retaining every character including long lines."""
    if not markdown.strip():
        raise ValueError("拒绝发送空白简报")
    chunks, current, size = [], [], 0
    for line in markdown.splitlines(keepends=True):
        width = len(line.encode("utf-8"))
        if size + width > limit and current:
            chunks.append("".join(current))
            current, size = [], 0
        if width <= limit:
            current.append(line)
            size += width
            continue
        for char in line:
            width = len(char.encode("utf-8"))
            if size + width > limit:
                chunks.append("".join(current))
                current, size = [], 0
            current.append(char)
            size += width
    if current:
        chunks.append("".join(current))
    return chunks


def build_cards(path):
    chunks = split_markdown(path.read_text(encoding="utf-8-sig"))
    return [{"msg_type": "interactive", "card": {
        "header": {"title": {"tag": "plain_text", "content": f"{path.stem} ({i+1}/{len(chunks)})"}},
        "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": chunk}}]
    }} for i, chunk in enumerate(chunks)]


def sign_payload(payload, secret, timestamp=None):
    """Lark uses timestamp + newline + secret as HMAC key, with an empty message."""
    timestamp = str(int(time.time()) if timestamp is None else timestamp)
    sign = base64.b64encode(hmac.new(
        f"{timestamp}\n{secret}".encode("utf-8"), b"", hashlib.sha256
    ).digest()).decode("ascii")
    return {**payload, "timestamp": timestamp, "sign": sign}


def send_webhook(path):
    url = os.getenv("LARK_WEBHOOK_URL")
    if not url:
        raise ValueError("未配置 LARK_WEBHOOK_URL")
    markdown = path.read_text(encoding="utf-8")
    digest = hashlib.sha256(markdown.encode()).hexdigest()
    state_path = RUNTIME / "publishing" / (path.stem + ".webhook.json")
    state = read_json(state_path, {"sent":0, "digest":digest})
    if state["digest"] != digest or state.get("pending"):
        raise RuntimeError("内容变化或上次发送结果不确定，请核对群消息后处理状态文件")
    cards = build_cards(path)
    for index in range(state["sent"], len(cards)):
        payload = cards[index]
        secret = os.getenv("LARK_WEBHOOK_SECRET")
        if secret:
            payload = sign_payload(payload, secret)
        state["pending"] = index + 1
        write_json(state_path, state)
        result = api(url, method="POST", data=payload)
        code = result.get("code", result.get("StatusCode", 0))
        if code != 0:
            raise RuntimeError(f"Lark API错误码：{code}")
        state.update(sent=index+1, pending=None)
        write_json(state_path, state)
        time.sleep(1)
    return state
