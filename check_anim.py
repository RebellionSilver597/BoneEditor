#!/usr/bin/env python3.11
"""检查 Xi Gundam 动画文件"""
import logging
logging.disable(logging.CRITICAL)
from soulstruct_havok import HKX

path = "../Xi Gundam/bd_m_8050-partsbnd-dcx/BD_M_8050-anibnd/hkx_compendium/a000_000000.hkx"
hkx = HKX.from_path(path)
c = hkx.root

for v in c.namedVariants:
    obj = v.variant
    print(f"Variant: {type(obj).__name__}")
    if hasattr(obj, "skeletons"):
        print(f"  skeletons: {len(obj.skeletons)}")
    if hasattr(obj, "animations") and obj.animations:
        anim = obj.animations[0]
        print(f"  animation: {type(anim).__name__}")
        print(f"  duration: {anim.duration}s")
        print(f"  tracks: {anim.numberOfTransformTracks}")
        print(f"  frames: {anim.numFrames}")
        print(f"  blocks: {anim.numBlocks}")
        print(f"  maxFramesPerBlock: {anim.maxFramesPerBlock}")
        data_len = len(anim.data) if hasattr(anim.data, '__len__') else 0
        print(f"  data size: {data_len} bytes")
    if hasattr(obj, "bindings") and obj.bindings:
        b = obj.bindings[0]
        print(f"  binding tracks: {len(b.transformTrackToBoneIndices)}")
        print(f"  first 10: {b.transformTrackToBoneIndices[:10]}")
    break

# 也看看有没有 skeleton
if hasattr(obj, "skeletons") and obj.skeletons:
    skel = obj.skeletons[0]
    print(f"\nSkeleton bones: {len(skel.bones)}")
    for i, (bone, pi) in enumerate(zip(skel.bones, skel.parentIndices)):
        print(f"  [{i}] {bone.name} parent={pi}")
        if i >= 5: break
