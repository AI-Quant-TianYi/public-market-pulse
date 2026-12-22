# Public Market Pulse · 公开行情监控看板

[![Update dashboard](https://github.com/AI-Quant-TianYi/public-market-pulse/actions/workflows/update-dashboard.yml/badge.svg)](https://github.com/AI-Quant-TianYi/public-market-pulse/actions/workflows/update-dashboard.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)

> 把 `AI-Quant-TianYi` 替换为你的 GitHub 用户名 / Replace `AI-Quant-TianYi` with your GitHub username.

![Dashboard preview](docs/preview.png)

---

## 中文

**Public Market Pulse** 是一个零成本、无需 API Key 的开源行情监控看板：GitHub Actions 每小时拉取公开市场数据，计算指标并生成静态 HTML，由 GitHub Pages 托管展示。

### 创作者主页与模板支持
作者（10年老QR）已入驻爱发电：[https://ifdian.net/a/aiquanttianyi](https://ifdian.net/a/aiquanttianyi)

本开源看板为免费公开演示，用于公开行情数据监控与自动化分析。完整可配置的多通道告警（飞书 / 钉钉 / 企业微信）、CSV / SQLite 历史归档与回测分析 Python 模板工具包，同步发布在爱发电主页。

- 云服务器 24 小时部署教程：[docs/deploy-on-cloud.md](docs/deploy-on-cloud.md)

### 功能
- **多数据源**：Binance 现货、OKX 现货与永续、CoinGecko 聚合价；任一数据源失败自动降级（Binance 主站不可用时切换 `data-api.binance.vision`，再降级到 OKX / CoinGecko）。
- **指标**：价格、24h 涨跌幅、7d 涨跌幅、24h 振幅、24h 实现波动率（1h 对数收益标准差 × √24）、24h 成交额、跨数据源价差（bp）、OKX 永续当期资金费率、48h 走势迷你图。
- **看板**：暗色响应式单页，核心指标卡、24h 涨跌排行图、资金费率图、跨源价差表、可排序/可筛选明细表，标注更新时间（UTC+8）与数据源状态。
- **稳健性**：请求重试 + 指数退避、429 处理、按数据源限速、并发上限、原子写入；全部数据源失败时不覆盖旧数据。
- **零依赖前端**：图表为服务端生成的内联 SVG，排序/筛选为原生 JavaScript。

### 快速开始
```bash
pip install -r requirements.txt
python src/fetch_market.py     # -> docs/data.json
python src/build_site.py       # -> docs/index.html
```
然后用浏览器打开 `docs/index.html`。

### 部署到 GitHub Pages
1. 推送仓库到 GitHub。
2. **Settings → Pages → Build and deployment**：Source 选 *Deploy from a branch*，Branch 选 `main` / `/docs`。
3. **Settings → Actions → General → Workflow permissions** 选 *Read and write permissions*（允许定时任务提交更新）。
4. 在 **Actions** 页手动运行一次 *Update dashboard*，之后每小时自动更新。

### 自定义
- 监控币种：修改 `src/fetch_market.py` 中的 `ASSETS`。
- 页脚链接：修改 `src/build_site.py` 中的 `LINKS`。

### 进阶模板包
需要阈值提醒、多周期指标、历史快照等进阶能力，可查看 [PAID_PACK_OUTLINE.md](PAID_PACK_OUTLINE.md)。

### 免责声明
本项目仅读取公开市场数据，用于技术演示与学习，不构成任何投资建议。数据版权归各公开 API 提供方所有，使用时请遵守其接口条款。

---

## English

**Public Market Pulse** is a zero-cost, key-less open-source market dashboard. A GitHub Actions cron job fetches public market data every hour, computes indicators and renders a static HTML page served by GitHub Pages.

### Creator page and template support
The author (10-year QR) is on Afdian: [https://ifdian.net/a/aiquanttianyi](https://ifdian.net/a/aiquanttianyi)

This open-source dashboard is a free public demo for public market-data monitoring and automated analysis. The configurable multi-channel alert pack (Feishu / DingTalk / WeCom), CSV/SQLite history archive, and backtest-analysis Python templates are published on the same Afdian page.

### Highlights
- **Multiple public sources**: Binance spot, OKX spot & perpetual swaps, CoinGecko aggregated prices, with automatic fallback (Binance → `data-api.binance.vision` → OKX / CoinGecko).
- **Metrics**: price, 24h & 7d change, 24h amplitude, 24h realized volatility (stdev of 1h log returns × √24), 24h quote volume, cross-venue spread (bp), current OKX perpetual funding rate, 48h sparklines.
- **Dashboard**: responsive dark single page with KPI cards, a 24h change bar chart, a funding-rate chart, a cross-venue table and a sortable/filterable asset table; shows the update time (UTC+8) and source health.
- **Robust fetching**: retries with exponential backoff, 429 handling, per-source client-side rate limiting, bounded concurrency and atomic writes; previous data is kept if every source fails.
- **No front-end dependencies**: server-rendered inline SVG charts, vanilla JS sorting/filtering.

### Quick start
```bash
pip install -r requirements.txt
python src/fetch_market.py     # -> docs/data.json
python src/build_site.py       # -> docs/index.html
```

### Project layout
```
src/fetch_market.py                 # fetch + metrics -> docs/data.json
src/build_site.py                   # docs/data.json -> docs/index.html
.github/workflows/update-dashboard.yml
docs/                               # GitHub Pages root (index.html, data.json, preview.png)
```

### Tech stack
Python 3.10+ · `requests` · GitHub Actions · GitHub Pages · HTML/CSS/SVG/vanilla JS

### Disclaimer
This project only reads public market data for demonstration and educational purposes and is **not investment advice**.

## License
[MIT](LICENSE)
