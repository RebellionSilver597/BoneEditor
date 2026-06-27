#!/usr/bin/env python3.11
"""Parse HKX skeleton + animation, output JSON"""
import sys, json, math, os, logging
logging.disable(logging.CRITICAL)

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
for pkg in ['constrata', 'soulstruct_base', 'soulstruct_havok']:
    p = os.path.join(_SCRIPT_DIR, pkg)
    if p not in sys.path: sys.path.insert(0, p)

from soulstruct_havok import HKX
from anim_spline import decompress_animation

def main():
    if len(sys.argv) < 2:
        print("Usage: hkx_parse_sub.py <hkx_file> [--anim]", file=sys.stderr)
        sys.exit(1)
    
    filepath = sys.argv[1]
    extract_anim = '--anim' in sys.argv
    
    hkx = HKX.from_path(filepath)
    container = hkx.root
    
    # Find skeleton
    skeleton = None
    for variant in container.namedVariants:
        obj = variant.variant
        if hasattr(obj, 'skeletons') and obj.skeletons:
            skeleton = obj.skeletons[0]
            break
        if hasattr(obj, 'parentIndices'):
            skeleton = obj
    
    bones = []
    if skeleton:
        for i, (hk_bone, pi) in enumerate(zip(skeleton.bones, skeleton.parentIndices)):
            ref_pose = skeleton.referencePose[i]
            bones.append({
                'name': hk_bone.name,
                'parent_index': pi,
                'position': [float(ref_pose.translation.x), float(ref_pose.translation.y), float(ref_pose.translation.z)],
                'rotation': [float(ref_pose.rotation.x), float(ref_pose.rotation.y), float(ref_pose.rotation.z), float(ref_pose.rotation.w)],
                'scale': [float(ref_pose.scale.x), float(ref_pose.scale.y), float(ref_pose.scale.z)],
            })
    
    result = {'bones': bones, 'num_bones': len(bones)}
    
    # Extract animation if requested
    if extract_anim:
        for variant in container.namedVariants:
            obj = variant.variant
            if hasattr(obj, 'animations') and obj.animations:
                anim = obj.animations[0]
                data_bytes = bytes(anim.data)
                frames = decompress_animation(
                    data_bytes, anim.numberOfTransformTracks,
                    anim.numBlocks, anim.numFrames, anim.maxFramesPerBlock)
                
                # Get binding (track→bone index mapping)
                track_to_bone = None
                if hasattr(obj, 'bindings') and obj.bindings:
                    binding = obj.bindings[0]
                    if hasattr(binding, 'transformTrackToBoneIndices'):
                        track_to_bone = list(binding.transformTrackToBoneIndices)
                
                result['animation'] = {
                    'duration': float(anim.duration),
                    'num_frames': anim.numFrames,
                    'num_tracks': anim.numberOfTransformTracks,
                    'track_to_bone': track_to_bone,
                    'frames': frames,
                }
                break
    
    print(json.dumps(result))

if __name__ == '__main__':
    main()
