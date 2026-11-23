import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from interactions.keywords import resolve_keyword
from interactions.lark_bot import BriefResponder


class KeywordBotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.reports = self.root / "reports"
        self.reports.mkdir()
        for week in (43, 46):
            (self.reports / f"2026第{week}周简报.md").write_text("# Brief", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def message(self, chat_type="p2p", text="2026第43周简报"):
        return dict(message_id="om_test", chat_type=chat_type, message_type="text",
                    content=json.dumps({"text": text}))

    def test_keywords_and_invalid_paths(self):
        for text in ("2026年第43周简报", "2026第43周简报", "第４３周", "43周简报"):
            self.assertEqual(resolve_keyword(text, self.reports, 2026)[0].name, "2026第43周简报.md")
        self.assertEqual(resolve_keyword("最新简报", self.reports)[0].name, "2026第46周简报.md")
        for text in ("2026第99周简报", "2026第44周简报", "../../.env"):
            path, reply = resolve_keyword(text, self.reports)
            self.assertIsNone(path)
            self.assertTrue(reply)

    def test_file_reply_once_across_restart(self):
        sender = Mock()
        sender.upload.return_value = "file_test"
        sender.reply.return_value = "om_reply"
        for _ in range(2):
            BriefResponder(sender, self.root / "state", self.reports).handle(self.message())
        sender.upload.assert_called_once_with(self.reports / "2026第43周简报.md")
        self.assertEqual(sender.reply.call_args.args[:3], ("om_test", "file", {"file_key": "file_test"}))
        self.assertEqual(sender.reply.call_count, 1)

    def test_group_ignored_and_missing_report_gets_text(self):
        sender = Mock()
        sender.reply.return_value = "om_reply"
        bot = BriefResponder(sender, self.root / "state", self.reports)
        bot.handle(self.message("group"))
        sender.reply.assert_not_called()
        bot.handle(self.message(text="2026第44周简报"))
        sender.upload.assert_not_called()
        self.assertEqual(sender.reply.call_args.args[1], "text")

    def test_uncertain_reply_not_retried(self):
        sender = Mock()
        sender.upload.return_value = "file_test"
        sender.reply.side_effect = RuntimeError("timeout")
        bot = BriefResponder(sender, self.root / "state", self.reports)
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                bot.handle(self.message())
        self.assertEqual(sender.upload.call_count, 1)
        self.assertEqual(sender.reply.call_count, 1)
