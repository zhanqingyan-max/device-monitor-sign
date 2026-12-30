import csv
import json
import os
import threading
import time
import urllib.request
from collections import deque
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(ROOT, 'data.csv')
CFG = os.path.join(ROOT, 'ai_config.json')
HTML = os.path.join(ROOT, 'dashboard.html')

AI_TTL = 300
RECENT_MIN = 30
# 传感器固定到位、调试结束的时刻。之前的采样属于接线调试和挪动阶段，测的是房间
# 空气，不进判据，否则整段最低值会把模型带跑。这个时刻由 valid_from.txt 决定。
VALID_FILE = os.path.join(ROOT, 'valid_from.txt')
VALID_FROM_DEFAULT = '2026-12-09 13:27:31'
_ai = {'text': '', 'at': 0, 'err': ''}


def valid_from():
    try:
        with open(VALID_FILE, encoding='utf-8') as f:
            v = f.read().strip()
        if len(v) == 19:
            return v
    except OSError:
        pass
    return VALID_FROM_DEFAULT


def read_rows():
    cut = valid_from()
    rows = []
    with open(CSV, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if r['time'] < cut:
                continue
            rows.append([r['time'], int(r['seq']), int(r['temp']), int(r['hum'])])
    return rows


def stats(rows):
    if not rows:
        return {}
    temps = [r[2] for r in rows]
    hums = [r[3] for r in rows]
    n = len(temps)
    h = n // 2
    early = sum(temps[:h]) / h if h else temps[0]
    late = sum(temps[h:]) / (n - h) if n - h else temps[-1]
    return {
        'n': n,
        'start': rows[0][0],
        'end': rows[-1][0],
        'temp_now': temps[-1],
        'hum_now': hums[-1],
        'temp_min': min(temps),
        'temp_max': max(temps),
        'hum_min': min(hums),
        'hum_max': max(hums),
        'temp_mean': round(sum(temps) / n, 1),
        'temp_delta': round(late - early, 1),
    }


BASE_FILE = os.path.join(ROOT, 'idle_base.txt')
HOT_LIMIT = 40
AUTO_TOL = 2.0  # 人工锁定值与数据自算值相差超过它，就按换设备/换环境处理，改用自动值


def _epoch(s):
    return time.mktime(time.strptime(s, '%Y-%m-%d %H:%M:%S'))


def auto_baseline(rows):
    """按当前这份数据自己算空闲基线，不写死任何数：取持续时间最长的平稳段
    （相邻间隔不超过 60 秒、温度极差不超过 1℃）的均值，即设备停得最久的那一档温度。
    找不到 15 分钟以上的平稳段（数据太短）时，退回最凉的 5 分钟窗口。"""
    if len(rows) < 30:
        return None
    ts = [_epoch(r[0]) for r in rows]
    vals = [r[2] for r in rows]
    best = (0, 0, 0)
    lo, hi, left = deque(), deque(), 0
    for right in range(len(vals)):
        if right and ts[right] - ts[right - 1] > 60:
            left = right
            lo.clear()
            hi.clear()
        while hi and vals[hi[-1]] <= vals[right]:
            hi.pop()
        hi.append(right)
        while lo and vals[lo[-1]] >= vals[right]:
            lo.pop()
        lo.append(right)
        while vals[hi[0]] - vals[lo[0]] > 1:
            left += 1
            if hi[0] < left:
                hi.popleft()
            if lo[0] < left:
                lo.popleft()
        if ts[right] - ts[left] > best[0]:
            best = (ts[right] - ts[left], left, right)
    if best[0] >= 15 * 60:
        a, b = best[1], best[2]
        seg = vals[a:b + 1]
        return round(sum(seg) / len(seg), 1), rows[a][0][11:16], '自动标定（本设备数据里最长的平稳段）'
    step = 30
    means = [(sum(vals[i:i + step]) / step, i) for i in range(0, len(rows) - step + 1, step)]
    if not means:
        return None
    v, i = min(means)
    return round(v, 1), rows[i][0][11:16], '自动标定（本设备数据里最凉的 5 分钟窗口）'


def thresholds(rows, base):
    """温升阈值按这台设备自己的表现定，不写死：75% 的时间温升不超过的档是
    空闲平静的上限，90% 的时间不超过的档是偏高线。数据不足 30 条时用 1℃/3℃。"""
    d = sorted(r[2] - base for r in rows)
    if len(d) < 30:
        return 1.0, 3.0
    n = len(d)
    lo = max(1.0, float(d[min(n - 1, int(n * 0.75))]))
    hi = max(lo + 1.0, float(d[min(n - 1, int(n * 0.90))]), 2.0)
    return lo, hi


def baseline(rows):
    """人工锁定值只在跟数据自算值相差不超过 AUTO_TOL 时沿用；差得多说明换了
    设备或者摆放环境变了，自动按当前这份数据重算，换设备不用改代码。"""
    if not rows:
        return {}
    auto = auto_baseline(rows)
    manual = None
    try:
        with open(BASE_FILE, encoding='utf-8') as f:
            manual = float(f.read().strip())
    except (OSError, ValueError):
        pass

    if auto is None:
        if manual is None:
            return {}
        base, at, src = manual, rows[-1][0][11:16], '人工标定（空闲时实测锁定）'
    else:
        abase, aat, asrc = auto
        if manual is not None and abs(manual - abase) <= AUTO_TOL:
            base, at, src = manual, rows[-1][0][11:16], '人工标定（空闲时实测锁定）'
        elif manual is not None:
            base, at, src = abase, aat, '%s；人工锁定值 %.1f℃ 与本设备数据不符，已按本设备数据重标' % (asrc, manual)
        else:
            base, at, src = abase, aat, asrc

    now = rows[-1][2]
    peak = max(r[2] for r in rows)
    last10 = [r[2] for r in rows[-60:]]
    hot = len(last10) >= 30 and min(last10) >= HOT_LIMIT
    lo, hi = thresholds(rows, base)
    return {'base': base, 'base_src': src,
            'base_at': at, 'lo': lo, 'hi': hi,
            'd_now': round(now - base, 1), 'd_peak': round(peak - base, 1),
            'hot': '是' if hot else '否', 'hot_limit': HOT_LIMIT,
            'hot_min_now': min(last10) if last10 else '—'}


def verdict(rows, bl):
    """判据是确定的算术，交给代码判，不让模型比大小。模型只负责解释。"""
    if not rows or not bl:
        return '数据不足', '样本不够，先攒数据'
    t = [r[2] for r in rows]
    h = [r[3] for r in rows]
    if max(t[-30:]) == 0 and max(h[-30:]) == 0:
        return '传感器异常', '最近 5 分钟读数为 0℃/0%，数据线接触不良'
    if len(t) >= 90 and len(set(t[-90:])) == 1 and len(set(h[-90:])) == 1:
        return '传感器异常', '温度和湿度同时 15 分钟没有任何变化'
    if bl.get('hot') == '是':
        return '散热异常', '已触及 %d℃ 绝对高温红线' % bl['hot_limit']
    d = bl['d_now']
    lo, hi = bl.get('lo', 1.0), bl.get('hi', 3.0)
    sustained = round(sum(t[-30:]) / len(t[-30:]) - bl['base'], 1) if len(t) >= 30 else d
    if d > hi and sustained > hi:
        return '散热异常', '温升 %.1f℃ 且持续 5 分钟以上不回落' % d
    if d > hi:
        return '负载偏高', '温升 %.1f℃' % d
    if d >= lo:
        return '正常负载', '温升 %.1f℃' % d
    return '空闲平静', '温升 %.1f℃，无持续上升' % d


def events(rows):
    buckets = []
    for r in rows:
        key = r[0][:16]
        if buckets and buckets[-1][0] == key:
            buckets[-1][1].append(r[2])
        else:
            buckets.append([key, [r[2]]])
    mins = [(b[0], sum(b[1]) / len(b[1])) for b in buckets]
    ev = []
    cur = None
    for i in range(1, len(mins)):
        t, v = mins[i]
        pt, pv = mins[i - 1]
        if cur is None:
            if v - pv >= 1:
                cur = {'start': pt, 'base': pv, 'peak': v, 'peak_at': t}
        else:
            if v > cur['peak']:
                cur['peak'], cur['peak_at'] = v, t
            if v - cur['base'] <= 0.5:
                cur['end'] = t
                ev.append(cur)
                cur = None
    if cur:
        cur['end'] = '尚未回落'
        ev.append(cur)
    return ev


def fmt_events(ev):
    if not ev:
        return '未检测到明显升温事件'
    return '\n'.join('%s 开始升温，%s 到顶 %.1f℃（比升温前高 %.1f℃），%s'
                     % (e['start'][11:], e['peak_at'][11:], e['peak'],
                        e['peak'] - e['base'], e['end']) for e in ev)


def recent(rows, minutes):
    if not rows:
        return {}
    cut = (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')
    w = [r for r in rows if r[0] >= cut]
    if len(w) < 3:
        w = rows[-30:]
    t = [r[2] for r in w]
    h = [r[3] for r in w]
    q = max(1, len(t) // 4)
    return {
        'r_window': minutes,
        'r_start': w[0][0][11:16],
        'r_end': w[-1][0][11:16],
        'r_n': len(w),
        'r_last': t[-1],
        'r_min': min(t),
        'r_max': max(t),
        'r_mean': round(sum(t) / len(t), 1),
        'r_spread': max(t) - min(t),
        'r_trend': round(sum(t[-q:]) / q - sum(t[:q]) / q, 1),
        'r_hum': h[-1],
    }


PROMPT = """你是一个设备状态监测助手。传感器固定在笔记本出风口旁 1—2 厘米，测的是设备往外散的热，不是芯片温度，也不是表面温度。DHT11 精度约正负 2℃，单点数值不可信。

关于绝对温度能不能看，取决于基线是否已锁定：
基线已人工标定（零点固定）时，绝对温度和温升等价，两个都可以直接用来判断，绝对值更有参考价值。
基线是自动标定时（由这台设备自己的数据算出，换设备会重算），绝对值只能在当前这份数据内部比较，跨设备跨环境一律只看温升。

【空闲基线】{base}℃，来源：{base_src}。
【温升阈值】按这台设备自己的数据自适应：温升超过 +{hi}℃ 算负载偏高，连续 5 分钟不回落算散热异常；+{lo}℃ 到 +{hi}℃ 算正常负载；低于 +{lo}℃ 算空闲平静。
【绝对高温红线】出风口旁温度持续 5 分钟以上不低于 {hot_limit}℃ 就算异常发热，这一条不看温升。当前最近 10 分钟里的最低读数是 {hot_min_now}℃，是否已触线：{hot}。

【当前时段】最近 {r_window} 分钟：{r_start} 到 {r_end}，共 {r_n} 条
最新温度 {r_last}℃，比基线高 {d_now}℃
这段时间平均 {r_mean}℃，最高 {r_max}℃，最低 {r_min}℃，内部只变动了 {r_spread}℃，前后段相差 {r_trend}℃
最新湿度 {r_hum}%

【本段历史】{start} 到 {end}，共 {n} 条，温度 {temp_min} 到 {temp_max}℃，峰值比基线高 {d_peak}℃。只用来对比，不要当成当前状态。

【程序检测出的升温事件】
{events}

【最近一小时抽样，每分钟一个点，格式 时间 温度 湿度】
{series}

请判断这台设备现在的状态。

【程序按判据算出的初判】状态：{v_state}；理由：{v_why}

按下面三段回答，每段不超过两句话，不要用标题、列表和加粗：
状态：必须与上面的初判完全一致，不许自己重算阈值、不许改判
依据：同时报出当前绝对温度和相对基线的温升，并说明是否触及绝对高温红线；可以补充初判没提到的证据
建议：一句可执行的话"""


def call_ai(rows):
    cfg = json.load(open(CFG, encoding='utf-8'))
    key = open(os.path.join(ROOT, cfg['key_file']), encoding='utf-8').read().strip()
    bl = baseline(rows)
    v_state, v_why = verdict(rows, bl)
    prompt = PROMPT.format(series='\n'.join('%s %d %d' % (r[0][11:], r[2], r[3]) for r in rows[-360::6]),
                           events=fmt_events(events(rows)), v_state=v_state, v_why=v_why,
                           **stats(rows), **recent(rows, RECENT_MIN), **bl)
    body = json.dumps({
        'model': cfg['model'],
        'messages': [{'role': 'user', 'content': prompt}],
        'temperature': 0.2,
    }).encode('utf-8')
    req = urllib.request.Request(
        cfg['base_url'].rstrip('/') + '/chat/completions',
        data=body,
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key},
    )
    last_err = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                d = json.loads(r.read())
            return d['choices'][0]['message']['content'].strip()
        except Exception as e:
            last_err = e
            time.sleep(3)
    raise last_err


ALERT_STATES = ('散热异常', '传感器异常')
ALERT_COOLDOWN = 30 * 60  # 同一状态 30 分钟内不重复弹


def alert(title, text):
    """本机弹窗＋提示音，只用 Windows 自带的东西，不装第三方库。弹窗 20 秒没人点会自己关。"""
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
    except Exception:
        pass
    try:
        import ctypes
        u = ctypes.windll.user32
        flags = 0x30 | 0x40000 | 0x10000
        if hasattr(u, 'MessageBoxTimeoutW'):
            u.MessageBoxTimeoutW(0, text, title, flags, 0, 20000)
        else:
            u.MessageBoxW(0, text, title, flags)
    except Exception:
        pass


def watch(interval=30):
    """后台循环，每 30 秒自己算一次判据：没人开着页面也会弹窗提醒。"""
    last_state, last_at = None, 0.0
    while True:
        try:
            rows = read_rows()
            bl = baseline(rows)
            state, why = verdict(rows, bl)
            if state in ALERT_STATES:
                now = time.time()
                if state != last_state or now - last_at >= ALERT_COOLDOWN:
                    text = '程序判据：%s\n%s\n最新 %d℃，基线 %s℃，%s' % (
                        state, why, rows[-1][2], bl['base'], rows[-1][0])
                    threading.Thread(target=alert, args=('设备状态监测立牌', text), daemon=True).start()
                    last_at, last_state = now, state
            else:
                last_state = None
        except Exception:
            pass
        time.sleep(interval)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, ctype, body):
        b = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith('/api/data'):
            rows = read_rows()
            total = sum(1 for _ in open(CSV, encoding='utf-8')) - 1
            bl = baseline(rows)
            v_state, v_why = verdict(rows, bl)
            self._send(200, 'application/json; charset=utf-8',
                       json.dumps({'rows': rows, 'stats': stats(rows), 'base': bl,
                                   'verdict': {'state': v_state, 'why': v_why},
                                   'valid_from': valid_from(), 'total': total}, ensure_ascii=False))
            return
        if self.path.startswith('/api/ai'):
            now = time.time()
            if now - _ai['at'] < AI_TTL and (_ai['text'] or _ai['err']):
                out = {'text': _ai['text'], 'err': _ai['err']}
            else:
                try:
                    _ai['text'] = call_ai(read_rows())
                    _ai['err'] = ''
                except Exception as e:
                    _ai['text'] = ''
                    _ai['err'] = 'AI 调用失败：%s' % e
                _ai['at'] = now
                out = {'text': _ai['text'], 'err': _ai['err']}
            self._send(200, 'application/json; charset=utf-8',
                       json.dumps(out, ensure_ascii=False))
            return
        self._send(200, 'text/html; charset=utf-8', open(HTML, encoding='utf-8').read())

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    threading.Thread(target=watch, daemon=True).start()
    print('dashboard: http://127.0.0.1:8000')
    HTTPServer(('127.0.0.1', 8000), Handler).serve_forever()
