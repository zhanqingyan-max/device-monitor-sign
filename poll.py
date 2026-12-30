import csv
import json
import os
import time
import urllib.request
from datetime import datetime

BOARD = 'http://192.168.70.18/'
CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.csv')
EVERY = 30

if not os.path.exists(CSV):
    with open(CSV, 'w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerow(['time', 'seq', 'temp', 'hum'])

last_at = 0
if os.path.exists(CSV):
    with open(CSV, encoding='utf-8') as f:
        for line in f:
            p = line.strip().split(',')
            if len(p) == 4 and p[0][:2] == '20':
                try:
                    last_at = max(last_at, int(datetime.strptime(p[0], '%Y-%m-%d %H:%M:%S').timestamp()))
                except ValueError:
                    pass

fail = 0

while True:
    try:
        url = BOARD + '?t=%d' % int(time.time())
        with urllib.request.urlopen(url, timeout=8) as r:
            d = json.loads(r.read())
        new = [x for x in d.get('data', []) if x[1] > last_at and not (x[2] == 0 and x[3] == 0)]
        if new:
            with open(CSV, 'a', newline='', encoding='utf-8') as f:
                w = csv.writer(f)
                for seq, at, temp, hum in new:
                    w.writerow([datetime.fromtimestamp(at).strftime('%Y-%m-%d %H:%M:%S'), seq, temp, hum])
            last_at = new[-1][1]
            print(datetime.now().strftime('%H:%M:%S'), '新增', len(new), '条，最新', new[-1][2], '℃', new[-1][3], '%')
        fail = 0
    except Exception as e:
        fail += 1
        print(datetime.now().strftime('%H:%M:%S'), '取数失败', fail, '次:', e)
    time.sleep(EVERY)
