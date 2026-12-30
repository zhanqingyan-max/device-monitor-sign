import csv
import json
import os
import urllib.request
from datetime import datetime

BOARD_LOG = 'http://192.168.70.18/log'
HERE = os.path.dirname(os.path.abspath(__file__))
USB_LOG = os.path.join(HERE, 'board_log.txt')
CSV = os.path.join(HERE, 'data.csv')
OUT = os.path.join(HERE, 'data_merged.csv')
GAP = 60
# 传感器固定到位、调试结束的时刻，由 valid_from.txt 决定。之前的采样不进合并结果。
VALID_FILE = os.path.join(HERE, 'valid_from.txt')
VALID_FROM_DEFAULT = '2026-12-09 13:27:31'


def valid_from():
    try:
        with open(VALID_FILE, encoding='utf-8') as f:
            v = f.read().strip()
        if len(v) == 19:
            return v
    except OSError:
        pass
    return VALID_FROM_DEFAULT


VALID_FROM = valid_from()
VALID_TS = int(datetime.strptime(VALID_FROM, '%Y-%m-%d %H:%M:%S').timestamp())


def fmt(ts):
    return datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')


def from_board():
    text = ''
    try:
        with urllib.request.urlopen(BOARD_LOG, timeout=25) as r:
            text = r.read().decode('utf-8', 'ignore')
    except Exception as e:
        print('HTTP 取板子日志失败，改用 USB 拷贝那份:', e)
    lines = [l for l in text.splitlines() if l.strip()]
    if os.path.exists(USB_LOG):
        usb = [l for l in open(USB_LOG, encoding='utf-8', errors='ignore').read().splitlines() if l.strip()]
        if len(usb) > len(lines):
            print('USB 那份更长（%d 对 %d），以 USB 为准' % (len(usb), len(lines)))
            lines = usb
    out = []
    for line in lines:
        p = line.split(',')
        if len(p) != 4:
            continue
        seq, at, temp, hum = (int(x) for x in p)
        if at and not (temp == 0 and hum == 0):
            out.append((at, temp, hum))
    return out


def from_csv():
    if not os.path.exists(CSV):
        return []
    out = []
    with open(CSV, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            try:
                at = int(datetime.strptime(r['time'], '%Y-%m-%d %H:%M:%S').timestamp())
            except ValueError:
                continue
            temp, hum = int(r['temp']), int(r['hum'])
            if not (temp == 0 and hum == 0):
                out.append((at, temp, hum))
    return out


merged = {}
raw = from_csv() + from_board()
for at, temp, hum in raw:
    if at >= VALID_TS:
        merged[at] = (temp, hum)

rows = sorted(merged.items())
print('原始', len(raw), '条，剔除传感器未就位阶段', len(raw) - len(rows), '条')
with open(OUT, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['time', 'temp', 'hum'])
    for at, (temp, hum) in rows:
        w.writerow([fmt(at), temp, hum])

print('合并后', len(rows), '条 ->', OUT)
if rows:
    temps = [v[0] for _, v in rows]
    hums = [v[1] for _, v in rows]
    print('时间跨度', fmt(rows[0][0]), '到', fmt(rows[-1][0]))
    print('温度 %d 到 %d，平均 %.1f' % (min(temps), max(temps), sum(temps) / len(temps)))
    print('湿度 %d 到 %d，平均 %.1f' % (min(hums), max(hums), sum(hums) / len(hums)))
    gaps = [(rows[i][0], rows[i + 1][0]) for i in range(len(rows) - 1)
            if rows[i + 1][0] - rows[i][0] > GAP]
    print('缺口', len(gaps), '处（超过 %d 秒）' % GAP)
    for a, b in gaps[:20]:
        print('  ', fmt(a), '->', fmt(b), '缺 %d 秒' % (b - a))
