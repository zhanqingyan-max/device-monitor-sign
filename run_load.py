import multiprocessing as mp
import os
import sys
import time

R = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(R, 'load_log.txt')


def burn(stop_at):
    x = 0
    while time.time() < stop_at:
        x = sum(i * i for i in range(20000))


def main():
    delay = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    dur = int(sys.argv[2]) if len(sys.argv) > 2 else 360
    n = os.cpu_count() or 4
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write('%s 计划：等待 %d 秒后起 %d 线程满载 %d 秒\n' % (
            time.strftime('%H:%M:%S'), delay, n, dur))
    time.sleep(delay)
    stop = time.time() + dur
    ps = [mp.Process(target=burn, args=(stop,)) for _ in range(n)]
    for p in ps:
        p.start()
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write('%s 已起负载，%d 个进程，到 %s 自动停\n' % (
            time.strftime('%H:%M:%S'), n, time.strftime('%H:%M:%S', time.localtime(stop))))
    for p in ps:
        p.join()
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write('%s 负载结束\n' % time.strftime('%H:%M:%S'))


if __name__ == '__main__':
    main()
