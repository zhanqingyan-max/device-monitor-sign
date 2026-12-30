# 设备状态监测立牌

一块 ESP32-S3 小立牌加一颗 DHT11 温湿度传感器，摆在笔记本出风口旁 1—2 厘米，每 10 秒测一次设备往外散的热，整段记录在板子和电脑各存一份。程序按七条规则给出状态（空闲平静／正常负载／负载偏高／散热异常／传感器异常），基线和阈值按这台设备自己的数据自适应；大模型只负责把升温事件写成依据和一句可执行建议，不许改判。判成散热异常或传感器异常时，本机弹窗加提示音，不用开着网页。被监测的设备不用装软件、不依赖系统接口，充电器、路由器这类设备也能测。

在线回放页（整段数据 60 倍速回放，静态快照）：https://device-monitor-9mf9fn1feki.qoder.zone

![展示页](截图_展示页.png)

## 它解决什么

笔记本风扇狂转、机身发烫，手摸得出烫，摸不出正不正常，也记不住昨天是不是也这样。这块小立牌摆在笔记本出风口旁 1—2 厘米，持续记录设备往外散的热，给出当前状态、判断依据和一句可执行建议。

## 文件清单

| 文件 | 作用 |
| --- | --- |
| main.py | 板子端程序（MicroPython）：连 WiFi，每 10 秒采样，写板载闪存 /log.txt，开 80 端口 HTTP 供电脑拉数，接受电脑下发的时间戳 |
| poll.py | 电脑端记录器：每 30 秒向板子拉一次，按时间戳去重，丢弃 0℃/0% 坏值，追加写 data.csv |
| server.py | 本机展示服务：展示页、/api/data、/api/ai（模型判断，缓存 300 秒）、七条规则初判、后台 watch 弹窗 |
| dashboard.html | 本机展示页：数字卡 + 温度／湿度曲线（原生 canvas）+ 程序判据 + AI 结论 |
| alert_demo.py | 演示弹窗：`--now` 立刻弹一次，或后台等 Ctrl+Alt+P |
| keepalive.py | 进程守护：每 60 秒检查 poll.py、server.py，掉线就重新拉起 |
| merge.py | 合并板子闪存日志与 data.csv 去重，输出 data_merged.csv，列出超过 60 秒的缺口 |
| lock_base.py | 人工标定空闲基线：取最近 N 分钟（默认 15）均值写 idle_base.txt |
| mark.py | 设定有效起点，写 valid_from.txt |
| plot.py | 用 matplotlib 把 data.csv 画成 图_整晚曲线.png、图_两段对比.png |
| build_site.py + site_template.html | 把整段数据生成静态回放页 site/index.html |
| probe.py / run_load.py / selftest.py | 满载测试辅助：run_load.py 烧 CPU，probe.py、selftest.py 边烧边看读数 |
| ai_config.json | 模型接口地址、模型名、Key 文件名 |
| key.txt | 不在仓库里，自己新建，一行 API Key |
| idle_base.txt | 人工锁定的空闲基线值 |
| valid_from.txt | 有效起点，之前的采样属于调试阶段，不进判据 |
| data.csv | 实测数据 8025 条，2026-12-09 到 12-11 |
| data_adapter.csv | 戴尔 65W 充电器段实测数据 |
| AI整段结论.txt | 模型对整段数据的一次真实输出原文 |

## 数据怎么走

1 测：DHT11 接在 GPIO4 上，每 10 秒量一次温湿度。
2 存：每条读数写进板载闪存，电脑不在也一直在记；板子每次开机把开机次数加一，序号带上它，重启不撞号。
3 取：板子开了一个网址，电脑每 30 秒取走新读数，坏值丢弃，写进表格；校园网和手机热点屏蔽了 NTP，时间戳由电脑在拉数时带给板子换算（`GET /?t=<unix>`）。
4 判和说：程序读表格，按七条规则算出状态，再把统计和升温事件交给大模型写结论。

## 判据在代码里，模型只许解释

最早让模型直接判，它把升温 2.5℃ 说成“空闲平静”。所以阈值全在代码里算（server.py 的 baseline / thresholds / verdict）：

- 基线：取本机数据里最长的平稳段（相邻间隔不超过 60 秒、温度极差不超过 1℃、至少 15 分钟）的均值，本设备算出 25.0℃；找不到 15 分钟以上的平稳段时退回最凉的 5 分钟窗口。人工锁定的 idle_base.txt 只在与自动值相差不超过 2.0℃ 时沿用，差得多说明换了设备或环境，按当前数据重算。
- 两档温升阈值：取这台设备温升分布的 75% 和 90% 分位点（下限 1℃，高档至少比低档高 1℃ 且不低于 2℃），本设备算出 1℃ 和 3℃。换成平时就升十来度的游戏本，两条线跟着变。
- 七条规则按顺序走，命中即停：最近 30 条读数全为 0℃/0%，判传感器异常（数据线接触不良）；最近 90 条温湿度完全不变（15 分钟），判传感器异常；最近 10 分钟最低读数不低于 40℃，直接判散热异常，不看温升；其余按温升分档，超高档且持续 5 分钟不回落是散热异常，超高档是负载偏高，达到低档是正常负载，低于低档是空闲平静。
- 大模型只写“状态／依据／建议”三段，状态必须与程序初判一致，不许自己重算阈值（server.py 的 PROMPT）。
- 判成散热异常或传感器异常，程序直接在本机弹窗加提示音，不用开着网页；后台每 30 秒自查一次，同一状态 30 分钟内不重复弹（watch / alert）。

## 大模型调用在哪

server.py 的 call_ai()：把最近 30 分钟统计、本段历史、程序检测出的升温事件、最近一小时每分钟抽样、程序初判一起组成提示词，POST 到 ai_config.json 里 base_url 的 `/chat/completions`（OpenAI 兼容格式），模型返回三段文字。任何 OpenAI 兼容接口都能用，改 ai_config.json 即可：

```json
{
  "base_url": "https://aiping.cn/api/v1",
  "model": "GLM-4.7-Flash",
  "key_file": "key.txt"
}
```

Key 放在同目录 key.txt（一行），代码只读文件不硬编码，仓库里没有 Key。

## 部署教程

### 1 硬件与接线

主控 Guition ESP32-1732S019N-1（ESP32-S3-WROOM-1，16MB Flash，板载 1.47 寸 IPS 屏 170×320）；传感器 DHT11 三针模块。

DHT11 丝印从左到右 GND / DATA / VCC：

- GND → 板子 P1 排的 GND
- VCC → 板子 P1 排的 3.3V
- DATA → 板子 P1 排的 GPIO4

绝对不要接 5V：DHT11 数据线电压跟随供电电压，接 5V 会把 5V 灌进 3.3V 的 ESP32-S3，可能烧板。

### 2 刷 MicroPython

给 ESP32-S3 刷 MicroPython v1.29.0（ESP32_GENERIC_S3 固件，从 micropython.org 下载，esptool 烧到 0x0）：

```
esptool --chip esp32s3 --port COM3 erase_flash
esptool --chip esp32s3 --port COM3 write_flash 0x0 ESP32_GENERIC_S3-v1.29.0.bin
```

### 3 板子端 main.py

把 main.py 顶部 NETS 改成你的 WiFi（ESP32-S3 只支持 2.4GHz）：

```python
NETS = [('你的WiFi名', '你的WiFi密码')]
```

把 main.py 传到板子根目录（Thonny：文件 → 另存为 → MicroPython 设备；或 mpremote），上电自动运行。串口会打印 `boot <开机次数> ... listening on <板子IP>`，记下这个 IP。

### 4 电脑端 poll.py

把 poll.py 顶部 BOARD 改成板子的 IP（如 `http://192.168.70.18/`），电脑与板子连同一个热点，运行：

```
python poll.py
```

每 30 秒拉一次，写入 data.csv（列：time, seq, temp, hum）。

### 5 配置 key.txt 与 ai_config.json

在仓库根目录新建 key.txt，里面只写一行你的 API Key（AI Ping 平台 https://aiping.cn 申请，OpenAI 兼容）。ai_config.json 已配好 base_url、model、key_file。

### 6 启动展示页

```
python server.py
```

浏览器打开 http://127.0.0.1:8000 。页面每 10 秒刷新数据、每 60 秒刷新 AI 结论；后台每 30 秒自己算一次判据，判成散热异常或传感器异常就弹窗 + 提示音。

### 7 可选

- 弹窗演示：`python alert_demo.py --now` 按当前数据弹一次；不带参数运行后按 Ctrl+Alt+P 弹。
- 守护：`python keepalive.py`。
- 基线／有效起点：`python lock_base.py 15`、`python mark.py`。
- 合并与缺口：`python merge.py`。
- 画图：`python plot.py`（需要 matplotlib）。
- 静态回放页：`python build_site.py` 生成 site/index.html。

## 实测

2026 年 12 月 9 日到 11 日，连续记录 8025 条、34.8 小时，换了两次场地。白天有人使用那段，最高比空闲基线高 8℃；整夜无人使用那段，最高只有 2℃，长时间贴着基线走。

![两段对比](图_两段对比.png)

![整晚曲线](图_整晚曲线.png)

12 月 10 日晚满载实录：从 23℃ 五级台阶爬到 28℃，满载停了又掉回 23℃，判据跟着从空闲平静改到负载偏高再改回来。另测过戴尔 65W 充电器，18 分钟升 4℃。

## 能力边界

- DHT11 精度 ±2℃，量程 0—50℃，测的是设备周围空气，不是芯片温度，也不是表面温度，替代不了读硬件寄存器的监控软件，看的是长时间趋势。
- 湿度低于 20% 的量程下限，只看趋势，不报绝对值。
- 实测只在笔记本上成段（34.8 小时）；充电器 18 分钟；路由器还没测。换设备后基线、阈值按它的数据自动重算，摆位仍要人摆；位置一挪曲线多一个台阶，所以要求摆好不动。
- 在线回放页是静态快照：打开是整段记录 60 倍速回放，可切近 1 小时／近 6 小时／近 24 小时／全程，可暂停；空闲基线、40℃ 高温红线、数据缺口都画在图上。
