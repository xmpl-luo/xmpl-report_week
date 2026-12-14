"""Run from any working directory: python <project>/code/cli.py --help."""
import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from collection.collector import collect
from common.periods import parse_date, periods, previous_week, title_for, belongs_to_period
from common.settings import ROOT, RUNTIME, load_env, read_json, write_json
from generation.render import render
from generation.summarizer import summarize, validate_detail, summary_cache_key
from generation.attachments import render_attachments


def main(argv=None):
    load_env()
    parser = argparse.ArgumentParser(description="游戏产品设计周报：采集、生成、云文档及推送独立运行")
    parser.add_argument("action", choices=["doctor", "collect", "generate", "run", "sync-wiki", "sync-themes", "push-bot", "serve-bot"])
    parser.add_argument("--start", help="YYYYMMDD，默认上一周周一")
    parser.add_argument("--end", help="YYYYMMDD，默认上一周周日")
    parser.add_argument("--sources", help="逗号分隔来源ID")
    parser.add_argument("--max-pages", type=int, default=180)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--curated", type=Path, help="人工核实摘要JSON文件")
    parser.add_argument("--file", type=Path, help="需要同步或发送的Markdown文件")
    parser.add_argument("--dry-run", action="store_true", help="仅预览机器人消息，不联网发送")
    parser.add_argument("--keyword", help="单聊机器人离线测试关键词，与 --dry-run 一起使用")
    parser.add_argument("--local-only", action="store_true", help="生成周报和主题HTML，跳过云端主题同步")
    parser.add_argument("--overwrite", action="store_true", help="明确允许替换同周旧稿及两个附件；默认拒绝覆盖不同内容")
    args = parser.parse_args(argv)
    if args.dry_run and args.action not in ("push-bot", "serve-bot", "sync-themes"):
        parser.error("--dry-run 仅适用于 push-bot、serve-bot 或 sync-themes")
    if args.action == "sync-themes":
        from publishing.themes import prepare, sync
        plans = prepare()
        result = ([{k: p[k] for k in ("category", "count", "token")} for p in plans]
                  if args.dry_run else sync(plans))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if args.action == "serve-bot":
        if args.dry_run:
            from interactions.keywords import resolve_keyword, report_attachments
            path, message = resolve_keyword(args.keyword or "最新简报")
            print(json.dumps({"attachment": str(path) if path else None,
                              "attachments": [str(p) for p in report_attachments(path)] if path else [],
                              "reply": message}, ensure_ascii=False, indent=2))
        else:
            from interactions.lark_bot import run
            run()
        return
    if args.action == "doctor":
        print(json.dumps({"project": str(ROOT), "python":sys.version.split()[0], "configuration":{
            key: "已配置（********）" if os.getenv(key) else "未配置" for key in (
                "OPENAI_API_KEY", "OPENAI_MODEL", "LARK_APP_ID", "LARK_APP_SECRET", "LARK_WEBHOOK_URL", "LARK_WEBHOOK_SECRET")}}, ensure_ascii=False, indent=2))
        return
    if args.action in ("sync-wiki", "push-bot"):
        if not args.file or not args.file.is_file():
            parser.error("需要 --file 指向已生成的Markdown文件")
        if args.action == "push-bot" and args.dry_run:
            from publishing.webhook import build_cards
            print(json.dumps(build_cards(args.file), ensure_ascii=False, indent=2))
            return
        from publishing.lark import Lark, send_webhook
        if args.action == "sync-wiki":
            result = Lark().sync(args.file)
            print("云文档同步完成，节点：" + result["node_token"])
        else:
            send_webhook(args.file)
            print("机器人发送完成")
        return
    if bool(args.start) != bool(args.end):
        parser.error("--start 与 --end 必须同时指定")
    start, end = (parse_date(args.start), parse_date(args.end)) if args.start else previous_week()
    windows = list(periods(start, end))
    if args.max_pages < 1:
        parser.error("--max-pages 必须大于0")
    selected = args.sources.split(",") if args.sources else None
    bundle_path = RUNTIME / "collection" / f"{start:%Y%m%d}-{end:%Y%m%d}.json"
    if args.action in ("collect", "run"):
        articles, audit = collect(start, end, selected=selected, max_pages=args.max_pages, refresh=args.refresh)
        write_json(bundle_path, {"start":str(start), "end":str(end), "timezone":"UTC", "articles":articles, "audit":audit})
        print(f"采集完成：{len(articles)}篇；审计记录：{bundle_path}")
    if args.action == "collect":
        return
    if args.curated:
        curated = read_json(args.curated)
        if not isinstance(curated, dict) or "entries" not in curated or not curated.get("coverage"):
            raise ValueError("人工摘要JSON必须包含 entries 与 coverage")
        entries = curated["entries"]
        coverage = curated["coverage"]
        restricted_candidates = curated.get("restricted_candidates", [])
    else:
        bundle = read_json(bundle_path)
        if not bundle:
            raise ValueError("尚未采集，请先 collect 或使用 --curated")
        if bundle.get("timezone") != "UTC":
            raise ValueError("采集包未标记UTC，请重新 collect，避免复用旧北京时间筛选结果")
        entries = []
        summary_cache = RUNTIME / "summaries"
        for article in bundle["articles"]:
            fingerprint = summary_cache_key(article)
            cache = summary_cache / (fingerprint + ".json")
            saved = read_json(cache)
            entry = saved["entry"] if saved is not None else summarize(article)
            write_json(cache, {"entry":entry})
            if entry:
                entries.append(entry)
        coverage = [f"{r['source']}：采集{r['included']}篇；状态{r['status']}，不表示完整覆盖。" for r in bundle["audit"]]
        restricted_candidates = []
    seen = set()
    for entry in entries:
        validate_detail(entry)
        if urlsplit(entry.get("url", "")).scheme != "https" or not entry.get("source"):
            raise ValueError("摘要缺少HTTPS原文链接或来源")
        if not any(belongs_to_period(entry, first, last) for first, last in windows):
            raise ValueError("人工摘要中存在区间外的发布日期")
        if entry["url"] in seen:
            raise ValueError("摘要存在重复链接")
        seen.add(entry["url"])
    # Render every period before writing any output: do not quietly publish empty weeks.
    rendered = []
    for first, last in windows:
        matching = sorted([e for e in entries if belongs_to_period(e, first, last)], key=lambda e:(e["published"],e["url"]))
        text = render(first, last, matching, coverage, restricted_candidates)
        # A full report is internal only; week contains the two user-facing files.
        path = RUNTIME / "archives" / (title_for(first, last) + ".md")
        rendered.append((path, text))
        for filename, content in render_attachments(first, last, matching, restricted_candidates).items():
            rendered.append((ROOT / 'report_add/week' / filename, content))
    for path, text in rendered:
        if path.exists() and path.read_text(encoding="utf-8") != text and not args.overwrite:
            raise ValueError(f"已有不同内容的同名简报，拒绝覆盖：{path.name}；确认后使用 --overwrite")
    for path, text in rendered:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".md.tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(path)
        print(f"已生成：{path}")
    from publishing.themes import prepare, sync
    plans = prepare()
    print("主题索引已更新：report_add/themes（标题、链接、来源、五列统计表）")
    if not args.local_only and os.getenv("LARK_SYNC_THEMES", "1").lower() not in ("0", "false", "no"):
        try:
            print(json.dumps(sync(plans), ensure_ascii=False, indent=2))
        except (ValueError, RuntimeError, OSError) as error:
            raise RuntimeError(f"本地简报已保存，但云端主题同步未完成：{error}；修复后执行 sync-themes 重试") from None


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError) as error:
        print(f"执行失败：{error}", file=sys.stderr)
        sys.exit(1)

