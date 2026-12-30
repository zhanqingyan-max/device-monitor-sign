import ctypes
import os
import sys
import threading
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import server

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
VK_P = 0x50
WM_HOTKEY = 0x0312
_busy = threading.Lock()


def fire():
    """按现在这份数据现算一次判据，判成要提醒的状态就调 server 自己的 alert 弹一次。"""
    if not _busy.acquire(blocking=False):
        return
    try:
        rows = server.read_rows()
        bl = server.baseline(rows)
        state, why = server.verdict(rows, bl)
        if state not in server.ALERT_STATES:
            print('当前判据是 %s，不弹' % state)
            return
        text = '程序判据：%s\n%s\n最新 %d℃，基线 %s℃，%s' % (
            state, why, rows[-1][2], bl['base'], rows[-1][0])
        server.alert('设备状态监测立牌', text)
    finally:
        _busy.release()


def main():
    if '--now' in sys.argv:
        fire()
        return 0
    u = ctypes.windll.user32
    u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    u.RegisterHotKey.restype = wintypes.BOOL
    u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    u.GetMessageW.restype = ctypes.c_int
    if not u.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT, VK_P):
        if sys.stdout:
            print('热键注册失败：Ctrl+Alt+P 被别的程序占用')
        return 1
    if sys.stdout:
        print('已在后台等待：按 Ctrl+Alt+P 就弹一次')
        sys.stdout.flush()
    msg = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == WM_HOTKEY:
            threading.Thread(target=fire, daemon=True).start()
    return 0


if __name__ == '__main__':
    sys.exit(main())
