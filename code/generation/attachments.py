"""Approved two-attachment layout, independent of the full archival weekly report."""
import re
from collections import Counter
from urllib.parse import urlsplit

from common.periods import title_for
from generation.render import SOURCE_ORDER, source_website
from generation.summarizer import CATEGORIES, validate

SUFFIXES = ('游戏机制与产品设计', '开发访谈与市场运营')


def is_quisicosas(entry):
    return urlsplit(entry['url']).hostname == 'quisicosas.substack.com'


def series_date(entry):
    match = re.search(r'/quisicosas-del-(\d{2})(\d{2})(\d{4})(?:$|[/?#])', entry['url'])
    if match:
        return f'{match[3]}-{match[2]}-{match[1]}'
    return entry.get('original_date', entry['published'])


def source_line(entry):
    # Reviewed source/date labels (Wiki creation, podcast introduction, original date).
    if entry.get('source_line'):
        return re.sub(r'[（(]UTC[）)]', '', entry['source_line'])
    label = {'curated_card': '导览收录日期', 'wiki_article': '条目首次发布日期',
             'wiki_revision': '内容修订发布日期'}.get(entry.get('evidence_kind'), '发布日期')
    return f"来源：{entry['source']}｜{label}：{entry['published']}"


def block(entry, number, level=3):
    validate(entry)
    lines = ['#' * level + f" {number}、{entry['title']}", '']
    for i, point in enumerate(entry['points'], 1):
        lines += [f'{i}. {point}', '']
    lines += [source_line(entry), '', entry['url'], '']
    if entry.get('original_url'):
        lines += [f"关联原文：{entry['original_url']}", '']
    return lines


def statistics(entries):
    counts = Counter(source_website(e['source']) for e in entries)
    sources = [*SOURCE_ORDER, *sorted(set(counts) - set(SOURCE_ORDER))]
    return ['## 来源统计', '', '| 来源网站 | 信息条数 |', '| :--- | :--- |',
            *[f'| {s} | {counts[s]} |' for s in sources],
            f'| **合计** | **{len(entries)}** |', '']


def render_attachments(start, end, entries, restricted_candidates=()):
    if not entries or len({e['url'] for e in entries}) != len(entries):
        raise ValueError('附件条目为空或含重复原文链接')
    if any(e['category'] not in CATEGORIES for e in entries):
        raise ValueError('附件存在未知主题')
    title = title_for(start, end)
    def header(suffix):
        return [f'# {title}—{suffix}', '', f'统计区间：{start:%Y%m%d}-{end:%Y%m%d}', '']
    design = [e for e in entries if e['category'] == CATEGORIES[0]]
    other = [e for e in entries if e['category'] != CATEGORIES[0]]
    a, b = header(SUFFIXES[0]), header(SUFFIXES[1])
    normal = sorted((e for e in design if not is_quisicosas(e)), key=lambda e: (
        e.get('design_kind', 'single_game') != 'single_game', e['published'], e['url']))
    series = sorted((e for e in design if is_quisicosas(e)), key=lambda e: (series_date(e), e['url']))
    for n, entry in enumerate(normal, 1):
        a += block(entry, n)
    if series:
        a += ['## Quisicosas系列', '', '以下按日期排列，每期汇总计一篇文章。', '']
    for n, entry in enumerate(series, len(normal) + 1):
        a += [f'### Quisicosas {series_date(entry)}', ''] + block(entry, n, 4)
    restricted = [e for e in restricted_candidates if str(start) <= e['published'] <= str(end)]
    if restricted:
        a += ['## 付费与访问受限链接', '', '以下内容尚未读取全文，仅保留链接及访问状态，不计入正文信息条数。', '']
        for n, item in enumerate(restricted, 1):
            a += [f"{n}. {item.get('title', item['source'])}", '',
                  f"   链接：[{item['url']}]({item['url']})", '',
                  f"   来源：{item['source']}｜{item.get('date_label', '发布日期')}：{item['published']}", '',
                  f"   访问状态：{item['status']}", '']
    a += statistics(design)
    counts = Counter(e['category'] for e in other)
    b += [f'开发访谈与实践{counts[CATEGORIES[1]]}篇；市场洞察与运营{counts[CATEGORIES[2]]}篇；正文合计{len(other)}篇。', '']
    n = 0
    for category in CATEGORIES[1:]:
        b += ['## ' + category, '']
        for entry in sorted((e for e in other if e['category'] == category), key=lambda e: (e['published'], e['url'])):
            n += 1
            b += block(entry, n)
    b += statistics(other)
    results = {f'{title}—{SUFFIXES[0]}.md': '\n'.join(a),
               f'{title}—{SUFFIXES[1]}.md': '\n'.join(b)}
    # Never silently lose an article when adding categories or changing grouping.
    for entry in entries:
        expected = results[f"{title}—{SUFFIXES[0] if entry in design else SUFFIXES[1]}.md"]
        if entry['url'] not in expected or any(point not in expected for point in entry['points']):
            raise ValueError('附件渲染遗漏文章或摘要')
    return results
