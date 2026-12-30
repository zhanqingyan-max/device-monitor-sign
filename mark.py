import os
import sys
from datetime import datetime

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'valid_from.txt')

if len(sys.argv) > 1:
    stamp = sys.argv[1]
else:
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

datetime.strptime(stamp, '%Y-%m-%d %H:%M:%S')

with open(OUT, 'w', encoding='utf-8') as f:
    f.write(stamp)

print('有效起点已设为', stamp)
print('这之前的采样不进曲线、不进基线、不给模型。原始文件不删。')
