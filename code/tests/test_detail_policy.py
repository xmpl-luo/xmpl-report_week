import json
import os
import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from generation.summarizer import summarize, summary_cache_key, validate, validate_detail


class DetailPolicyTests(unittest.TestCase):
    def entry(self, **changes):
        return dict(title='游戏案例', category='游戏机制与产品设计', points=['介绍玩法。'], **changes)

    def test_legacy_render_validation_stays_compatible(self):
        validate(self.entry())
        with self.assertRaisesRegex(ValueError, '摘要过于笼统'):
            validate_detail(self.entry())

    def test_evidence_limit_allows_short_intro_but_requires_a_reason(self):
        validate_detail(self.entry(detail_exception='仅取得公开播客简介，无法核实完整访谈内容。'))
        for reason in ('', '太短', None):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                validate_detail(self.entry(detail_exception=reason))

    def test_policy_change_invalidates_cache(self):
        article = {'title': '案例', 'text': '原文', 'scope': '游戏'}
        old = summary_cache_key(article)
        self.assertEqual(old, summary_cache_key(dict(reversed(list(article.items())))))
        with patch('generation.summarizer.SUMMARY_INSTRUCTIONS', '新版详细规则'):
            self.assertNotEqual(old, summary_cache_key(article))

    def test_curated_generate_rejects_short_entry_before_writing(self):
        from cli import main
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'review.json'
            entry = self.entry()
            entry.update(url='https://example.com/game', source='GameRefinery', published='2026-12-10')
            path.write_text(json.dumps({'entries': [entry], 'coverage': ['原文核实']}), encoding='utf8')
            with patch('cli.load_env'), self.assertRaisesRegex(ValueError, '摘要过于笼统'):
                main(['generate', '--start', '20261207', '--end', '20261213',
                      '--curated', str(path), '--local-only'])

    def test_model_prompt_and_output_are_both_checked(self):
        short = dict(relevant=True, **self.entry(), detail_exception='')
        response = {'status': 'completed', 'output': [{'content': [
            {'type': 'output_text', 'text': json.dumps(short, ensure_ascii=False)}]}]}
        article = dict(title='原文', text='完整原文', scope='游戏',
                       url='https://example.com/game', source='GameRefinery', published='2026-12-10')
        with patch.dict(os.environ, OPENAI_API_KEY='test', OPENAI_MODEL='test'), \
                patch('generation.summarizer.api', return_value=response) as api:
            with self.assertRaisesRegex(ValueError, '摘要过于笼统'):
                summarize(article)
        prompt = api.call_args.kwargs['data']['instructions']
        self.assertIn('三个四选一提示表各抛两次硬币', prompt)
        self.assertIn('不能为增加细节凭空补数字', prompt)

    def test_current_detailed_brief_passes(self):
        path = Path(__file__).resolve().parents[1] / 'editorial/reviews/20261207-20261213.json'
        entries = json.loads(path.read_text(encoding='utf8'))['entries']
        self.assertEqual(len(entries), 48)
        self.assertEqual(len({entry['url'] for entry in entries}), 48)
        for entry in entries:
            with self.subTest(title=entry['title']):
                validate_detail(entry)


if __name__ == '__main__':
    unittest.main()
