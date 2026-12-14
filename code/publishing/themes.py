"""Build thematic indexes from published weekly Markdown and sync existing Lark docs."""
import hashlib
import html
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from common.settings import CODE, ROOT, RUNTIME, read_json, write_json
from generation.summarizer import CATEGORIES
from generation.attachments import SUFFIXES


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def read_weeks(directory, first_week):
    directory = Path(directory)
    groups = {}
    for path in directory.glob('*.md'):
        match = re.fullmatch(r'(\d{4})第(\d{1,2})周简报(?:—(.+))?', path.stem)
        if not match or (match[3] and match[3] not in SUFFIXES):
            continue
        week = f'{match[1]}-{int(match[2]):02d}'
        if week >= first_week:
            groups.setdefault(week, {})[match[3] or 'legacy'] = path
    weeks = []
    for week, files in sorted(groups.items()):
        split = any(s in files for s in SUFFIXES)
        if split and not all(s in files for s in SUFFIXES):
            raise ValueError(f'两个附件不完整：{week}')
        selected = [files[s] for s in SUFFIXES] if split else [files['legacy']]
        entries, week_period = [], None
        for path in selected:
            text = path.read_text(encoding='utf-8-sig')
            period = re.search(r'^统计区间：\s*(\d{8}-\d{8})\s*$', text, re.M)
            if not period:
                raise ValueError(f'缺少统计区间：{path.name}')
            start, end = [datetime.strptime(p, '%Y%m%d').date() for p in period[1].split('-')]
            if start > end or f'{end.isocalendar()[0]}-{end.isocalendar()[1]:02d}' != week:
                raise ValueError(f'周次与统计区间不一致：{path.name}')
            if week_period is not None and week_period != period[1]:
                raise ValueError(f'两个附件统计区间不一致：{week}')
            week_period = period[1]
            category = CATEGORIES[0] if path.stem.endswith('—' + SUFFIXES[0]) else None
            current = None
            for line in text.splitlines():
                if line.startswith('## '):
                    header = line[3:].strip()
                    if header == 'Quisicosas系列' and category == CATEGORIES[0]:
                        continue
                    category = header if header not in ('来源统计', '付费与访问受限链接') else None
                    current = None
                elif re.match(r'^#{3,4} \d+、', line):
                    if category not in CATEGORIES:
                        raise ValueError(f'未知主题：{path.name}')
                    current = dict(category=category, title=re.sub(r'^#{3,4} \d+、', '', line).strip())
                    entries.append(current)
                elif line.startswith('来源：') and current:
                    current['source'] = line.strip()
                elif line.startswith('https://') and current:
                    if 'url' in current:
                        raise ValueError(f'条目含多个主链接：{path.name}')
                    current['url'] = line.strip()
            if any(not e.get('url') or not e.get('source') for e in entries):
                raise ValueError(f'简报条目缺少标题、来源或链接：{path.name}')
        if not entries:
            raise ValueError(f'没有正文条目：{week}')
        if len({e['url'] for e in entries}) != len(entries):
            raise ValueError(f'简报中有重复链接：{week}')
        weeks.append(dict(week=week, period=week_period, entries=entries))
    if not weeks:
        raise ValueError('没有可汇总的周简报')
    return sorted(weeks, key=lambda w: w['week'])


def render_theme(category, weeks):
    """Match the user's week/title/link/source template, with a real five-column table."""
    parts = []
    for week in weeks:
        parts += [f'<h1>{week["week"]}</h1>', f'<p>统计区间：{week["period"]}</p>', '<p><br></p>']
        for entry in week['entries']:
            if entry['category'] != category:
                continue
            title, url, source = [html.escape(entry[k], quote=True) for k in ('title', 'url', 'source')]
            parts += [f'<p>标题：<u>{title}</u></p>', f'<p>链接：<a href="{url}">{url}</a></p>',
                      f'<p>{source}</p>', '<p><br></p>']
    parts += ['<h1>统计来源</h1>', '<table><tr>']
    parts += [f'<td style="text-align:left">{c}</td>' for c in ('年-周', '统计区间', '统计篇数', '备注1', '备注2')]
    parts += ['</tr>']
    for week in weeks:
        count = sum(e['category'] == category for e in week['entries'])
        parts += ['<tr>'] + [f'<td style="text-align:left">{c}</td>' for c in (week['week'], week['period'], count, '', '')] + ['</tr>']
    return ''.join(parts + ['</table>'])


def prepare():
    config = read_json(CODE / 'config/theme-documents.json')
    if set(config['documents']) != set(CATEGORIES) or len(set(config['documents'].values())) != 3:
        raise ValueError('主题文档配置必须对应三个不同节点')
    weeks = read_weeks(ROOT / 'report_add/week', config['first_week'])
    result = []
    for category in CATEGORIES:
        content = render_theme(category, weeks)
        path = ROOT / 'report_add/themes' / f'{category}.html'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        result.append(dict(category=category, token=config['documents'][category], content=content,
                           digest=digest(content), count=sum(e['category'] == category for w in weeks for e in w['entries'])))
    return result


def all_blocks(client, document):
    items, token = [], ''
    while True:
        query = urlencode({'page_size': 500, 'document_revision_id': -1, **({'page_token': token} if token else {})})
        page = client.call(f'/docx/v1/documents/{document}/blocks?{query}')
        items.extend(page.get('items', []))
        if not page.get('has_more'):
            return items
        token = page['page_token']


def norm(text):
    return re.sub(r'[\s\u200b-\u200f\ufeff]', '', text)


def owned_blocks(blocks, plan):
    """Adopt the existing template only if every text element belongs to this index."""
    from collection.parsers import Page
    allowed = {norm(p) for p in Page(plan['content']).parts} | {norm(plan['category']), ''}
    for block in blocks:
        kind = block['block_type']
        if kind == 1:  # Document root/title is not replaced.
            continue
        if kind not in (2, 3, 4, 5, 31, 32):
            raise ValueError('主题文档含非索引内容，停止自动覆盖')
        for field in ('text', 'heading1', 'heading2', 'heading3'):
            elements = block.get(field, {}).get('elements', [])
            text = ''.join(e.get('text_run', {}).get('content', '') for e in elements)
            # Link and title runs can be split by formatting; compare whole paragraphs.
            if text and norm(text) not in allowed:
                # HTML parser emits label and linked/underlined content separately.
                if not any(norm(text) == prefix + item for prefix in ('标题：', '链接：') for item in allowed):
                    raise ValueError('主题文档存在人工新增或已变更的内容，停止自动覆盖')


def converted_batches(converted):
    blocks = {b['block_id']: b for b in converted['blocks']}
    batch, roots = [], []
    def tree(key):
        b = dict(blocks[key])
        b.pop('parent_id', None)
        if b.get('table'):
            b['table'] = dict(b['table'])
            b['table']['property'] = dict(b['table']['property'])
            b['table']['property'].pop('merge_info', None)
        return [b] + [desc for child in b.get('children', []) for desc in tree(child)]
    for key in converted['first_level_block_ids']:
        subtree = tree(key)
        if len(subtree) > 1000:
            raise ValueError('单个主题表格超过Lark嵌套块限制，请拆分年度汇总')
        if batch and (len(batch) + len(subtree) > 900 or len(roots) >= 40):
            yield roots, batch
            roots, batch = [], []
        roots.append(key)
        batch.extend(subtree)
    if batch:
        yield roots, batch


@contextmanager
def sync_lock():
    """OS lock is released even if the process crashes (no stale lock deletion)."""
    path = RUNTIME / 'publishing/themes.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        handle.seek(0)
        if not handle.read(1):
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError('主题同步已在运行') from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def sync_one(client, plan):
    state_path = RUNTIME / 'publishing' / f'theme-{plan["token"]}.json'
    state = read_json(state_path, {})
    if state.get('pending'):
        raise RuntimeError('上次主题同步结果不确定，请先核对云端及pending状态，禁止盲目重试')
    node = client.call('/wiki/v2/spaces/get_node?' + urlencode({'token': plan['token']}))['node']
    if node.get('obj_type') != 'docx' or node.get('title') != plan['category']:
        raise ValueError('主题节点类型或标题与配置不一致')
    document = node['obj_token']
    old = all_blocks(client, document)
    root = next(b for b in old if b['block_id'] == document)
    old_ids = root.get('children', [])
    fingerprint = digest(json.dumps(old, sort_keys=True, ensure_ascii=False))
    if state.get('remote_digest') and state['remote_digest'] != fingerprint:
        raise ValueError('云端主题文档在上次同步后被修改，先核对人工编辑，避免覆盖')
    if state.get('digest') == plan['digest'] and state.get('remote_digest') == fingerprint:
        return {'category': plan['category'], 'count': plan['count'], 'status': 'unchanged'}
    if not state.get('remote_digest'):
        owned_blocks(old, plan)
    converted = client.call('/docx/v1/documents/blocks/convert', 'POST', {'content_type': 'html', 'content': plan['content']})
    batches = list(converted_batches(converted))  # Validate all sizes before writing.
    # Keep the old body until every replacement block has been inserted successfully.
    state.update(pending='append', digest=plan['digest'], document_id=document, previous_blocks=old)
    write_json(state_path, state)
    inserted = []
    for roots, descendants in batches:
        result = client.call(f'/docx/v1/documents/{document}/blocks/{document}/descendant', 'POST',
                             {'children_id': roots, 'descendants': descendants, 'index': -1})
        children = result.get('children', [])
        if len(children) != len(roots):
            raise RuntimeError('Lark未返回完整插入结果，保留旧内容并停止')
        inserted.extend(b['block_id'] for b in children)
    current = all_blocks(client, document)
    current_root = next(b for b in current if b['block_id'] == document)
    if current_root.get('children', []) != old_ids + inserted:
        raise RuntimeError('同步期间远端结构发生变化，保留旧内容并停止')
    current_by_id = {b['block_id']: b for b in current}
    if any(current_by_id.get(b['block_id']) != b for b in old if b['block_id'] != document):
        raise RuntimeError('同步期间原内容被编辑，保留旧内容并停止')
    state['pending'] = 'replace_old'
    write_json(state_path, state)
    # Delete only the original prefix; staged replacement remains on the page.
    for remaining in range(len(old_ids), 0, -500):
        client.call(f'/docx/v1/documents/{document}/blocks/{document}/children/batch_delete', 'DELETE',
                    {'start_index': 0, 'end_index': min(remaining, 500)})
    final = all_blocks(client, document)
    if next(b for b in final if b['block_id'] == document).get('children', []) != inserted:
        raise RuntimeError('主题文档最终结构核验失败，保持pending状态')
    state.update(pending=None, remote_digest=digest(json.dumps(final, sort_keys=True, ensure_ascii=False)))
    write_json(state_path, state)
    return {'category': plan['category'], 'count': plan['count'], 'status': 'synced'}


def sync(plans=None, client=None):
    from publishing.lark import Lark
    plans = plans if plans is not None else prepare()
    with sync_lock():
        client = client or Lark()
        return [sync_one(client, plan) for plan in plans]
