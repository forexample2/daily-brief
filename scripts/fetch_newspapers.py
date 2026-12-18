#!/usr/bin/env python3
"""报纸存档下载器 —— 零第三方依赖。

每天下载：
- 人民日报：当天全部版面的官方 PDF → newspapers/people-daily/YYYY-MM-DD/
- 第一财经：当天全部版面的官方高清图 → newspapers/yicai/YYYY-MM-DD/

设计目标：
- 只用 Python 标准库，不需要 pip install。
- 单个版面失败不影响其他版面；整体失败不中断 GitHub Actions。
- 文件已存在则跳过，可重复运行（幂等）。
- 只从报纸官方站点读取并存档，供个人学习研究使用。
"""

from __future__ import annotations

import datetime as dt
import re
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "newspapers"
TZ = dt.timezone(dt.timedelta(hours=8))
TIMEOUT = 25
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def fetch_text(url: str) -> str:
    return fetch(url).decode("utf-8", errors="replace")


def save_if_absent(url: str, path: Path, magic: bytes) -> bool:
    """下载并校验文件头；已存在或失败返回 False。"""
    if path.exists() and path.stat().st_size > 0:
        print(f"  skip (exists): {path.name}")
        return False
    data = fetch(url)
    if not data.startswith(magic):
        raise RuntimeError(f"unexpected content: {url} ({data[:16]!r})")
    path.write_bytes(data)
    print(f"  saved: {path.name} ({len(data):,} bytes)")
    return True


def people_daily(today: dt.date) -> int:
    """人民日报：遍历当天各版面，下载官方 PDF。"""
    ymd = today.strftime("%Y%m/%d")
    layout_url = f"https://paper.people.com.cn/rmrb/pc/layout/{ymd}/node_01.html"
    page = fetch_text(layout_url)

    # 从首页提取所有 node_XX.html，得到当天总版数
    nodes = sorted(set(re.findall(r"node_(\d+)\.html", page)), key=int)
    if not nodes:
        raise RuntimeError("no edition nodes found on People's Daily index")

    # 只存前 4 版要闻：全 20 版约 95MB/天，会迅速耗尽 GitHub 仓库空间。
    # 前 4 版涵盖要闻，约 3MB/天，可持续存档。
    nodes = nodes[:4]

    out_dir = BASE / "people-daily" / today.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = 0

    for node in nodes:
        url = f"https://paper.people.com.cn/rmrb/pc/layout/{ymd}/node_{int(node):02d}.html"
        try:
            html = fetch_text(url)
            match = re.search(r'href="([^"]+\.pdf)"', html)
            if not match:
                print(f"  no pdf link on node {node}")
                continue
            pdf_url = urljoin(url, match.group(1))
            name = f"rmrb_{today:%Y%m%d}_{int(node):02d}.pdf"
            if save_if_absent(pdf_url, out_dir / name, b"%PDF"):
                saved += 1
        except Exception as exc:  # noqa: BLE001 - 单版失败不影响整体
            print(f"  warn: node {node} failed: {exc}")

    print(f"People's Daily: {saved} new PDF(s) in {out_dir}")
    return saved


def yicai(today: dt.date) -> int:
    """第一财经：从电子版首页提取所有版面高清图并存档。"""
    ymd = today.strftime("%Y%m/%d")
    index_url = f"https://www.yicai.com/epaper/pc/{ymd}/index.html"
    page = fetch_text(index_url)

    imgs = re.findall(r'src="([^"]+\.jpg\.1)"', page)
    if not imgs:
        raise RuntimeError("no page images found on Yicai index")

    out_dir = BASE / "yicai" / today.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = 0

    for idx, rel in enumerate(imgs, 1):
        try:
            img_url = urljoin(index_url, rel)
            name = f"yicai_{today:%Y%m%d}_{idx:02d}.jpg"
            if save_if_absent(img_url, out_dir / name, b"\xff\xd8\xff"):
                saved += 1
        except Exception as exc:  # noqa: BLE001 - 单版失败不影响整体
            print(f"  warn: image {idx} failed: {exc}")

    print(f"Yicai: {saved} new image(s) in {out_dir}")
    return saved


def already_archived(today: dt.date) -> bool:
    """判断当天两份报纸是否均已完整存档。"""
    pd_dir = BASE / "people-daily" / today.isoformat()
    yc_dir = BASE / "yicai" / today.isoformat()
    return (
        pd_dir.exists()
        and any(pd_dir.glob("*.pdf"))
        and yc_dir.exists()
        and any(yc_dir.glob("*.jpg"))
    )


def main(skip_if_archived: bool = False) -> None:
    today = dt.datetime.now(TZ).date()
    BASE.mkdir(parents=True, exist_ok=True)

    if skip_if_archived and already_archived(today):
        print(f"SKIP: {today.isoformat()} newspapers already archived, nothing to do.")
        return

    for label, fn in (("People's Daily", people_daily), ("Yicai", yicai)):
        try:
            fn(today)
        except Exception as exc:  # noqa: BLE001 - 一家失败不影响另一家
            print(f"WARN: {label} archive failed: {exc}")


if __name__ == "__main__":
    import sys

    try:
        main(skip_if_archived="--backfill" in sys.argv)
    except Exception as exc:  # noqa: BLE001 - 保证工作流永远 green
        print(f"WARN: unexpected error: {exc}")
