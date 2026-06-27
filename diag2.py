#!/usr/bin/env python3
"""对比 HKX 原始世界坐标 vs FLVER 世界坐标"""
import json, numpy as np, subprocess

def get_world(bones, parent_key='parent_index', pos_key='position', use_rot=False):
    """计算所有骨骼的世界坐标（仅累加位置）"""
    n = len(bones)
    world = [np.zeros(3) for _ in range(n)]
    for i, b in enumerate(bones):
        pos = np.array(b[pos_key][:3] if isinstance(b[pos_key], list) else
                       [b[pos_key].get('X',0), b[pos_key].get('Y',0), b[pos_key].get('Z',0)])
        p = b.get(parent_key, -1)
        if p is None: p = -1
        if p >= 0:
            world[i] = world[p] + pos
        else:
            world[i] = pos
    return world

# Load HKX
result = subprocess.run(['/usr/local/bin/python3.11', 'hkx_parse_sub.py', '../skeleton.hkx'],
                         capture_output=True, text=True, cwd='/Users/yangzhiling/Desktop/EXVS/BoneEditor')
lines = result.stdout.strip().split('\n')
json_str = '\n'.join(l for l in lines if l.startswith('{'))
hkx = json.loads(json_str)['bones']

# Load FLVER
with open('/Users/yangzhiling/Desktop/EXVS/bones003.json') as f:
    flv = json.load(f)

hkx_names = {b['name']: i for i, b in enumerate(hkx)}
flv_names = {b['Name']: i for i, b in enumerate(flv)}

hkx_w = get_world(hkx, 'parent_index', 'position')
flv_w = get_world(flv, 'ParentIndex', 'Translation')

print(f'HKX bones: {len(hkx)}, FLVER bones: {len(flv)}')
print(f'Common names: {len(set(hkx_names) & set(flv_names))}')
print()

# 对比
diffs = []
for name in sorted(set(hkx_names) & set(flv_names)):
    hi, fi = hkx_names[name], flv_names[name]
    hw = hkx_w[hi]; fw = flv_w[fi]
    d = float(np.linalg.norm(hw - fw))
    diffs.append((name, hw, fw, d,
                  hkx[hi]['position'][:3], flv[fi]['Translation']))

diffs.sort(key=lambda x: -x[3])
print('===== 差异最大的前10 =====')
for name, hw, fw, d, hp, fp in diffs[:10]:
    print(f'{name:30s}')
    print(f'  HKX世界: ({hw[0]:8.3f},{hw[1]:8.3f},{hw[2]:8.3f})')
    print(f'  FLV世界: ({fw[0]:8.3f},{fw[1]:8.3f},{fw[2]:8.3f})')
    print(f'  HKX局部: ({hp[0]:8.3f},{hp[1]:8.3f},{hp[2]:8.3f})')
    print(f'  FLV局部: ({fp.get("X",0):8.3f},{fp.get("Y",0):8.3f},{fp.get("Z",0):8.3f})')
    print(f'  diff={d:.3f}')
    print()

print('===== 差异最小的前5 =====')
for name, hw, fw, d, hp, fp in diffs[-10:]:
    print(f'{name:30s} diff={d:.3f}')
