import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.settings import ROOT, read_json
from publishing import themes


class FakeLark:
    def __init__(self):
        self.blocks = [dict(block_id='doc', block_type=1, children=['old']),
                       dict(block_id='old', block_type=3, heading1={'elements': [{'text_run': {'content': '2026-43'}}]})]
        self.writes = 0
        self.fail_insert = False

    def call(self, path, method='GET', data=None):
        if path.startswith('/wiki/'):
            return {'node': {'obj_type': 'docx', 'title': '游戏机制与产品设计', 'obj_token': 'doc'}}
        if '/blocks?' in path:
            return {'items': copy.deepcopy(self.blocks), 'has_more': False}
        if path.endswith('/convert'):
            return {'first_level_block_ids': ['converted'], 'blocks': [
                {'block_id': 'converted', 'block_type': 2, 'text': {'elements': [{'text_run': {'content': 'new'}}]}}]}
        self.writes += 1
        if path.endswith('/descendant'):
            if self.fail_insert:
                raise RuntimeError('uncertain write')
            self.blocks[0]['children'].append('new')
            self.blocks.append({'block_id': 'new', 'block_type': 2, 'text': {'elements': [{'text_run': {'content': 'new'}}]}})
            return {'children': [{'block_id': 'new'}]}
        if path.endswith('/batch_delete'):
            self.assert_delete(data)
            ids = self.blocks[0]['children'][data['start_index']:data['end_index']]
            self.blocks[0]['children'] = self.blocks[0]['children'][data['end_index']:]
            self.blocks = [b for b in self.blocks if b['block_id'] not in ids]
            return {}
        raise AssertionError(path)

    def assert_delete(self, data):
        assert data == {'start_index': 0, 'end_index': 1}
        assert 'new' in self.blocks[0]['children'], 'must insert new body before removing old body'


class ThemeTests(unittest.TestCase):
    def plan(self):
        content = '<h1>2026-43</h1><p>标题：<u>A &amp; B</u></p>'
        return dict(category='游戏机制与产品设计', token='node', count=1,
                    content=content, digest=themes.digest(content))

    def test_five_weeks_have_exact_counts_and_metadata(self):
        weeks = themes.read_weeks(ROOT / 'report_add/week', '2026-43')
        self.assertEqual([w['week'] for w in weeks[:5]], [f'2026-{w}' for w in range(43, 48)])
        five = weeks[:5]
        self.assertEqual(sum(len(w['entries']) for w in five), 56)
        for category, counts in [('游戏机制与产品设计', [3, 4, 6, 6, 5]),
                                 ('开发访谈与实践', [6, 8, 1, 5, 3]),
                                 ('市场洞察与运营', [2, 1, 2, 2, 2])]:
            self.assertEqual([sum(e['category'] == category for e in w['entries']) for w in five], counts)
            rendered = themes.render_theme(category, five)
            self.assertEqual(rendered.count('标题：'), sum(counts))
            self.assertEqual(rendered.count('<table>'), 1)
            self.assertIn('style="text-align:left"', rendered)
            for w in five:
                self.assertIn(f'<h1>{w["week"]}</h1>', rendered)
            self.assertIn('备注1', rendered)
            self.assertIn('备注2', rendered)

    def test_duplicate_links_and_unknown_category_fail_before_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / '2026第47周简报.md'
            base = '统计区间：20261116-20261122\n## 游戏机制与产品设计\n'
            entry = '### 1、A\n来源：Site｜发布日期：2026-11-19\nhttps://example.com/a\n'
            p.write_text(base + entry + entry, encoding='utf8')
            with self.assertRaisesRegex(ValueError, '重复链接'):
                themes.read_weeks(Path(tmp), '2026-43')
            p.write_text(base.replace('游戏机制与产品设计', '未知') + entry, encoding='utf8')
            with self.assertRaisesRegex(ValueError, '未知主题'):
                themes.read_weeks(Path(tmp), '2026-43')

    def test_html_escapes_titles_and_links(self):
        weeks = [dict(week='2026-47', period='20261116-20261122', entries=[dict(
            category='游戏机制与产品设计', title='A < B & C', url='https://example.com/?a=1&b=2', source='来源：A')])]
        result = themes.render_theme('游戏机制与产品设计', weeks)
        self.assertIn('A &lt; B &amp; C', result)
        self.assertIn('?a=1&amp;b=2', result)

    def test_conversion_preserves_table_tree_and_removes_merge_info(self):
        converted = {'first_level_block_ids': ['t'], 'blocks': [
            {'block_id': 't', 'block_type': 31, 'children': ['c'], 'table': {'property': {'merge_info': []}}},
            {'block_id': 'c', 'parent_id': 't', 'block_type': 32, 'children': ['p']},
            {'block_id': 'p', 'parent_id': 'c', 'block_type': 2}]}
        roots, blocks = list(themes.converted_batches(converted))[0]
        self.assertEqual(roots, ['t'])
        self.assertEqual([b['block_id'] for b in blocks], ['t', 'c', 'p'])
        self.assertNotIn('merge_info', blocks[0]['table']['property'])
        self.assertNotIn('parent_id', blocks[1])
        self.assertIn('merge_info', converted['blocks'][0]['table']['property'])

    def test_adoption_rejects_unrelated_manual_content(self):
        themes.owned_blocks(FakeLark().blocks, self.plan())
        blocks = FakeLark().blocks
        blocks[1]['heading1']['elements'][0]['text_run']['content'] = '人工备注，请保留'
        with self.assertRaises(ValueError):
            themes.owned_blocks(blocks, self.plan())

    def test_sync_replaces_after_insert_then_is_idempotent_and_guards_edits(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(themes, 'RUNTIME', Path(tmp)):
            client = FakeLark()
            self.assertEqual(themes.sync_one(client, self.plan())['status'], 'synced')
            self.assertEqual(client.blocks[0]['children'], ['new'])
            writes = client.writes
            self.assertEqual(themes.sync_one(client, self.plan())['status'], 'unchanged')
            self.assertEqual(client.writes, writes)
            client.blocks[-1]['text']['elements'][0]['text_run']['content'] = 'manual edit'
            with self.assertRaisesRegex(ValueError, '修改'):
                themes.sync_one(client, self.plan())

    def test_uncertain_insert_preserves_old_body_and_blocks_retry(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(themes, 'RUNTIME', Path(tmp)):
            client = FakeLark()
            client.fail_insert = True
            with self.assertRaises(RuntimeError):
                themes.sync_one(client, self.plan())
            self.assertEqual(client.blocks[0]['children'], ['old'])
            state = read_json(Path(tmp) / 'publishing/theme-node.json')
            self.assertEqual(state['pending'], 'append')
            self.assertIn('previous_blocks', state)
            with self.assertRaisesRegex(RuntimeError, '禁止盲目重试'):
                themes.sync_one(client, self.plan())


if __name__ == '__main__':
    unittest.main()
