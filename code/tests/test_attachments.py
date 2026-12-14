import json
import re
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.periods import parse_date, previous_week, belongs_to_period
from common.settings import CODE, ROOT
from collection.parsers import published_day, feed_entries
from generation.attachments import render_attachments, SUFFIXES
from interactions.keywords import report_attachments
from interactions.lark_bot import BriefResponder


class AttachmentTests(unittest.TestCase):
    def test_flat_pair_inventory_and_theme_counts(self):
        from interactions.keywords import resolve_keyword
        from publishing.themes import read_weeks
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for suffix in SUFFIXES:
                name = f'2026第50周简报—{suffix}.md'
                (root/name).write_bytes((ROOT/'report_add/week'/name).read_bytes())
            path, message = resolve_keyword('最新简报', root)
            self.assertIsNone(message)
            self.assertEqual(len(report_attachments(path)), 2)
            self.assertIn('2026第50周简报', resolve_keyword('简报列表', root)[1])
            weeks = read_weeks(root, '2026-50')
            self.assertEqual(len(weeks), 1)
            entries = weeks[0]['entries']
            self.assertEqual(len(entries), 48)
            self.assertEqual([sum(e['category'] == c for e in entries) for c in
                              ('游戏机制与产品设计','开发访谈与实践','市场洞察与运营')], [16,9,23])
            (root/'2026第50周简报.md').write_text('obsolete combined report', encoding='utf8')
            self.assertEqual(read_weeks(root, '2026-50'), weeks)
            (root/f'2026第50周简报—{SUFFIXES[1]}.md').unlink()
            with self.assertRaisesRegex(ValueError, '不完整'):
                read_weeks(root, '2026-50')

    def test_utc_sunday_boundary_and_monday_exclusion(self):
        self.assertEqual(published_day('2026-12-13T23:59:59Z'), '2026-12-13')
        self.assertEqual(published_day('2026-12-14T00:00:00Z'), '2026-12-14')
        self.assertEqual(published_day('2026-12-14T00:48:29+08:00'), '2026-12-13')
        self.assertEqual(parse_date(datetime.fromisoformat('2026-12-14T00:48:29+08:00')), date(2026,12,13))
        self.assertEqual(previous_week(datetime.fromisoformat('2026-12-14T00:48:29+08:00')),
                         (date(2026,11,30), date(2026,12,6)))

    def test_cross_period_retention_is_explicit_and_window_specific(self):
        e = dict(published='2026-12-06')
        first, last = date(2026,12,7), date(2026,12,13)
        self.assertFalse(belongs_to_period(e, first, last))
        e['period_exception'] = dict(start=str(first), end=str(last), reason='用户明确要求保留')
        self.assertTrue(belongs_to_period(e, first, last))
        self.assertFalse(belongs_to_period(e, date(2026,12,14), date(2026,12,20)))

    def test_week50_all_articles_points_links_and_counts(self):
        r = json.loads((CODE/'editorial/reviews/20261207-20261213.json').read_text(encoding='utf8'))
        pair = render_attachments(date(2026,12,7), date(2026,12,13), r['entries'], r['restricted_candidates'])
        a,b = pair.values()
        self.assertEqual(len(re.findall(r'^#{3,4} \d+、',a,re.M)),16)
        self.assertEqual(len(re.findall(r'^### \d+、',b,re.M)),32)
        self.assertEqual(a.count('### Quisicosas 2026-12-'),7)
        self.assertIn('| Substack | 9 |',a)
        self.assertIn('| **合计** | **16** |',a)
        self.assertIn('| **合计** | **32** |',b)
        self.assertIn('https://quisicosas.substack.com/p/quisicosas-del-13122026',a)
        self.assertIn('https://naavik.substack.com/p/gta-vi-and-take-twos-post-launch',b)
        for e in r['entries']:
            body=a if e['category']=='游戏机制与产品设计' else b
            self.assertIn(e['title'],body)
            self.assertIn(e['url'],body)
            for point in e['points']:self.assertIn(point,body)
        for e in r['restricted_candidates']:
            self.assertIn('链接：['+e['url']+']',a)
            self.assertNotIn(e['url'],b)
        for removed in ('UTC','单个游戏专题','多游戏与综合设计','本期完整条目清单','跨期保留说明','筛选边界：','| 序号 |'):
            self.assertNotIn(removed,a+b)
        normal=[e for e in r['entries'] if e['category']=='游戏机制与产品设计' and 'quisicosas.substack.com' not in e['url']]
        self.assertLess(max(a.index(e['title']) for e in normal if e['design_kind']=='single_game'),
                        min(a.index(e['title']) for e in normal if e['design_kind']=='roundup'))
        for filename,content in pair.items():
            actual=ROOT/'report_add/week'/filename
            self.assertEqual(actual.read_text(encoding='utf8'),content)

    def test_bot_pair_complete_and_idempotent(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);path=root/'2026第50周简报.md'
            target=root
            files=[target/f'{path.stem}—{s}.md' for s in SUFFIXES]
            files[0].write_text('first',encoding='utf8')
            with self.assertRaises(ValueError):report_attachments(path)
            files[1].write_text('second',encoding='utf8')
            sender=Mock();sender.upload.side_effect=['file1','file2'];sender.reply.return_value='reply'
            message=dict(chat_type='p2p',message_type='text',message_id='om_pair',content=json.dumps({'text':'2026第50周简报'}))
            for _ in range(2):BriefResponder(sender,root/'state',root).handle(message)
            self.assertEqual([c.args[0] for c in sender.upload.call_args_list],files)
            self.assertEqual(sender.reply.call_count,2)
            self.assertNotEqual(sender.reply.call_args_list[0].args[-1],sender.reply.call_args_list[1].args[-1])

    def test_existing_attachment_blocks_all_output_writes(self):
        from cli import main
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);target=root/'report_add/week';target.mkdir(parents=True)
            protected=target/f'2026第50周简报—{SUFFIXES[1]}.md'
            protected.write_text('人工修改待审核',encoding='utf8')
            with patch('cli.ROOT',root), patch('cli.RUNTIME',root/'runtime'), patch('cli.load_env'):
                with self.assertRaisesRegex(ValueError,'拒绝覆盖'):
                    main(['generate','--start','20261207','--end','20261213','--curated',
                          str(CODE/'editorial/reviews/20261207-20261213.json'),'--local-only'])
            self.assertFalse((root/'report_add/week/2026第50周简报.md').exists())
            self.assertEqual(protected.read_text(encoding='utf8'),'人工修改待审核')

    def test_uncertain_second_attachment_is_not_resent(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);path=root/'2026第50周简报.md'
            target=root
            for suffix in SUFFIXES:(target/f'{path.stem}—{suffix}.md').write_text(suffix,encoding='utf8')
            sender=Mock();sender.upload.side_effect=['file1','file2'];sender.reply.side_effect=['reply1',RuntimeError('timeout')]
            message=dict(chat_type='p2p',message_type='text',message_id='om_fail',content=json.dumps({'text':'2026第50周简报'}))
            for _ in range(2):
                with self.assertRaises(RuntimeError):BriefResponder(sender,root/'state',root).handle(message)
            self.assertEqual(sender.reply.call_count,2)
