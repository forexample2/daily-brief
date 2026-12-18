#!/usr/bin/env python3
"""每日简报生成器 —— 零第三方依赖，自动采集公开新闻并写入 Markdown。

设计目标：
- 只使用 Python 标准库，不需要 pip install，避免依赖腐烂。
- 多个公开数据源互为备份；即使全部失败也写出一份占位简报，保证每天都有提交。
- 任何异常都不会让 GitHub Actions 失败（main 中统一兜底）。
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

USER_AGENT = (
    "Mozilla/5.0 (compatible; DailyBrief/1.0; "
    "+https://github.com/forexample2/daily-brief)"
)
TIMEOUT = 6
ROOT = Path(__file__).resolve().parent.parent
NEWS_DIR = ROOT / "news"
README = ROOT / "README.md"
INDEX = ROOT / "INDEX.md"
START = "<!-- BRIEF-LIST:START -->"
END = "<!-- BRIEF-LIST:END -->"
TZ = dt.timezone(dt.timedelta(hours=8))


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #

def clean(text: str | None, limit: int = 300) -> str:
    """清理文本：去 HTML 标签、反转义、压缩空白、截断。"""
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def fetch(url: str, tries: int = 1) -> bytes:
    """带重试的 GET；使用标准库，避免额外依赖。"""
    last: Exception | None = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
            )
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 - 明确需要兜底
            last = exc
    raise RuntimeError(f"fetch failed: {url} -> {last}")


# --------------------------------------------------------------------------- #
# 数据源
# --------------------------------------------------------------------------- #

def parse_feed(raw: bytes) -> list[dict[str, str]]:
    """解析 RSS 2.0 / Atom，返回标准化条目。"""
    root = ET.fromstring(raw)
    entries: list[dict[str, str]] = []

    for item in root.findall(".//item"):
        title = clean(item.findtext("title"))
        if not title:
            continue
        link = clean(item.findtext("link"), 500)
        pub = clean(item.findtext("pubDate"), 60)
        src_el = item.find("source")
        source = clean(src_el.text if src_el is not None else "", 60)
        entries.append({"title": title, "link": link, "pub": pub, "source": source})

    if not entries:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns):
            title = clean(entry.findtext("a:title", "", ns))
            if not title:
                continue
            link_el = entry.find("a:link", ns)
            link = clean(link_el.get("href", "") if link_el is not None else "", 500)
            entries.append(
                {
                    "title": title,
                    "link": link,
                    "pub": clean(entry.findtext("a:updated", "", ns), 60),
                    "source": "Feed",
                }
            )
    return entries


def google_news(topic: str, limit: int = 8) -> list[dict[str, str]]:
    """从 Google News RSS 读取指定板块的头条。"""
    params = urllib.parse.urlencode(
        {"hl": "zh-CN", "gl": "CN", "ceid": "CN:zh-Hans"}
    )
    url = (
        f"https://news.google.com/rss/headlines/section/topic/{topic}?{params}"
    )
    items = parse_feed(fetch(url))
    for item in items:
        item["source"] = item["source"] or "Google News"
    return items[:limit]


BBC_PATHS = {"WORLD": "world", "TECHNOLOGY": "technology", "BUSINESS": "business"}


def bbc_news(topic: str, limit: int = 8) -> list[dict[str, str]]:
    """BBC RSS 作为二级备份（无需 API Key）。"""
    path = BBC_PATHS.get(topic, "world")
    items = parse_feed(fetch(f"https://feeds.bbci.co.uk/news/{path}/rss.xml"))
    for item in items:
        item["source"] = item["source"] or "BBC News"
    return items[:limit]


def hacker_news(limit: int = 8, offset: int = 0) -> list[dict[str, str]]:
    """Hacker News 公开 API；作为稳定兜底源，无需 API Key。"""
    ids = json.loads(
        fetch("https://hacker-news.firebaseio.com/v0/topstories.json").decode("utf-8")
    )
    out: list[dict[str, str]] = []
    for story_id in ids[offset : offset + limit]:
        try:
            data = json.loads(
                fetch(
                    f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json"
                ).decode("utf-8")
            )
            title = clean(data.get("title"))
            if not title:
                continue
            link = data.get("url") or (
                f"https://news.ycombinator.com/item?id={story_id}"
            )
            out.append(
                {
                    "title": title,
                    "link": clean(link, 500),
                    "pub": "",
                    "source": "Hacker News",
                }
            )
        except Exception:  # noqa: BLE001 - 单条失败不影响整体
            continue
    return out


SECTIONS = [
    ("🌍 世界头条", "WORLD", "https://news.google.com/rss/headlines/section/topic/WORLD"),
    ("💻 科技前沿", "TECHNOLOGY", "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY"),
    ("📈 财经市场", "BUSINESS", "https://news.google.com/rss/headlines/section/topic/BUSINESS"),
    ("🔧 开发者圈", "HACKERNEWS", "https://news.ycombinator.com/"),
]


def collect() -> list[tuple[str, list[dict[str, str]], str]]:
    """采集所有板块，返回 (板块名, 条目, 来源说明)。

    策略：Google News → BBC → 合并为「今日热点」(Hacker News)。
    新闻源全部失效时不乱贴板块标签，只诚实标注为备用源。
    """
    result: list[tuple[str, list[dict[str, str]], str]] = []
    degraded = False

    for title, topic, _ in SECTIONS:
        if topic == "HACKERNEWS":
            continue

        items: list[dict[str, str]] = []
        origin = ""
        for source_fn, label in (
            (google_news, "Google News RSS"),
            (bbc_news, "BBC News RSS"),
        ):
            try:
                items = source_fn(topic, 8)
                if items:
                    origin = label
                    break
            except Exception:  # noqa: BLE001 - 继续尝试下一个源
                continue

        if items:
            result.append((title, items, origin))
        else:
            degraded = True

    # 开发者板块：HN 本身就是一手源
    try:
        hn = hacker_news(12, 0)
    except Exception:  # noqa: BLE001
        hn = []

    if hn:
        result.append(("🔧 开发者圈", hn[:8], "Hacker News API"))
        if degraded:
            # 常规新闻源不可用时，用一个诚实命名的板块承接热点
            result.insert(
                0,
                (
                    "🔥 今日热点（备用源）",
                    hn[:12],
                    "Hacker News · 常规新闻源暂不可用",
                ),
            )
    else:
        result.append(
            (
                "📭 简报状态",
                [
                    {
                        "title": "今日新闻源暂时不可用，将在下次运行时自动恢复",
                        "link": "https://github.com/forexample2/daily-brief",
                        "pub": "",
                        "source": "Daily Brief",
                    }
                ],
                "离线占位",
            )
        )

    return result


# --------------------------------------------------------------------------- #
# 输出
# --------------------------------------------------------------------------- #

def render_day(today: dt.date, sections: list) -> str:
    total = sum(len(items) for _, items, _ in sections)
    lines = [
        f"# 📰 每日简报 · {today.isoformat()}",
        "",
        f"> 自动采集公开新闻源整理 · [← 返回索引](INDEX.md)",
        "",
        "## 今日速览",
        "",
        f"| 收录条目 | 板块 | 生成时间（UTC+8） |",
        f"| :---: | :---: | :---: |",
        f"| **{total}** 条 | {len(sections)} 个 | {dt.datetime.now(TZ):%Y-%m-%d %H:%M} |",
        "",
    ]

    for title, items, origin in sections:
        lines += [f"## {title}", "", f"<sub>数据来源：{origin}</sub>", ""]
        for idx, item in enumerate(items, 1):
            link = item["link"] or "https://news.google.com/"
            source = item["source"] or "新闻源"
            lines.append(f"{idx}. [{item['title']}]({link}) <sub>— {source}</sub>")
        lines.append("")

    lines += [
        "---",
        "",
        "<p align=\"center\">",
        "  <sub>本页由 GitHub Actions 自动生成 · 无需人工维护</sub>",
        "</p>",
        "",
    ]
    return "\n".join(lines)


def update_index() -> None:
    """根据 news/ 目录重建 INDEX.md。"""
    days = sorted(
        (p.stem for p in NEWS_DIR.glob("*.md") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem)),
        reverse=True,
    )
    lines = [
        "# 🗂 每日简报索引",
        "",
        f"已收录 **{len(days)}** 期 · 自动更新",
        "",
        "| 日期 | 简报 |",
        "| :--- | :--- |",
    ]
    for day in days:
        weekday = dt.date.fromisoformat(day).strftime("%a")
        lines.append(f"| {day} ({weekday}) | [查看简报](news/{day}.md) |")
    lines.append("")
    INDEX.write_text("\n".join(lines), encoding="utf-8")


def update_readme() -> None:
    """更新 README 中带标记的简报列表区块。"""
    text = README.read_text(encoding="utf-8") if README.exists() else ""
    days = sorted(
        (p.stem for p in NEWS_DIR.glob("*.md") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem)),
        reverse=True,
    )
    block_lines = [START, "", f"### 最近更新（共 {len(days)} 期）", ""]
    for day in days[:10]:
        block_lines.append(f"- [{day}](news/{day}.md)")
    if len(days) > 10:
        block_lines.append(f"- … 以及更早的 {len(days) - 10} 期，见 [完整索引](INDEX.md)")
    block_lines += ["", END]
    block = "\n".join(block_lines)

    if START in text and END in text:
        before, rest = text.split(START, 1)
        _, after = rest.split(END, 1)
        README.write_text(before + block + after, encoding="utf-8")
    else:
        README.write_text(text.rstrip() + "\n\n" + block + "\n", encoding="utf-8")


def main(skip_if_exists: bool = False) -> None:
    now = dt.datetime.now(TZ)
    today = now.date()
    NEWS_DIR.mkdir(parents=True, exist_ok=True)

    day_file = NEWS_DIR / f"{today.isoformat()}.md"

    # 兜底跑自检：若当天简报已存在且非占位内容，则跳过，避免重复抓取与无效提交
    if skip_if_exists and day_file.exists():
        existing = day_file.read_text(encoding="utf-8")
        if "采集器暂时不可用" not in existing:
            print(f"SKIP: {today.isoformat()} already exists, nothing to do.")
            return

    sections = collect()
    day_file.write_text(render_day(today, sections), encoding="utf-8")
    update_index()
    update_readme()

    total = sum(len(items) for _, items, _ in sections)
    print(f"OK: {today.isoformat()} · {total} headlines written.")


if __name__ == "__main__":
    import sys

    # 传入 --backfill 表示兜底跑：当天简报已存在则跳过
    backfill = "--backfill" in sys.argv
    try:
        main(skip_if_exists=backfill)
    except Exception as exc:  # noqa: BLE001 - 保证工作流永远 green
        print(f"WARN: generator failed, wrote fallback note. reason={exc}")
        today = dt.datetime.now(TZ).date()
        NEWS_DIR.mkdir(parents=True, exist_ok=True)
        fallback = NEWS_DIR / f"{today.isoformat()}.md"
        if not fallback.exists():
            fallback.write_text(
                f"# 📰 每日简报 · {today.isoformat()}\n\n"
                "> 今日采集器暂时不可用，将在下次运行时自动补齐。\n",
                encoding="utf-8",
            )
