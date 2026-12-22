# Python 公开行情数据监控看板 24 小时挂机部署教程（Ubuntu 轻量服务器 · 零基础保姆级）

> 备选标题（按平台调性三选一）
>
> - 知乎：电脑一关机，监控脚本就停了？一台入门轻量服务器，让 Python 公开数据看板 24 小时自动更新
> - 掘金 / CSDN：从零部署：用 Ubuntu 轻量服务器 + cron / systemd timer 让 Python 公开行情监控看板每 5 分钟自动更新
> - 公众号：5 分钟上手：把 Python 公开数据监控看板搬上云，24 小时挂机自动跑

## 一、为什么本机挂脚本不够稳

很多人写完一个 Python 数据监控脚本，第一反应是放在自己电脑上跑。用几天就会遇到三个问题：

1. **电脑会关机、会睡眠、会断网。** 笔记本合盖、系统自动更新重启、家里 Wi-Fi 掉线，脚本就停了，等你发现时数据已经断了好几个小时。
2. **GitHub Actions 定时任务只能按小时级别跑，而且不准时。** 以开源项目 public-market-pulse 为例，它的工作流配置是每小时第 7 分钟执行一次（`cron: "7 * * * *"`），官方也注明负载高时可能延迟。想改成每 5 分钟、每 1 分钟，甚至按自己的节奏跑，Actions 并不合适：最短间隔受限、排队延迟不可控，而且公开仓库的定时任务长期无提交活动后还可能被自动停用。
3. **想加飞书 / 钉钉提醒时，需要一个一直在线的执行环境。** 阈值提醒只有"按时检查"才有意义，执行环境一停，提醒也就断了。

说白了，监控类脚本的价值就在于"持续在线"，执行环境不稳定，后面的看板和提醒都会跟着失效。

解决办法很简单：把脚本放到一台**一直开机、一直联网**的轻量应用服务器上，用系统自带的定时任务调度。本文用一个完全开源、不需要任何 API Key 的 Python 项目做演示，从登录服务器到 24 小时自动更新，全程命令可直接复制。

演示项目：public-market-pulse（MIT 开源）
源码：https://github.com/AI-Quant-TianYi/public-market-pulse
在线看板：https://ai-quant-tianyi.github.io/public-market-pulse/

它会定时读取多个公开数据源的行情数据，计算价格、24h 涨跌幅、7d 涨跌幅、24h 振幅、24h 实现波动率、跨数据源价差等指标，生成一个静态 HTML 看板；任一数据源失败会自动降级，全部失败时保留上一次的数据。

## 二、选一台最便宜的入门轻量应用服务器

跑这种"定时拉数据 + 生成静态页面"的脚本，对配置要求很低：1 核 1G 或 2 核 2G 的入门轻量应用服务器就够用，镜像选 **Ubuntu 22.04 / 24.04**。

阿里云和腾讯云都有面向新用户的轻量应用服务器首单优惠，建议这样对比：

| 对比项 | 阿里云轻量应用服务器 | 腾讯云轻量应用服务器 |
| --- | --- | --- |
| 新客入口 | https://www.aliyun.com/product/swas?source=5176.29345612&userCode=7jgon341 | https://curl.qcloud.com/7TJQ3zo6 |
| 看什么 | 首单实付价、购买时长（1 年 / 3 年）、CPU / 内存、每月流量包、地域 | 同左 |
| 怎么比 | 折算成"每月成本 = 实付价 ÷ 购买月数"，再看流量包是否够用 | 同左 |
| 镜像 | Ubuntu 22.04 / 24.04 | Ubuntu 22.04 / 24.04 |

**对比小提示：**

- 价格和活动经常变动，请以两个入口页面**当时显示的新客首单价**为准，本文不写死价格。
- 优先选**中国香港或海外地域**：一是不用备案，二是访问境外公开数据接口更稳定。大陆地域的服务器访问部分境外公开接口可能超时，详见第五部分"坑 3"。
- 只买自己确实要用的配置和时长，不要为了优惠买用不上的多年套餐。

## 三、Ubuntu 5 分钟部署实战

### 3.1 SSH 登录服务器

购买后在控制台找到服务器的**公网 IP**，并设置或重置登录密码（也可以绑定 SSH 密钥）。在自己电脑的终端（Windows 可用 PowerShell 或 Windows Terminal）执行：

```bash
ssh root@你的服务器公网IP
```

第一次连接会提示是否信任主机，输入 `yes` 回车，再输入密码即可。如果你用的是 ubuntu 用户，把 `root` 换成 `ubuntu`，后面需要管理员权限的命令前加 `sudo`。

### 3.2 安装 Python 3、venv 和 git

```bash
apt-get update
apt-get install -y git python3 python3-venv python3-pip cron
python3 --version
timedatectl set-timezone Asia/Shanghai
```

项目要求 Python 3.10 及以上，Ubuntu 22.04 / 24.04 自带的版本满足。最后一行把服务器时区设为北京时间，方便看日志。

### 3.3 拉取源码并安装依赖

```bash
cd /root
git clone https://github.com/AI-Quant-TianYi/public-market-pulse.git
cd public-market-pulse
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

依赖只有一个：`requests>=2.31,<3`。

### 3.4 手动跑一次，确认能出数据

```bash
cd /root/public-market-pulse
.venv/bin/python src/fetch_market.py --out docs/data.json
.venv/bin/python src/build_site.py --data docs/data.json --out docs/index.html
```

第一条命令成功时会输出类似：

```text
INFO wrote docs/data.json | assets=20 | sources={'Binance spot': True, 'OKX spot': True, 'CoinGecko': True} | ...
```

第二条会输出 `wrote docs/index.html ...`。想临时在浏览器里看效果，可以起一个临时静态服务：

```bash
cd /root/public-market-pulse/docs
python3 -m http.server 8080
```

然后访问 `http://你的服务器公网IP:8080`（需要在控制台防火墙 / 安全组里放行 TCP 8080 端口）。看完按 `Ctrl+C` 结束。

### 3.5 方式 A：用 cron 每 5 分钟自动更新

先写一个一键更新脚本，把"拉数据 + 生成页面"两步合在一起：

```bash
cat > /root/public-market-pulse/run_once.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
cd /root/public-market-pulse
.venv/bin/python src/fetch_market.py --out docs/data.json
.venv/bin/python src/build_site.py --data docs/data.json --out docs/index.html
EOF
chmod +x /root/public-market-pulse/run_once.sh
mkdir -p /root/public-market-pulse/logs
```

写入 cron（每 5 分钟执行一次，输出追加到日志）：

```bash
( crontab -l 2>/dev/null | grep -v 'public-market-pulse/run_once.sh' ; echo '*/5 * * * * /root/public-market-pulse/run_once.sh >> /root/public-market-pulse/logs/pulse.log 2>&1' ) | crontab -
crontab -l
systemctl enable --now cron
```

等 5–10 分钟后查看日志：

```bash
tail -n 20 /root/public-market-pulse/logs/pulse.log
```

### 3.6 方式 B：用 systemd timer（推荐，日志更好查）

cron 和 systemd timer **二选一即可**，不要同时开，否则会重复执行。

```bash
cat > /etc/systemd/system/market-pulse.service <<'EOF'
[Unit]
Description=Public Market Pulse: fetch public data and build dashboard
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
WorkingDirectory=/root/public-market-pulse
ExecStart=/root/public-market-pulse/.venv/bin/python src/fetch_market.py --out docs/data.json
ExecStart=/root/public-market-pulse/.venv/bin/python src/build_site.py --data docs/data.json --out docs/index.html
EOF

cat > /etc/systemd/system/market-pulse.timer <<'EOF'
[Unit]
Description=Run Public Market Pulse every 5 minutes

[Timer]
OnBootSec=1min
OnUnitActiveSec=5min
Persistent=true

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now market-pulse.timer
systemctl list-timers market-pulse.timer
```

手动触发一次并查看日志：

```bash
systemctl start market-pulse.service
journalctl -u market-pulse.service -n 30 --no-pager
```

服务器重启后 timer 会自动恢复，不需要人工干预。想改频率，只需修改 `OnUnitActiveSec=5min` 里的数字，然后执行 `systemctl daemon-reload`。

### 3.8 以后如何更新代码和自定义监控列表

源码更新后，在服务器上拉取最新版本即可，虚拟环境和定时任务都不用重装：

```bash
cd /root/public-market-pulse
git pull
.venv/bin/pip install -r requirements.txt
./run_once.sh
```

如果 `git pull` 提示本地的 `docs/data.json` 或 `docs/index.html` 有改动导致冲突，先丢弃本地生成的结果再拉取：

```bash
cd /root/public-market-pulse
git checkout -- docs/data.json docs/index.html
git pull
```

想更换监控的标的，编辑 `src/fetch_market.py` 里的 `ASSETS` 列表；想调整看板页脚链接，编辑 `src/build_site.py` 里的 `LINKS`。改完手动执行一次 `./run_once.sh`，确认 `docs/index.html` 正常生成即可。

### 3.7 （可选）让看板在服务器上长期可访问

```bash
cat > /etc/systemd/system/market-pulse-web.service <<'EOF'
[Unit]
Description=Serve Public Market Pulse dashboard on port 8080
After=network.target

[Service]
WorkingDirectory=/root/public-market-pulse/docs
ExecStart=/usr/bin/python3 -m http.server 8080 --bind 0.0.0.0
Restart=always

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now market-pulse-web.service
```

在控制台防火墙放行 TCP 8080 后，访问 `http://你的服务器公网IP:8080`。如果不想公开，就不放行端口，改用 SSH 隧道在本机查看：`ssh -L 8080:127.0.0.1:8080 root@你的服务器公网IP`，然后打开本机 `http://127.0.0.1:8080`。

## 四、日志排查：最常见的 3 个坑

**坑 1：创建虚拟环境时报 `ensurepip is not available`**
原因是没装 `python3-venv`。执行 `apt-get install -y python3-venv`，删掉半成品后重建：

```bash
rm -rf /root/public-market-pulse/.venv
cd /root/public-market-pulse && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

**坑 2：手动运行正常，定时任务却不执行或报 `No such file or directory`**
定时任务的运行环境和登录终端不同，最常见原因是用了相对路径。本文所有命令都写了绝对路径 `/root/public-market-pulse`，如果你换成 ubuntu 用户，要把路径里的 `/root` 改成 `/home/ubuntu`。排查命令：

```bash
crontab -l
grep CRON /var/log/syslog | tail -n 20
systemctl status cron
journalctl -u market-pulse.service -n 50 --no-pager
```

**坑 3：日志里出现请求超时、重试，或 `all data sources failed`**
多半是服务器访问公开数据接口不稳定。先逐个测试连通性：

```bash
curl -I -m 10 https://data-api.binance.vision
curl -I -m 10 https://www.okx.com
curl -I -m 10 https://api.coingecko.com
```

项目本身带重试、指数退避和数据源降级，全部失败时也不会覆盖旧数据，所以偶发超时不用慌。如果持续失败，检查服务器出站网络，或在购买时选择中国香港 / 海外地域。

## 五、进阶：加上阈值提醒和历史落盘

开源看板解决的是"定时看"，如果你还想要"超过阈值主动提醒"，可以在同一台服务器上继续扩展：

- **阈值提醒**：按价格、24h 涨跌幅、跨源价差、振幅、波动率等条件检查，触发后推送到飞书 / 钉钉 / 企业微信群机器人，并带冷却时间防止刷屏。
- **历史落盘**：把每次快照保存为 CSV / SQLite，方便之后做统计和复盘。
- **多周期指标**：1h / 4h / 1d 多周期汇总。

这些能力我整理成了配套的 Python 工程模板包（含中文注释、配置示例和 cron / systemd 部署示例），放在爱发电：https://ifdian.net/a/aiquanttianyi

基础看板本身永久开源免费，不需要模板包也能完整跑通本文所有步骤。

## 六、免责声明

1. 本文及演示项目仅读取公开数据接口，用于技术学习、数据监控与展示，不包含任何交易、下单或资金操作功能，也不索取任何账户密钥。
2. 本文内容不构成任何投资建议。数据版权归各公开数据接口提供方所有，使用时请遵守其接口条款与所在地区法律法规。
3. 云服务器价格、优惠活动和推广规则以阿里云、腾讯云官方页面当时公示为准。文中部分链接为推广链接，通过链接购买不会增加你的任何费用。
4. 请勿使用本人或同一主体的多个账号互相购买以获取推广奖励，此类订单会被平台判定为无效。

## 七、平台分发清单

| 平台 | 外链注意事项 | 建议做法 |
| --- | --- | --- |
| 知乎 | 正文可以放外链，但推广性质过重可能被限流 | 标题用"问题式"，链接放在正文对应步骤处，文末保留免责声明 |
| CSDN | 可放外链；代码块会被识别，注意保留语言标记 | 标题带"从零部署 / Ubuntu / cron"等搜索关键词，分类选 Python / Linux |
| 掘金 | 可放外链；社区对纯广告内容较敏感 | 以技术步骤为主，推广链接只出现在"选服务器"对比表里 |
| 公众号 | 正文不能直接放可点击的外部链接 | 把链接放到"阅读原文"，或在文末写"链接见评论区置顶"，并在评论区置顶完整链接；也可以放链接文字让读者复制 |
