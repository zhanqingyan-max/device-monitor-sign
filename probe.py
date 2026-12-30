import csv
import io
import os
import subprocess
import sys
import time

R = os.path.dirname(os.path.abspath(__file__))
DUR = int(sys.argv[1]) if len(sys.argv) > 1 else 200


def last(n=1):
    rows = list(csv.reader(io.open(os.path.join(R, 'data.csv'), encoding='utf-8')))
    return [(r[0][11:], int(r[2]), int(r[3])) for r in rows[-n:]]


pre = last(6)
print('起负载前 %s' % pre)
base = max(x[1] for x in pre)

subprocess.Popen([sys.executable, os.path.join(R, 'run_load.py'),
                  '0', str(DUR)], creationflags=0x08 | 0x200)

seen = set()
peak = base
for k in range(DUR // 10 + 8):
    time.sleep(10)
    for t in last(30):
        if t[0] not in seen:
            seen.add(t[0])
    cur = last(1)[0]
    peak = max(peak, cur[1])
    if k % 3 == 0:
        print('  +%3ds  %s  %d℃ %d%%' % ((k + 1) * 10, cur[0], cur[1], cur[2]))

print('起负载前最高 %d℃，全程峰值 %d℃，上升 %d℃，结束时 %d℃' % (base, peak, peak - base, last(1)[0][1]))
print('判定', '能拍' if peak - base >= 2 else '拍不了，换方案')
