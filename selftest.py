import json
import multiprocessing as mp
import sys
import time
import urllib.request

BOARD = 'http://192.168.70.18/'


def burn(stop):
    while time.time() < stop:
        sum(i * i for i in range(20000))


def sample(secs):
    out = []
    seen = set()
    t_end = time.time() + secs
    while time.time() < t_end:
        try:
            d = json.load(urllib.request.urlopen(BOARD, timeout=5))['data']
            for g, at, t, h in d:
                if g not in seen:
                    seen.add(g)
                    out.append((g, t, h))
        except Exception as e:
            print('  取数失败', e)
        time.sleep(10)
    return out


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    warm = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    hot = int(sys.argv[3]) if len(sys.argv) > 3 else 150
    cool = int(sys.argv[4]) if len(sys.argv) > 4 else 90

    print('相位 1　空载观察 %d 秒' % warm)
    base = sample(warm)
    if not base:
        print('板子没响应，先查热点')
        return
    b0 = base[0][1]
    bmax = max(x[1] for x in base)
    print('  空载读数 %s，共 %d 条' % ([x[1] for x in base], len(base)))

    print('相位 2　%d 线程满载 %d 秒' % (n, hot))
    stop = time.time() + hot
    ps = [mp.Process(target=burn, args=(stop,)) for _ in range(n)]
    for p in ps:
        p.start()
    hotrows = sample(hot)
    for p in ps:
        p.join()
    print('  满载读数 %s，共 %d 条' % ([x[1] for x in hotrows], len(hotrows)))

    print('相位 3　停载观察 %d 秒' % cool)
    coolrows = sample(cool)
    print('  停载读数 %s，共 %d 条' % ([x[1] for x in coolrows], len(coolrows)))

    allv = [x[1] for x in base + hotrows + coolrows]
    peak = max(allv)
    rise = peak - bmax
    print('\n结论：空载最高 %d℃，全程峰值 %d℃，上升 %d℃' % (bmax, peak, rise))
    print('湿度轨迹', [x[2] for x in base + hotrows + coolrows])
    if rise >= 3:
        print('判定：这个位置能演示，曲线会明显抬头。')
    elif rise >= 1:
        print('判定：有反应但偏弱，镜头不够好看，建议挪到出风口正前方再试。')
    else:
        print('判定：这个位置测不到设备的热，必须挪传感器。')


if __name__ == '__main__':
    main()
