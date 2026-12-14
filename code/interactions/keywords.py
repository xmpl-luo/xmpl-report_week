"""Resolve explicit chat keywords to existing weekly reports only."""
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from common.settings import ROOT

HELP = "发送“最新简报”获取最新附件，或发送“2026第43周简报”。发送“简报列表”查看已有简报。"
NAME = re.compile(r"(\d{4})第(\d{1,2})周简报\.md")


def report_attachments(path):
    """New weeks return the complete pair; legacy weeks retain their original file."""
    from generation.attachments import SUFFIXES
    paths = [path.parent / 'attachments' / f'{path.stem}—{suffix}.md' for suffix in SUFFIXES]
    exists = [p.is_file() and not p.is_symlink() for p in paths]
    if any(exists) and not all(exists):
        raise ValueError('本周两个附件不完整，请先重新生成，禁止只回复其中一份')
    return paths if all(exists) else [path]


def inventory(directory=None):
    directory = Path(directory or ROOT / "report_add/week").resolve()
    found = {}
    for path in directory.glob("*周简报.md"):
        match = NAME.fullmatch(path.name)
        if match and not path.is_symlink() and path.resolve().parent == directory:
            year, week = map(int, match.groups())
            try:
                date.fromisocalendar(year, week, 1)
            except ValueError:
                continue
            found[year, week] = path
    return found


def resolve_keyword(text, directory=None, current_year=None):
    text = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).strip()
    reports = inventory(directory)
    if text in ("简报列表", "周报列表"):
        return None, "已有简报：\n" + "\n".join(p.stem for _, p in sorted(reports.items())) if reports else "暂无简报。"
    if text in ("简报", "周报", "最新简报", "最新周报"):
        if reports:
            return reports[max(reports)], None
        return None, "暂无简报。"
    match = re.fullmatch(r"(?:(\d{4})年?)?第?(\d{1,2})周(?:简报|周报)?", text)
    if not match:
        return None, HELP
    year = int(match[1]) if match[1] else (current_year or datetime.now(timezone(timedelta(hours=8))).year)
    week = int(match[2])
    try:
        date.fromisocalendar(year, week, 1)
    except ValueError:
        return None, "周编号无效，请发送例如“2026第43周简报”。"
    path = reports.get((year, week))
    return (path, None) if path else (None, f"未找到{year}第{week:02d}周简报。发送“简报列表”查看已有文件。")
