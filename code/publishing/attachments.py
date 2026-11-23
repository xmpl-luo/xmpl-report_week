"""Upload an IM file and reply to the requesting message via the official SDK."""
import json


class AttachmentSender:
    def __init__(self, client):
        self.client = client

    @staticmethod
    def check(response, operation):
        if not response.success():
            # Do not log raw response bodies, tokens or request headers.
            raise RuntimeError(f"{operation}失败，Lark错误码：{response.code}")
        return response.data

    def upload(self, path):
        from lark_oapi.api.im.v1 import CreateFileRequest, CreateFileRequestBody
        with path.open("rb") as stream:
            request = CreateFileRequest.builder().request_body(
                CreateFileRequestBody.builder().file_type("stream")
                .file_name(path.name).file(stream).build()
            ).build()
            data = self.check(self.client.im.v1.file.create(request), "上传附件")
        return data.file_key

    def reply(self, message_id, msg_type, content, request_uuid):
        from lark_oapi.api.im.v1 import ReplyMessageRequest, ReplyMessageRequestBody
        request = ReplyMessageRequest.builder().message_id(message_id).request_body(
            ReplyMessageRequestBody.builder().msg_type(msg_type)
            .content(json.dumps(content, ensure_ascii=False)).uuid(request_uuid).build()
        ).build()
        data = self.check(self.client.im.v1.message.reply(request), "回复消息")
        return data.message_id
