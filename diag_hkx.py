#!/usr/bin/env python3
"""Diagnostic: compare HKX (with/without CoB) vs FLVER world positions"""
import json, numpy as np, subprocess, sys

def quat_to_matrix(qx, qy, qz, qw):
    n = np.sqrt(qx*qx + qy*qy + qz*qz + qw*qw)
    if n < 1e-10: return np.eye(3)
    qx, qy, qz, qw = qx/n, qy/n, qz/n, qw/n
    return np.array([
        [1-2*(qy*qy+qz*qz), 2*(qx*qy-qz*qw), 2*(qx*qz+qy*qw)],
        [2*(qx*qy+qz*qw), 1-2*(qx*qx+qz*qz), 2*(qy*qz-qx*qw)],
        [2*(qx*qz-qy*qw), 2*(qy*qz+qx*qw), 1-2*(qx*qx+qy*qy)]
    ])

BONE_CoB = np.array([[0,1,0],[1,0,0],[0,0,-1]], dtype=float)
NO_COB = np.eye(3)

def xform(pos, quat, C):
    pf = C @ np.array(pos, dtype=float)
    qx, qy, qz, qw = quat
    R = quat_to_matrix(qx, qy, qz, qw)
    return pf  # just position for now

def get_world_pos(bones, idx, use_cob=True):
    C = BONE_CoB if use_cob else NO_COB
    b = bones[idx]
    pos = xform(b['position'][:3], b['rotation'], C)
    p = b['parent_index']
    while p >= 0:
        pb = bones[p]
        pos += xform(pb['position'][:3], pb['rotation'], C)
        p = pb['parent_index']
    return pos

def flver_world(bones, idx):
    b = bones[idx]
    pos = np.array(b['Translation'])
    p = b.get('ParentIndex', -1)
    if p is None: p = -1
    while p >= 0:
        pos += np.array(bones[p]['Translation'])
        p = bones[p].get('ParentIndex', -1)
        if p is None: p = -1
    return pos

# Load HKX
result = subprocess.run(['/usr/local/bin/python3.11', 'hkx_parse_sub.py', '../skeleton.hkx'],
                         capture_output=True, text=True)
lines = result.stdout.strip().split('\n')
json_str = '\n'.join(l for l in lines if l.startswith('{'))
hkx_data = json.loads(json_str)
hkx_bones = hkx_data['bones']

# Load FLVER
with open('../bones003.json') as f:
    flver_bones = json.load(f)
flver_map = {b['Name']: i for i, b in enumerate(flver_bones)}

# Test both
for label, use_cob in [('无转换(原始HKX)', False), ('CoB转换后', True)]:
    print(f'\n===== {label} =====')
    diffs = []
    for hi, hb in enumerate(hkx_bones):
        name = hb['name']
        if name not in flver_map: continue
        fi = flver_map[name]
        hk_w = get_world_pos(hkx_bones, hi, use_cob)
        fl_w = flver_world(flver_bones, fi)
        d = float(np.linalg.norm(hk_w - fl_w))
        diffs.append((name, hk_w, fl_w, d))
    
    diffs.sort(key=lambda x: -x[3])
    print(f'匹配骨骼: {len(diffs)}')
    print(f'平均差异: {np.mean([d[-1] for d in diffs]):.3f}')
    print(f'最大差异: {diffs[0][-1]:.3f} ({diffs[0][0]})')
    print(f'最小差异: {diffs[-1][-1]:.3f} ({diffs[-1][0]})')
    print()
    for name, hk, fl, d in diffs[:5]:
        print(f'{name:30s} HKX=({hk[0]:8.3f},{hk[1]:8.3f},{hk[2]:8.3f})  FLVER=({fl[0]:8.3f},{fl[1]:8.3f},{fl[2]:8.3f})  Δ={d:.3f}')
    if len(diffs) > 5:
        print('...')
        for name, hk, fl, d in diffs[-3:]:
            print(f'{name:30s} HKX=({hk[0]:8.3f},{hk[1]:8.3f},{hk[2]:8.3f})  FLVER=({fl[0]:8.3f},{fl[1]:8.3f},{fl[2]:8.3f})  Δ={d:.3f}')
