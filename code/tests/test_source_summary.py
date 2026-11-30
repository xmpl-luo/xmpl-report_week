import re
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.settings import CODE, ROOT, read_json
from generation.render import render


class SourceSummaryTests(unittest.TestCase):
    def test_restricted_links_are_separate_and_not_counted(self):
        entry = dict(title='正文', category='游戏机制与产品设计', points=['已核实摘要'],
                     published='2026-11-24', url='https://example.com/article', source='Naavik')
        restricted = [dict(title='付费文章', source='Substack', published='2026-11-25',
                           url='https://example.com/paid', status='需付费订阅'),
                      dict(title='区间外文章', source='Substack', published='2026-11-30',
                           url='https://example.com/later', status='访问受限')]
        report = render(date(2026,11,23), date(2026,11,29), [entry], [], restricted)
        self.assertIn('1. 付费文章\n\n   链接：[https://example.com/paid]', report)
        self.assertNotIn('区间外文章', report)
        self.assertIn('| Substack | 0 |', report)
        self.assertIn('| **合计** | **1** |', report)

    def test_week_43_matches_approved_table(self):
        bundle = read_json(CODE / 'editorial/reviews/20261019-20261115.json')
        entries = [e for e in bundle['entries'] if '2026-10-19' <= e['published'] <= '2026-10-25']
        report = render(date(2026,10,19), date(2026,10,25), entries, bundle['coverage'])
        footer = report.split('## 来源统计\n',1)[1]
        self.assertEqual(footer, (ROOT / 'report_add/week/2026第43周简报.md').read_text(encoding='utf-8').split('## 来源统计\n',1)[1])
        self.assertEqual(len(re.findall(r'^### \d+、',report,re.M)),11)
        for source, count in [('Game Developer',6),('Naavik',2),('Substack',1),('Fandom',2)]:
            self.assertIn(f'| {source} | {count} |',footer)
        self.assertIn('| --- | :--- |',footer)
        self.assertIn('| **合计** | **11** |',footer)

    def test_websites_group_publications_and_keep_zero_counts(self):
        entries = [dict(title='条目',category='游戏机制与产品设计',points=['摘要'],
                        published='2026-11-10',url='https://example.com/article',source=source)
                   for source in ['Fandom · A Wiki','Fandom / Game Wiki','Substack · Other', 'Naavik','New Site']]
        report = render(date(2026,11,9),date(2026,11,15),entries,[])
        for row in ['| Fandom | 2 |','| Substack | 1 |','| Naavik | 1 |',
                    '| GameRefinery | 0 |','| New Site | 1 |','| **合计** | **5** |']:
            self.assertIn(row,report)
