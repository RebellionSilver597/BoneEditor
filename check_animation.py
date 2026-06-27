#!/usr/bin/env python3.11
"""检查 HKX 文件包含哪些动画"""
import logging, json, sys
logging.disable(logging.CRITICAL)

from soulstruct.havok import HKX

path = sys.argv[1] if len(sys.argv) > 1 else '../skeleton.hkx'
hkx = HKX.from_path(path)
root = hkx.root

def explore(obj, indent=0, max_depth=4):
    if indent > max_depth:
        print(' ' * indent + '...')
        return
    prefix = ' ' * indent
    typename = type(obj).__name__
    if hasattr(obj, '__class__'):
        typename = obj.__class__.__name__
    if isinstance(obj, (str, int, float, bool)):
        print(f'{prefix}{typename}: {obj}')
    elif isinstance(obj, (list, tuple)):
        print(f'{prefix}{typename}[{len(obj)}]')
        for i, item in enumerate(obj[:3]):
            print(f'{prefix}  [{i}]:')
            explore(item, indent + 4, max_depth)
        if len(obj) > 3:
            print(f'{prefix}  ...({len(obj)-3} more)')
    elif isinstance(obj, dict):
        print(f'{prefix}dict({len(obj)})')
        for k, v in list(obj.items())[:5]:
            print(f'{prefix}  {k}:')
            explore(v, indent + 4, max_depth)
    else:
        # 对象的属性
        attrs = [a for a in dir(obj) if not a.startswith('_')]
        print(f'{prefix}{typename}: {attrs[:10]}...')
        for a in attrs[:5]:
            try:
                v = getattr(obj, a)
                print(f'{prefix}  .{a}: ', end='')
                if isinstance(v, (str, int, float, bool)):
                    print(v)
                elif isinstance(v, (list, tuple)):
                    print(f'[{len(v)}]')
                else:
                    print(type(v).__name__)
            except:
                print(f'{prefix}  .{a}: <error>')

print(f'=== root ({type(root).__name__}) ===')
explore(root, 0, 3)
