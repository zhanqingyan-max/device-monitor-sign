import csv
import json
import os
import time
from datetime import datetime

R = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(R, 'site')
os.makedirs(OUT, exist_ok=True)

BASE = 25.0
HOT = 40.0
GAP = 180  # 秒，超过算缺口


def fmt(t):
    return datetime.fromtimestamp(t).strftime('%m-%d %H:%M')


rows = list(csv.DictReader(open(os.path.join(R, 'data.csv'), encoding='utf-8')))
vals = []
for r in rows:
    if r['temp'] == '0' and r['hum'] == '0':
        continue
    t = int(time.mktime(time.strptime(r['time'], '%Y-%m-%d %H:%M:%S')))
    vals.append([t, int(r['temp']), int(r['hum'])])
vals.sort()

# 三个物理场地。同一场地内的进程断点不算新段，只在曲线上画成缺口。
WINDOW = [
    ('图书馆（设备调试＋白天使用）', '2026-12-09 13:27:31', '2026-12-09 22:10:00'),
    ('宿舍（整夜无人使用）', '2026-12-09 22:32:48', '2026-12-10 09:45:59'),
    ('12-10 换场地后（重摆出风侧）', '2026-12-10 13:29:00', '2026-12-31 00:00:00'),
]
ts = lambda s: int(time.mktime(time.strptime(s, '%Y-%m-%d %H:%M:%S')))

seginfo = []
for name, a, b in WINDOW:
    s = [v for v in vals if ts(a) <= v[0] <= ts(b)]
    if len(s) < 60:
        continue
    temps = [x[1] for x in s]
    seginfo.append(dict(name=name, start=s[0][0], end=s[-1][0], n=len(s),
                        span=(s[-1][0] - s[0][0]) / 3600.0,
                        lo=min(temps), hi=max(temps), dmax=max(temps) - BASE))

span_all = (vals[-1][0] - vals[0][0]) / 3600.0
now_txt = fmt(vals[-1][0])

seg_rows = ''.join(
    '<tr><td>%d. %s</td><td>%s — %s</td><td>%s 小时</td><td>%d 条</td><td>%d—%d℃</td><td>峰值 +%.1f℃</td></tr>'
    % (n, i['name'], fmt(i['start']), fmt(i['end']), '%.1f' % i['span'], i['n'], i['lo'], i['hi'], i['dmax'])
    for n, i in enumerate(seginfo, 1))

ai = open(os.path.join(R, 'AI整段结论.txt'), encoding='utf-8').read().strip()
cfg = json.load(open(os.path.join(R, 'ai_config.json'), encoding='utf-8'))

tpl = open(os.path.join(R, 'site_template.html'), encoding='utf-8').read()
html = (tpl.replace('@@DATA@@', json.dumps(vals, separators=(',', ':')))
           .replace('@@N@@', str(len(vals)))
           .replace('@@SPAN@@', '%.1f' % span_all)
           .replace('@@UNTIL@@', datetime.fromtimestamp(vals[-1][0]).strftime('%Y-%m-%d %H:%M'))
           .replace('@@SEGROWS@@', seg_rows)
           .replace('@@AI@@', ai)
           .replace('@@MODEL@@', cfg['model']))

with open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8') as f:
    f.write(html)
print('发布快照 %d 条，跨 %.1f 小时，截至 %s，页面 %.0f KB'
      % (len(vals), span_all, now_txt, len(html.encode('utf-8')) / 1024))
for i in seginfo:
    print('  %s %s—%s %.1fh %d条 峰值+%.1f℃' % (i['name'], fmt(i['start']), fmt(i['end']), i['span'], i['n'], i['dmax']))
