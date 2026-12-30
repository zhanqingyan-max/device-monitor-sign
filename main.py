import network
import time
import socket
import json
from machine import Pin
from dht import DHT11

# 改成你的 2.4GHz WiFi 名和密码（ESP32-S3 不支持 5GHz）
NETS = [('你的WiFi名', '你的WiFi密码')]
PIN_DHT = 4
INTERVAL = 10
MAXN = 200
EPOCH_2000 = 946684800
LOG = '/log.txt'
BOOT = '/boot.txt'
OFF = '/off.txt'

w = network.WLAN(network.STA_IF)
w.active(True)


def connect():
    if w.isconnected():
        return True
    for ssid, pwd in NETS:
        w.connect(ssid, pwd)
        for _ in range(20):
            if w.isconnected():
                return True
            time.sleep(1)
        w.disconnect()
        time.sleep(1)
    return False


connect()

try:
    with open(BOOT) as f:
        boot = int(f.read().strip())
except Exception:
    boot = 0
boot += 1
with open(BOOT, 'w') as f:
    f.write(str(boot))

sensor = DHT11(Pin(PIN_DHT))
buf = []
pend = []
seq = 0
off = None
try:
    with open(OFF) as f:
        off = int(f.read().strip())
except Exception:
    off = None

s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(socket.getaddrinfo('0.0.0.0', 80)[0][-1])
s.listen(5)
s.settimeout(0.5)
print('boot', boot, 'off', off, 'listening on', w.ifconfig()[0])


def flush():
    if not pend:
        return
    with open(LOG, 'a') as f:
        for r in pend:
            f.write('%d,%d,%d,%d\n' % r)
    pend.clear()


last = 0
retry = 0
while True:
    now = time.time()
    if now - last >= INTERVAL:
        last = now
        try:
            sensor.measure()
            temp = sensor.temperature()
            hum = sensor.humidity()
            seq += 1
            g = boot * 10000 + seq
            at = int(now + EPOCH_2000 + off) if off is not None else 0
            buf.append([g, at, temp, hum])
            pend.append((g, at, temp, hum))
            if len(buf) > MAXN:
                buf.pop(0)
            if len(pend) >= 6:
                flush()
        except Exception:
            pass
        if not w.isconnected() and now - retry >= 600:
            retry = now
            try:
                connect()
            except Exception:
                pass

    try:
        conn, addr = s.accept()
    except OSError:
        continue

    conn.settimeout(3)
    try:
        req = conn.recv(1024).decode()
        path = req.split(' ')[1] if ' ' in req else '/'
        if 't=' in path:
            try:
                t = int(path.split('t=')[1].split('&')[0])
                off = t - (time.time() + EPOCH_2000)
                with open(OFF, 'w') as f:
                    f.write(str(off))
            except Exception:
                pass
        if path.startswith('/log'):
            flush()
            try:
                with open(LOG) as f:
                    body = f.read()
            except Exception:
                body = ''
            conn.send(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n')
            conn.send(body)
        else:
            body = json.dumps({'ip': w.ifconfig()[0], 'n': buf[-1][0] if buf else 0, 'data': buf})
            conn.send(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n')
            conn.send(body)
    except Exception:
        pass
    finally:
        conn.close()
