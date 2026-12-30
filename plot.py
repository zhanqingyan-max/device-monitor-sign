import csv
import os
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, 'data.csv')
LIB_A = datetime(2026, 12, 9, 13, 27, 31)
LIB_B = datetime(2026, 12, 9, 22, 10, 0)
DORM_A = datetime(2026, 12, 9, 22, 32, 48)
DORM_BASE = 25.0


def load():
    ts, t, h = [], [], []
    with open(CSV, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if r['temp'] == '0' and r['hum'] == '0':
                continue
            ts.append(datetime.strptime(r['time'], '%Y-%m-%d %H:%M:%S'))
            t.append(int(r['temp']))
            h.append(int(r['hum']))
    return ts, t, h


def window(ts, t, h, a, b):
    i = [k for k, x in enumerate(ts) if a <= x <= b]
    return [ts[k] for k in i], [t[k] for k in i], [h[k] for k in i]


def coolest_base(ts, t, minutes=10):
    step = minutes * 6
    if len(t) < step:
        return sum(t) / len(t)
    means = [sum(t[i:i + step]) / step for i in range(0, len(t) - step + 1, step)]
    return min(means)


ts, t, h = load()
lib_ts, lib_t, lib_h = window(ts, t, h, LIB_A, LIB_B)
dor_ts, dor_t, dor_h = window(ts, t, h, DORM_A, max(ts))
lib_base = coolest_base(lib_ts, lib_t)

# 图一：整晚（宿舍段）绝对温度＋基线＋缺口
fig, ax = plt.subplots(figsize=(11, 4.2))
ax.plot(dor_ts, dor_t, color='#2f6fd0', lw=1.4, label='出风口旁温度')
ax.axhline(DORM_BASE, color='#c0392b', ls='--', lw=1.2,
           label='空闲基线 %.1f℃（09:39 人工标定）' % DORM_BASE)
ax.axvspan(datetime(2026, 12, 9, 23, 18, 28), datetime(2026, 12, 9, 23, 40, 9),
           color='#e67e22', alpha=.25, label='记录缺口 21 分钟')
ax.set_ylim(20, 30)
ax.set_ylabel('℃')
ax.set_title('连续监测 11 小时：笔记本出风口旁温度（宿舍段，整夜无人使用）')
ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
ax.xaxis.set_major_locator(mdates.HourLocator(interval=1))
ax.legend(loc='upper right', fontsize=9, framealpha=.9)
ax.grid(alpha=.25)
fig.autofmt_xdate()
fig.tight_layout()
fig.savefig(os.path.join(HERE, '图_整晚曲线.png'), dpi=150)
plt.close(fig)

# 图二：两段环境对比，都改成相对各自基线的温升
fig, ax = plt.subplots(figsize=(11, 4.2))
ax.plot(lib_ts, [x - lib_base for x in lib_t], color='#7f8c8d', lw=1.2,
        label='图书馆段（白天，有人使用，基线 %.1f℃）' % lib_base)
ax.plot(dor_ts, [x - DORM_BASE for x in dor_t], color='#2f6fd0', lw=1.8,
        label='宿舍段（基线 %.1f℃，整夜无人使用）' % DORM_BASE)
ax.axhline(0, color='#c0392b', lw=1)
ax.axhline(3, color='#e67e22', ls=':', lw=1, label='温升 3℃＝负载偏高线')
ax.set_ylim(-2.5, 8.5)
ax.set_ylabel('相对基线温升 ℃')
ax.set_title('同一台机器两段连续监测，全部折算成相对各自空闲基线的温升')
ax.xaxis.set_major_formatter(mdates.DateFormatter('%m-%d %H:%M'))
ax.xaxis.set_major_locator(mdates.HourLocator(interval=2))
ax.legend(loc='upper right', fontsize=9, framealpha=.9)
ax.grid(alpha=.25)
fig.autofmt_xdate()
fig.tight_layout()
fig.savefig(os.path.join(HERE, '图_两段对比.png'), dpi=150)
plt.close(fig)

print('图书馆段 %d 条，基线 %.1f℃，最高温升 %.1f℃' % (len(lib_t), lib_base, max(lib_t) - lib_base))
print('宿舍段 %d 条，基线 %.1f℃，最高温升 %.1f℃' % (len(dor_t), DORM_BASE, max(dor_t) - DORM_BASE))
print('宿舍段湿度范围 %d-%d%%，DHT11 量程下限是 20%%' % (min(dor_h), max(dor_h)))
print('已输出 图_整晚曲线.png 和 图_两段对比.png')
