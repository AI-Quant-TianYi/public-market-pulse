# 进阶模板包规划 · Advanced Template Pack Outline

> 用途：作为开源看板的增值内容，在面包多 / 爱发电上架（站外链接，GitHub Pages 站内不做收银台）。
> 定价建议区间：¥39–99。以下为内容规划与文案草案，**尚未上架**；上架后把商品页链接填入 `src/build_site.py` 的 `LINKS` 与 README。

## 1. 产品定位
- 目标用户：想自己搭行情/数据监控、需要定时提醒的开发者、数据分析爱好者、独立研究者。
- 与开源版的区别：开源版 = 每小时静态看板；进阶包 = 可配置的提醒、多周期指标、历史归档与部署脚本。
- 边界：只读取公开数据，只做提醒与展示，不包含任何下单/交易功能，不索取任何账户密钥。

## 2. 套餐与定价建议

| 套餐 | 建议价 | 内容 |
|---|---|---|
| 基础版 Basic | ¥39 | 阈值提醒脚本（价格/涨跌幅/波动率/资金费率）+ 邮件或通用 Webhook 通知 + 配置文件模板 |
| 标准版 Standard | ¥69 | 基础版 + 多周期指标（1h/4h/1d）+ 历史快照归档（CSV/SQLite）+ 自定义监控列表 |
| 专业版 Pro | ¥99 | 标准版 + 多渠道通知模板（邮件 / Telegram / 飞书 / 钉钉 / Slack Webhook）+ Docker 与定时任务部署脚本 + 使用答疑 |

## 3. 交付清单（规划）
1. `alerts/`：阈值规则引擎（支持 ≥ / ≤ / 变化幅度 / 连续触发去抖 / 冷却时间）。
2. `notify/`：通知适配器（SMTP 邮件、通用 Webhook；各渠道 token 由用户自行在本地环境变量配置）。
3. `indicators/`：多周期涨跌、振幅、实现波动率、跨源价差、资金费率汇总。
4. `storage/`：每小时快照落盘 CSV / SQLite，附导出脚本。
5. `dashboard/`：多周期版静态看板模板。
6. `deploy/`：cron / systemd timer / Docker Compose / GitHub Actions 四种部署示例。
7. `config.example.yaml`：监控列表、阈值、通知渠道配置示例。
8. 中文使用文档 + 常见问题。

> 注：以上模块为规划，需在上架前实际开发并测试通过；页面与文案不得宣称尚未完成的功能已经可用。

## 4. 上架文案草案

### 标题
开源行情监控看板 · 进阶自动化通知与多周期模板包（Python）

### 简介
基于开源项目 Public Market Pulse 的进阶模板：在每小时静态看板之外，增加阈值提醒、多周期指标、历史快照归档和多种部署方式。全部基于公开数据接口，无需交易所 API Key，不涉及任何交易下单。

### 你将获得
- 可配置的阈值提醒脚本与通知模板
- 多周期指标计算模块
- 历史快照归档与导出脚本
- 部署示例与中文文档

### 适合谁
- 想快速搭建自己的数据监控/提醒工具的 Python 开发者
- 需要定时汇总公开行情数据的分析爱好者

### 说明
- 数字商品，付款后获取下载链接。
- 仅用于数据监控与学习，不构成投资建议。
- 基础看板永久开源免费。

### English (for portfolio / international buyers)
**Advanced Alerts & Multi-Timeframe Template Pack** — configurable threshold alerts, multi-timeframe indicators, snapshot history and deployment recipes built on top of the open-source Public Market Pulse dashboard. Public data only, no API keys, no trading functionality.

## 5. 上架前检查
- [ ] 进阶模块开发完成并本地实测
- [ ] 准备 2–3 张效果截图（看板、提醒消息示例）
- [ ] 确认平台费率与提现方式（以平台当前规则为准）
- [ ] 商品页避免“收益”“荐币”等投资导向表述
- [ ] 把商品链接回填到 README 与看板页脚
