<div align="center">

# 📰 Daily Brief · 每日简报

![Daily Brief](https://github.com/forexample2/daily-brief/actions/workflows/daily-brief.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python&logoColor=white)
![Updated](https://img.shields.io/badge/updated-daily-brightgreen)
![Maintenance](https://img.shields.io/badge/maintenance-none%20needed-success)

**一个每天自己会更新的新闻归档库。无需人工维护。**

</div>

---

## 这是什么

每天北京时间早上 9:23，GitHub Actions 会自动跑一次：

1. 抓取当天的世界、科技、财经头条；
2. 整理成排版清爽的 Markdown 简报，存进 [`news/`](news/)；
3. 自动更新 [`INDEX.md`](INDEX.md) 和本页的更新列表；
4. 以仓库主人身份提交一次 commit。

也就是说 —— **你什么都不用做，它每天都会自己长出新的一页。**

除了新闻简报，每天还会自动存档两份报纸（放在独立目录）：

| 报纸 | 内容 | 目录 | 格式 |
| :--- | :--- | :--- | :--- |
| 人民日报 | 当天前 4 版要闻 | [`newspapers/people-daily/`](newspapers/people-daily/) | 官方 PDF |
| 第一财经 | 当天全部版面（12 版左右） | [`newspapers/yicai/`](newspapers/yicai/) | 官方高清版面图 |

每天按日期建子目录（如 `2026-12-16/`），文件已存在会自动跳过，重复运行不会产生重复文件。报纸内容来自各报官方数字报站点，仅供个人学习研究使用。

<!-- BRIEF-LIST:START -->

### 最近更新（共 5 期）

- [2026-12-19](news/2026-12-19.md)
- [2026-12-18](news/2026-12-18.md)
- [2026-12-17](news/2026-12-17.md)
- [2026-12-16](news/2026-12-16.md)
- [2026-12-15](news/2026-12-15.md)

<!-- BRIEF-LIST:END -->

## 数据从哪来

| 优先级 | 来源 | 说明 |
| :--- | :--- | :--- |
| 1 | Google News RSS | 世界 / 科技 / 财经三大板块头条 |
| 2 | BBC News RSS | 一级源不可用时自动接替 |
| 3 | Hacker News API | 兜底源，公开接口、无需 Key |

全链路只用 Python 标准库，**没有依赖、没有密钥、没有会过期的 Token**。即使所有新闻源同时挂掉，也会写出一份占位简报并保证当天有提交 —— 不会红、也不会断更。

## 目录结构

```
.
├── .github/workflows/daily-brief.yml  # 定时任务
├── scripts/fetch_news.py              # 新闻简报脚本
├── scripts/fetch_newspapers.py        # 报纸存档脚本
├── news/YYYY-MM-DD.md                 # 每日简报
├── newspapers/people-daily/           # 人民日报 PDF（按日期分目录）
├── newspapers/yicai/                  # 第一财经版面图（按日期分目录）
├── INDEX.md                           # 简报索引
└── README.md                          # 本页（列表自动更新）
```

## 手动跑一次

进入仓库 **Actions** 标签 → 左侧选择 **📰 Daily Brief** → 点击 **Run workflow**。几秒后就会多出一篇新简报。

---

<sub>Generated automatically · Powered by GitHub Actions</sub>
