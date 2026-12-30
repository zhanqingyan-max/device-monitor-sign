import csv
import os
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, 'data.csv')
OUT = os.path.join(HERE, 'idle_base.txt')

mins = int(sys.argv[1]) if len(sys.argv) > 1 else 15

rows = list(csv.DictReader(open(CSV, encoding='utf-8')))
cut = (datetime.now() - timedelta(minutes=mins)).strftime('%Y-%m-%d %H:%M:%S')
w = [int(r['temp']) for r in rows if r['time'] >= cut]

if len(w) < 30:
    print('样本不足：只取到 %d 条，至少需要 30 条（5 分钟）。等采够再来。' % len(w))
    sys.exit(1)

spread = max(w) - min(w)
if spread > 2:
    print('这段时间温度波动 %d℃，不像空闲。请让机器真的停下来，等 15 分钟再来标。' % spread)
    sys.exit(1)

base = round(sum(w) / len(w), 1)
with open(OUT, 'w', encoding='utf-8') as f:
    f.write(str(base))

print('空闲基线已锁定为 %s℃' % base)
print('取样窗口：最近 %d 分钟，%d 条，波动 %d℃' % (mins, len(w), spread))
print('之后所有温升都以这个数为准，不再随段内最凉窗口漂移。')
