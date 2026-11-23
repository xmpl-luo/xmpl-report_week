import base64
import hashlib
import hmac
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from publishing import webhook
from common.settings import read_json


class WebhookTests(unittest.TestCase):
    def test_signature_matches_official_empty_message_algorithm(self):
        payload = webhook.sign_payload({"msg_type": "interactive"}, "test-secret", 1599360473)
        expected = base64.b64encode(hmac.new(
            b"1599360473\ntest-secret", b"", hashlib.sha256).digest()).decode()
        self.assertEqual(payload["sign"], expected)
        self.assertEqual(payload["timestamp"], "1599360473")

    def test_unicode_long_line_preserved_and_byte_limited(self):
        text = "摘要🙂" * 5000 + "\nhttps://example.com/article\n"
        chunks = webhook.split_markdown(text)
        self.assertEqual("".join(chunks), text)
        self.assertTrue(all(len(part.encode("utf-8")) <= 12000 for part in chunks))
        self.assertIn("https://example.com/article\n", chunks[-1])
        with self.assertRaises(ValueError):
            webhook.split_markdown("  \n")

    def test_success_is_not_sent_twice_and_failure_is_not_retried(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report = root / "report.md"
            report.write_text("# Weekly brief\n\nBody", encoding="utf-8")
            with patch.object(webhook, "RUNTIME", root), patch.dict(os.environ, {
                "LARK_WEBHOOK_URL": "https://example.com/test", "LARK_WEBHOOK_SECRET": "test"
            }), patch.object(webhook.time, "sleep"), patch.object(webhook, "api", return_value={"code": 0}) as api:
                webhook.send_webhook(report)
                webhook.send_webhook(report)
                self.assertEqual(api.call_count, 1)
                self.assertIn("sign", api.call_args.kwargs["data"])
                failed = root / "failed.md"
                failed.write_text("# Failed report", encoding="utf-8")
                api.side_effect = RuntimeError("network uncertain")
                with self.assertRaises(RuntimeError):
                    webhook.send_webhook(failed)
                count = api.call_count
                with self.assertRaises(RuntimeError):
                    webhook.send_webhook(failed)
                self.assertEqual(api.call_count, count)
                self.assertEqual(read_json(root / "publishing/failed.webhook.json")["pending"], 1)
