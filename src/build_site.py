#!/usr/bin/env python3
"""Render docs/data.json into a self-contained static dashboard: docs/index.html.

The JSON is embedded into the page, so the dashboard works both on GitHub Pages
and when opened locally as a file. Charts are server-rendered inline SVG; the
table sorting/filtering is plain JavaScript with no external dependencies.

Usage:
    python src/build_site.py [--data docs/data.json] [--out docs/index.html]
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

# Replace these with your own product pages after listing the template pack.
LINKS = {
    "github": "https://github.com/",
    "mbd": "https://mbd.pub/",
    "afdian": "https://afdian.com/",
}


def esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def fmt_price(v: float | None) -> str:
    if v is None:
        return "—"
    if v >= 1000:
        return f"{v:,.2f}"
    if v >= 1:
        return f"{v:,.4f}".rstrip("0").rstrip(".") if v < 100 else f"{v:,.2f}"
    return f"{v:.6f}".rstrip("0")


def fmt_pct(v: float | None, digits: int = 2, sign: bool = True) -> str:
    if v is None:
        return "—"
    return f"{v:+.{digits}f}%" if sign else f"{v:.{digits}f}%"


def fmt_money(v: float | None) -> str:
    if v is None:
        return "—"
    for unit, div in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(v) >= div:
            return f"${v / div:,.2f}{unit}"
    return f"${v:,.0f}"


def cls(v: float | None) -> str:
    if v is None or v == 0:
        return "flat"
    return "up" if v > 0 else "down"


def sparkline(values: list[float], w: int = 120, h: int = 34) -> str:
    if len(values) < 2:
        return '<span class="muted">—</span>'
    lo, hi = min(values), max(values)
    rng = (hi - lo) or 1.0
    pts = []
    n = len(values) - 1
    for i, v in enumerate(values):
        x = 2 + i / n * (w - 4)
        y = h - 3 - (v - lo) / rng * (h - 6)
        pts.append(f"{x:.1f},{y:.1f}")
    up = values[-1] >= values[0]
    color = "#22c55e" if up else "#f43f5e"
    gid = "g" + ("u" if up else "d")
    area = f"2,{h - 1} " + " ".join(pts) + f" {w - 2},{h - 1}"
    return (
        f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true">'
        f'<polygon points="{area}" fill="url(#{gid})"/>'
        f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="1.6" '
        f'stroke-linejoin="round" stroke-linecap="round"/></svg>'
    )


def change_bars(rows: list[dict[str, Any]]) -> str:
    data = [r for r in rows if r.get("change_24h_pct") is not None]
    data.sort(key=lambda r: r["change_24h_pct"], reverse=True)
    if not data:
        return ""
    row_h, label_w, val_w, top = 24, 58, 70, 8
    width = 640
    height = top * 2 + row_h * len(data)
    pos_max = max([r["change_24h_pct"] for r in data] + [0.0])
    neg_max = max([-r["change_24h_pct"] for r in data] + [0.0])
    plot_w = width - label_w - val_w
    total = (pos_max + neg_max) or 1.0
    scale = plot_w / total
    zero = label_w + neg_max * scale
    parts = [
        f'<svg class="bars" viewBox="0 0 {width} {height}" role="img" aria-label="24h change by asset">',
        f'<line x1="{zero:.1f}" y1="0" x2="{zero:.1f}" y2="{height}" stroke="#334155" stroke-width="1"/>',
    ]
    for i, r in enumerate(data):
        v = r["change_24h_pct"]
        y = top + i * row_h
        bw = abs(v) * scale
        x = zero if v >= 0 else zero - bw
        color = "#22c55e" if v >= 0 else "#f43f5e"
        parts.append(
            f'<text x="{label_w - 10}" y="{y + row_h / 2 + 4:.1f}" text-anchor="end" class="bl">{esc(r["symbol"])}</text>'
            f'<rect x="{x:.1f}" y="{y + 5}" width="{max(bw, 1):.1f}" height="{row_h - 10}" rx="3" fill="{color}" opacity="0.85"/>'
            f'<text x="{width - 8}" y="{y + row_h / 2 + 4:.1f}" text-anchor="end" class="bv">{v:+.2f}%</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def card(title_cn: str, title_en: str, value: str, sub: str = "", value_cls: str = "") -> str:
    return (
        f'<div class="card"><div class="card-t">{esc(title_cn)} <span>{esc(title_en)}</span></div>'
        f'<div class="card-v {value_cls}">{value}</div><div class="card-s">{sub}</div></div>'
    )


def num_attr(v: Any) -> str:
    return "" if v is None else f"{v}"


def build_html(data: dict[str, Any]) -> str:
    s = data["summary"]
    rows: list[dict[str, Any]] = data["assets"]

    sources_html = "".join(
        f'<span class="pill {"ok" if src["ok"] else "bad"}"><i></i>{esc(src["name"])}'
        f'{" · " + str(src["items"]) if src["ok"] else " · 不可用 unavailable"}</span>'
        for src in data["sources"]
    )

    tg, tl, ms = s.get("top_gainer"), s.get("top_loser"), s.get("max_cross_spread")
    cards = "".join([
        card("BTC 价格", "BTC price", f"${fmt_price(s.get('btc_price'))}",
             f'24h <span class="{cls(s.get("btc_change_24h_pct"))}">{fmt_pct(s.get("btc_change_24h_pct"))}</span>'),
        card("市场宽度", "Breadth", f'<span class="up">{s["advancers"]}</span> / <span class="down">{s["decliners"]}</span>',
             f'上涨 / 下跌 · 共 {s["assets"]} 个币种'),
        card("24h 涨跌中位数", "Median 24h", f'<span class="{cls(s.get("median_change_24h_pct"))}">{fmt_pct(s.get("median_change_24h_pct"))}</span>',
             "全部监控币种 median"),
        card("24h 成交额合计", "Total volume", fmt_money(s.get("total_quote_volume_24h")),
             "主数据源现货 USDT 成交额"),
        card("领涨 / 领跌", "Top mover",
             (f'<span class="up">{esc(tg["symbol"])} {fmt_pct(tg["change_24h_pct"])}</span>' if tg else "—"),
             (f'领跌 <span class="down">{esc(tl["symbol"])} {fmt_pct(tl["change_24h_pct"])}</span>' if tl else "")),
        card("BTC 24h 实现波动率", "Realized vol", fmt_pct(s.get("btc_realized_vol_24h_pct"), sign=False),
             "1h 对数收益标准差 × √24"),
        card("跨所价差中位数", "Cross-venue spread",
             "—" if s.get("median_cross_spread_bps") is None else f'{s["median_cross_spread_bps"]:.1f} bp',
             (f'最大 <b>{esc(ms["symbol"])}</b> {ms["bps"]:.1f} bp' if ms else "Binance / OKX / CoinGecko")),
        card("平均资金费率", "Avg funding",
             f'<span class="{cls(s.get("avg_funding_rate_pct"))}">{fmt_pct(s.get("avg_funding_rate_pct"), 4)}</span>',
             f'OKX 永续 · {s.get("funding_assets", 0)} 个合约'),
    ])

    trs = []
    for r in rows:
        vol_share = ""
        search = f'{r["symbol"]} {r["name"]}'.lower()
        direction = "up" if (r.get("change_24h_pct") or 0) > 0 else "down"
        trs.append(
            f'<tr data-search="{esc(search)}" data-dir="{direction}">'
            f'<td class="sym" data-v="{esc(r["symbol"])}"><b>{esc(r["symbol"])}</b><span>{esc(r["name"])}</span></td>'
            f'<td class="num" data-v="{num_attr(r.get("price"))}">{fmt_price(r.get("price"))}</td>'
            f'<td class="num {cls(r.get("change_24h_pct"))}" data-v="{num_attr(r.get("change_24h_pct"))}">{fmt_pct(r.get("change_24h_pct"))}</td>'
            f'<td class="num {cls(r.get("change_7d_pct"))}" data-v="{num_attr(r.get("change_7d_pct"))}">{fmt_pct(r.get("change_7d_pct"))}</td>'
            f'<td class="num" data-v="{num_attr(r.get("amplitude_24h_pct"))}">{fmt_pct(r.get("amplitude_24h_pct"), sign=False)}</td>'
            f'<td class="num" data-v="{num_attr(r.get("realized_vol_24h_pct"))}">{fmt_pct(r.get("realized_vol_24h_pct"), sign=False)}</td>'
            f'<td class="num" data-v="{num_attr(r.get("quote_volume_24h"))}">{fmt_money(r.get("quote_volume_24h"))}{vol_share}</td>'
            f'<td class="num" data-v="{num_attr(r.get("cross_spread_bps"))}">{"—" if r.get("cross_spread_bps") is None else f"{r["cross_spread_bps"]:.1f}"}</td>'
            f'<td class="num {cls(r.get("funding_rate_pct"))}" data-v="{num_attr(r.get("funding_rate_pct"))}">{fmt_pct(r.get("funding_rate_pct"), 4)}</td>'
            f'<td class="spark-td">{sparkline(r.get("sparkline_48h") or [])}</td>'
            f"</tr>"
        )

    funding_rows = sorted((r for r in rows if r.get("funding_rate_pct") is not None),
                          key=lambda r: r["funding_rate_pct"], reverse=True)
    max_f = max((abs(r["funding_rate_pct"]) for r in funding_rows), default=0.0) or 1.0
    funding_html = "".join(
        f'<div class="frow"><span class="fsym">{esc(r["symbol"])}</span>'
        f'<span class="fbar"><i class="{cls(r["funding_rate_pct"])}" style="width:{abs(r["funding_rate_pct"]) / max_f * 100:.1f}%"></i></span>'
        f'<span class="fval {cls(r["funding_rate_pct"])}">{r["funding_rate_pct"]:+.4f}%</span></div>'
        for r in funding_rows
    )

    venue_rows = "".join(
        f'<tr><td class="sym"><b>{esc(r["symbol"])}</b></td>'
        f'<td class="num">{fmt_price(r.get("binance_price"))}</td>'
        f'<td class="num">{fmt_price(r.get("okx_price"))}</td>'
        f'<td class="num">{fmt_price(r.get("coingecko_price"))}</td>'
        f'<td class="num">{"—" if r.get("cross_spread_bps") is None else f"{r["cross_spread_bps"]:.1f}"}</td></tr>'
        for r in sorted(rows, key=lambda r: r.get("cross_spread_bps") or 0, reverse=True)[:8]
    )

    embedded = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Public Market Pulse · 公开行情监控看板</title>
<meta name="description" content="Open-source hourly dashboard of public crypto market data: 24h change, volume, amplitude, realized volatility, cross-venue spread and perpetual funding rates.">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='7' fill='%230b1220'/><polyline points='4,22 11,14 17,18 28,7' fill='none' stroke='%2338bdf8' stroke-width='3'/></svg>">
<style>
:root{{--bg:#070b14;--panel:#0d1424;--panel2:#111a2e;--line:#1e293b;--text:#e5e7eb;--muted:#8b98ad;--accent:#38bdf8;--up:#22c55e;--down:#f43f5e}}
*{{box-sizing:border-box}}
html,body{{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans CJK SC","Noto Sans SC",Roboto,Helvetica,Arial,sans-serif;font-size:14px;line-height:1.5}}
body{{background:radial-gradient(1200px 500px at 10% -10%,rgba(56,189,248,.10),transparent 60%),radial-gradient(900px 400px at 100% 0%,rgba(99,102,241,.10),transparent 60%),var(--bg)}}
a{{color:var(--accent);text-decoration:none}} a:hover{{text-decoration:underline}}
.wrap{{max-width:1240px;margin:0 auto;padding:24px 20px 40px}}
header.top{{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-end;justify-content:space-between;margin-bottom:18px}}
.brand{{display:flex;gap:14px;align-items:center}}
.logo{{width:44px;height:44px;border-radius:12px;background:linear-gradient(135deg,#0ea5e9,#6366f1);display:flex;align-items:center;justify-content:center;box-shadow:0 8px 24px rgba(14,165,233,.25)}}
h1{{font-size:24px;margin:0;letter-spacing:.2px}} h1 small{{font-weight:500;color:var(--muted);font-size:15px;margin-left:8px}}
.tagline{{color:var(--muted);margin-top:2px}}
.meta{{text-align:right;color:var(--muted)}} .meta b{{color:var(--text);font-variant-numeric:tabular-nums}}
.pills{{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;margin-top:6px}}
.pill{{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:var(--panel);border-radius:999px;padding:3px 10px;font-size:12px;color:#cbd5e1}}
.pill i{{width:7px;height:7px;border-radius:50%;background:#64748b}} .pill.ok i{{background:var(--up);box-shadow:0 0 8px var(--up)}} .pill.bad i{{background:var(--down)}}
.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}}
.card{{background:linear-gradient(180deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:14px;padding:14px 16px;min-height:104px}}
.card-t{{color:var(--muted);font-size:12.5px}} .card-t span{{opacity:.7;margin-left:4px;font-size:11.5px}}
.card-v{{font-size:24px;font-weight:700;margin-top:6px;font-variant-numeric:tabular-nums;letter-spacing:-.2px}}
.card-s{{color:var(--muted);font-size:12px;margin-top:4px}} .card-s b{{color:#cbd5e1}}
.up{{color:var(--up)}} .down{{color:var(--down)}} .flat{{color:var(--muted)}} .muted{{color:var(--muted)}}
.grid2{{display:grid;grid-template-columns:1.25fr 1fr;gap:12px;margin-bottom:12px;align-items:start}}
.panel{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px}}
.panel h2{{font-size:15px;margin:0 0 12px;display:flex;justify-content:space-between;align-items:baseline;gap:8px}}
.panel h2 span{{color:var(--muted);font-weight:400;font-size:12px}}
.bars{{width:100%;height:auto;display:block}} .bars .bl{{fill:#cbd5e1;font-size:12px;font-weight:600}} .bars .bv{{fill:#94a3b8;font-size:11px;font-variant-numeric:tabular-nums}}
.frow{{display:grid;grid-template-columns:52px 1fr 78px;align-items:center;gap:8px;height:23px;font-size:12px}}
.fsym{{font-weight:600;color:#cbd5e1}} .fbar{{height:8px;background:#0b1220;border-radius:4px;overflow:hidden}}
.fbar i{{display:block;height:100%;border-radius:4px}} .fbar i.up{{background:var(--up)}} .fbar i.down{{background:var(--down)}} .fbar i.flat{{background:#64748b}}
.fval{{text-align:right;font-variant-numeric:tabular-nums}}
.toolbar{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:10px}}
.toolbar input{{flex:1 1 220px;min-width:160px;background:#0b1220;border:1px solid var(--line);color:var(--text);border-radius:9px;padding:8px 12px;outline:none}}
.toolbar input:focus{{border-color:var(--accent)}}
.seg{{display:inline-flex;border:1px solid var(--line);border-radius:9px;overflow:hidden}}
.seg button{{background:#0b1220;color:#cbd5e1;border:0;padding:8px 12px;cursor:pointer;font:inherit;font-size:13px}}
.seg button.active{{background:#1e293b;color:#fff}}
.count{{color:var(--muted);font-size:12px;margin-left:auto}}
.table-wrap{{overflow-x:auto}}
table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
th,td{{padding:9px 10px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}}
th{{color:var(--muted);font-weight:500;font-size:12px;cursor:pointer;user-select:none;position:sticky;top:0;background:var(--panel)}}
th:hover{{color:var(--text)}} th.sorted::after{{content:" ▾";color:var(--accent)}} th.sorted.asc::after{{content:" ▴"}}
td.num,th.num{{text-align:right}}
td.sym b{{font-size:14px}} td.sym span{{display:block;color:var(--muted);font-size:11.5px}}
tbody tr:hover{{background:rgba(56,189,248,.05)}}
.spark{{display:block;margin-left:auto}}
.spark-td{{width:130px}}
.mini td,.mini th{{padding:7px 10px}}
.note{{color:var(--muted);font-size:12px;margin-top:10px}}
.cta{{margin-top:12px;background:linear-gradient(135deg,rgba(14,165,233,.14),rgba(99,102,241,.14));border:1px solid #243352;border-radius:14px;padding:16px 18px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}}
.cta h3{{margin:0 0 4px;font-size:15px}} .cta p{{margin:0;color:var(--muted);font-size:13px}}
.btns{{display:flex;gap:8px;flex-wrap:wrap}}
.btn{{display:inline-block;border:1px solid #2b3b5c;background:#0f1a30;color:#e5e7eb;border-radius:9px;padding:8px 14px;font-size:13px}}
.btn.primary{{background:linear-gradient(135deg,#0ea5e9,#6366f1);border-color:transparent;color:#fff;font-weight:600}}
footer{{margin-top:22px;color:var(--muted);font-size:12.5px;border-top:1px solid var(--line);padding-top:14px;display:flex;flex-wrap:wrap;gap:10px;justify-content:space-between}}
.disclaimer{{max-width:820px}}
@media (max-width:960px){{.cards{{grid-template-columns:repeat(2,1fr)}}.grid2{{grid-template-columns:1fr}}.meta{{text-align:left}}.pills{{justify-content:flex-start}}}}
@media (max-width:520px){{.cards{{grid-template-columns:1fr}}}}
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <div class="brand">
      <div class="logo"><svg width="26" height="26" viewBox="0 0 32 32"><polyline points="4,22 11,14 17,18 28,7" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg></div>
      <div>
        <h1>Public Market Pulse<small>公开行情监控看板</small></h1>
        <div class="tagline">Hourly snapshot of public crypto market data · 每小时自动更新 · 开源 · 无需 API Key</div>
      </div>
    </div>
    <div class="meta">
      <div>更新时间 Updated: <b>{esc(data["generated_at_utc8"])}</b></div>
      <div class="pills">{sources_html}</div>
    </div>
  </header>

  <section class="cards">{cards}</section>

  <section class="grid2">
    <div class="panel">
      <h2>24h 涨跌幅排行 <span>24h change, sorted · {esc(rows[0]["primary_source"] if rows else "")} spot</span></h2>
      {change_bars(rows)}
    </div>
    <div>
      <div class="panel">
        <h2>永续合约资金费率 <span>OKX perpetual funding · 当期 current</span></h2>
        {funding_html}
      </div>
      <div class="panel" style="margin-top:12px">
        <h2>跨数据源价差 Top 8 <span>cross-venue spread (bp)</span></h2>
        <div class="table-wrap"><table class="mini">
          <thead><tr><th>币种</th><th class="num">Binance</th><th class="num">OKX</th><th class="num">CoinGecko</th><th class="num">价差 bp</th></tr></thead>
          <tbody>{venue_rows}</tbody>
        </table></div>
      </div>
    </div>
  </section>

  <section class="panel">
    <h2>币种明细 <span>Asset table · 点击表头排序 click headers to sort</span></h2>
    <div class="toolbar">
      <input id="q" type="search" placeholder="筛选币种 Filter symbol / name…" aria-label="filter">
      <div class="seg" id="dirseg">
        <button data-f="all" class="active">全部 All</button>
        <button data-f="up">上涨 Gainers</button>
        <button data-f="down">下跌 Losers</button>
      </div>
      <span class="count" id="count"></span>
    </div>
    <div class="table-wrap">
      <table id="tbl">
        <thead><tr>
          <th data-k="0" data-t="s">币种 Asset</th>
          <th class="num" data-k="1" data-t="n">价格 Price</th>
          <th class="num sorted" data-k="2" data-t="n">24h 涨跌</th>
          <th class="num" data-k="3" data-t="n">7d 涨跌</th>
          <th class="num" data-k="4" data-t="n">24h 振幅</th>
          <th class="num" data-k="5" data-t="n">24h 波动率</th>
          <th class="num" data-k="6" data-t="n">24h 成交额</th>
          <th class="num" data-k="7" data-t="n">跨所价差 bp</th>
          <th class="num" data-k="8" data-t="n">资金费率</th>
          <th class="num">48h 走势</th>
        </tr></thead>
        <tbody>
          {"".join(trs)}
        </tbody>
      </table>
    </div>
    <p class="note">口径 Notes：价格/24h 涨跌/振幅/成交额取自主数据源现货 USDT 交易对；7d 涨跌与市值来自 CoinGecko；24h 波动率 = 最近 24 根 1h 收盘价对数收益标准差 × √24（{esc(data.get("kline_source") or "—")}）；跨所价差 = 三个数据源价格 (max−min)/mean，单位 bp（1 bp = 0.01%）；资金费率为 OKX USDT 永续当期费率。{esc(data.get("quote_currency_note"))}</p>
  </section>

  <section class="cta">
    <div>
      <h3>进阶自动化通知与多周期模板包 · Advanced Alerts &amp; Multi-Timeframe Template Pack</h3>
      <p>阈值提醒（邮件 / Webhook）、多周期指标、历史快照归档与自定义币种配置。Threshold alerts, multi-timeframe metrics, snapshot history and custom watchlists.</p>
    </div>
    <div class="btns">
      <a class="btn primary" href="{esc(LINKS["mbd"])}" rel="noopener">面包多 Mianbaoduo</a>
      <a class="btn" href="{esc(LINKS["afdian"])}" rel="noopener">爱发电 Afdian</a>
      <a class="btn" href="{esc(LINKS["github"])}" rel="noopener">GitHub 源码 Source</a>
    </div>
  </section>

  <footer>
    <div class="disclaimer">免责声明：本页面仅展示公开、只读的市场数据，用于技术演示与学习，不构成任何投资建议。Disclaimer: public read-only market data for demonstration and educational purposes only; not investment advice. Data belongs to the respective public API providers.</div>
    <div>Generated by <a href="{esc(LINKS["github"])}" rel="noopener">public-market-pulse</a> · MIT License</div>
  </footer>
</div>
<script id="market-data" type="application/json">{embedded}</script>
<script>
(function(){{
  var tbl=document.getElementById('tbl'), tbody=tbl.tBodies[0];
  var q=document.getElementById('q'), count=document.getElementById('count');
  var dir='all', sortK=2, asc=false, type='n';
  function val(tr,k,t){{var c=tr.cells[k];var v=c.getAttribute('data-v');if(t==='s')return (v||'').toLowerCase();return v===''||v===null?-Infinity:parseFloat(v);}}
  function apply(){{
    var rows=[].slice.call(tbody.rows), term=q.value.trim().toLowerCase(), shown=0;
    rows.sort(function(a,b){{var x=val(a,sortK,type),y=val(b,sortK,type);if(x<y)return asc?-1:1;if(x>y)return asc?1:-1;return 0;}});
    rows.forEach(function(tr){{
      var ok=(dir==='all'||tr.getAttribute('data-dir')===dir)&&(!term||tr.getAttribute('data-search').indexOf(term)>=0);
      tr.style.display=ok?'':'none'; if(ok)shown++; tbody.appendChild(tr);
    }});
    count.textContent=shown+' / '+rows.length;
  }}
  [].forEach.call(tbl.tHead.rows[0].cells,function(th){{
    if(!th.hasAttribute('data-k'))return;
    th.addEventListener('click',function(){{
      var k=+th.getAttribute('data-k');
      if(k===sortK){{asc=!asc;}}else{{sortK=k;asc=th.getAttribute('data-t')==='s';}}
      type=th.getAttribute('data-t');
      [].forEach.call(tbl.tHead.rows[0].cells,function(h){{h.classList.remove('sorted','asc');}});
      th.classList.add('sorted'); if(asc)th.classList.add('asc');
      apply();
    }});
  }});
  q.addEventListener('input',apply);
  [].forEach.call(document.querySelectorAll('#dirseg button'),function(b){{
    b.addEventListener('click',function(){{
      dir=b.getAttribute('data-f');
      [].forEach.call(document.querySelectorAll('#dirseg button'),function(x){{x.classList.remove('active');}});
      b.classList.add('active'); apply();
    }});
  }});
  apply();
}})();
</script>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<linearGradient id="gu" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#22c55e" stop-opacity=".35"/><stop offset="1" stop-color="#22c55e" stop-opacity="0"/></linearGradient>
<linearGradient id="gd" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f43f5e" stop-opacity=".35"/><stop offset="1" stop-color="#f43f5e" stop-opacity="0"/></linearGradient>
</defs></svg>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", default=str(ROOT / "docs" / "data.json"))
    p.add_argument("--out", default=str(ROOT / "docs" / "index.html"))
    args = p.parse_args(argv)
    data = json.loads(Path(args.data).read_text(encoding="utf-8"))
    if not data.get("assets"):
        raise SystemExit("data.json has no assets; refusing to render")
    out = Path(args.out)
    out.write_text(build_html(data), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes) from {args.data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
