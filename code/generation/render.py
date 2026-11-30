from collections import Counter

from .summarizer import CATEGORIES, validate
from common.periods import title_for

SOURCE_ORDER = (
    "GameRefinery", "Deconstructor of Fun", "Sensor Tower", "Game Developer",
    "Naavik", "Substack", "Fandom",
)


def source_website(source):
    # Publications/Wikis on the same configured website share one statistics row.
    name = source.split(" · ", 1)[0].strip()
    return "Fandom" if name == "Fandom / Game Wiki" else name


def render(start, end, entries, coverage, restricted_candidates=None):
    title = title_for(start, end)
    lines = [f"# {title}", "", f"统计区间：{start:%Y%m%d}-{end:%Y%m%d}", ""]
    count = 0
    source_counts = Counter()
    for category in CATEGORIES:
        selected = [e for e in entries if e["category"] == category]
        if not selected:
            continue
        lines += [f"## {category}", ""]
        for entry in selected:
            validate(entry)
            count += 1
            source_counts[source_website(entry["source"])] += 1
            clean = lambda text: " ".join(text.splitlines()).strip()
            lines += [f"### {count}、{clean(entry['title'])}", ""]
            lines += [f"{i}. {clean(point)}\n" for i, point in enumerate(entry["points"], 1)]
            date_label = {
                "curated_card": "导览收录日期",
                "wiki_article": "条目首次发布日期",
                "wiki_revision": "内容修订发布日期",
            }.get(entry.get("evidence_kind"), "发布日期")
            lines += [f"来源：{entry['source']}｜{date_label}：{entry['published']}", "", entry["url"], ""]
            if entry.get("original_url"):
                lines += [f"关联原文：{entry['original_url']}", ""]
    if not count:
        raise ValueError("没有可核实条目，拒绝生成空白简报")
    restricted = [e for e in (restricted_candidates or []) if str(start) <= e["published"] <= str(end)]
    if restricted:
        lines += ["## 付费与访问受限链接", "", "以下内容尚未读取全文，仅保留链接及访问状态，不计入正文信息条数。", ""]
        for i, item in enumerate(restricted, 1):
            lines += [f"{i}. {item.get('title', item['source'])}", "",
                      f"   链接：[{item['url']}]({item['url']})", "",
                      f"   来源：{item['source']}｜{item.get('date_label', '发布日期')}：{item['published']}", "",
                      f"   访问状态：{item['status']}", ""]
    lines += ["## 来源统计", "", "| 来源网站 | 信息条数 |", "| --- | :--- |"]
    sources = [*SOURCE_ORDER, *sorted(set(source_counts) - set(SOURCE_ORDER))]
    lines += [f"| {source} | {source_counts[source]} |" for source in sources]
    lines += [f"| **合计** | **{count}** |", ""]
    return "\n".join(lines)

