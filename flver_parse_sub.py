#!/usr/bin/env python3
"""
flver_parse_sub.py — DCX decompression, FLVER bone extraction, ANIBND unpacking.
Called as a Python 3.11+ subprocess from the editor (Python 3.9).
Outputs JSON to stdout.

Usage:
  python3.11 flver_parse_sub.py <file.flver>                    # extract FLVER bones
  python3.11 flver_parse_sub.py <file.dcx>                      # decompress DCX → find FLVER → bones
  python3.11 flver_parse_sub.py --anibnd <file.anibnd>          # list ANIBND entries
  python3.11 flver_parse_sub.py --anibnd <file.anibnd> --extract-skel [out_path]  # extract skeleton.hkx
  python3.11 flver_parse_sub.py --anibnd <file.anibnd> --extract-anim <name> [out_path]  # extract named HKX
"""
import json, os, sys, io, re

def _bone_to_json(b, bone_index_map):
    """Convert FLVERBone to JSON dict matching BoneEditor format."""
    from soulstruct.flver.core import FLVERBone
    parent_idx = bone_index_map.get(b.parent_bone.name, -1) if b.parent_bone else -1
    child_idx = bone_index_map.get(b.child_bone.name, -1) if b.child_bone else -1
    nxt_idx = bone_index_map.get(b.next_sibling_bone.name, -1) if b.next_sibling_bone else -1
    prv_idx = bone_index_map.get(b.previous_sibling_bone.name, -1) if b.previous_sibling_bone else -1

    # EulerRad: .x, .y, .z in radians
    rx = float(getattr(b.rotate, 'x', 0.0))
    ry = float(getattr(b.rotate, 'y', 0.0))
    rz = float(getattr(b.rotate, 'z', 0.0))

    bbmin = getattr(b, 'bounding_box_min', None)
    bbmax = getattr(b, 'bounding_box_max', None)

    return {
        "Name": b.name,
        "ParentIndex": parent_idx,
        "ChildIndex": child_idx,
        "NextSiblingIndex": nxt_idx,
        "PreviousSiblingIndex": prv_idx,
        "Translation": {
            "X": float(b.translate.x), "Y": float(b.translate.y), "Z": float(b.translate.z)
        },
        "Rotation": {"X": rx, "Y": ry, "Z": rz},
        "Scale": {
            "X": float(b.scale.x), "Y": float(b.scale.y), "Z": float(b.scale.z)
        },
        "BoundingBoxMin": {
            "X": float(bbmin.x) if bbmin else 0.0,
            "Y": float(bbmin.y) if bbmin else 0.0,
            "Z": float(bbmin.z) if bbmin else 0.0,
        },
        "BoundingBoxMax": {
            "X": float(bbmax.x) if bbmax else 0.0,
            "Y": float(bbmax.y) if bbmax else 0.0,
            "Z": float(bbmax.z) if bbmax else 0.0,
        },
        "Unk3C": getattr(b, 'unk3c', 0) if hasattr(b, 'unk3c') else 0,
    }


def extract_flver_bones(filepath):
    """Extract bones from a FLVER file (raw or inside DCX)."""
    import soulstruct.flver, soulstruct.dcx

    data = None
    dcx_type = None

    ext = os.path.splitext(filepath)[1].lower()
    if ext == '.dcx':
        data, dcx_type = soulstruct.dcx.decompress(filepath)
    else:
        with open(filepath, 'rb') as f:
            data = f.read()

    # Try FLVER first. If that fails, try Binder (partsbnd)
    flver = None
    try:
        flver = soulstruct.flver.FLVER.from_bytes(data)
    except Exception:
        # Try Binder (partsbnd.dcx contains BND with FLVER entries)
        try:
            import soulstruct.containers
            binder = soulstruct.containers.Binder.from_bytes(data)
            # Find first FLVER entry
            for entry in binder.entries:
                if entry.name.lower().endswith('.flver'):
                    flver = soulstruct.flver.FLVER.from_bytes(entry.get_uncompressed_data())
                    break
            if flver is None:
                raise ValueError(f"No FLVER entry found in BND ({len(binder.entries)} entries)")
        except ImportError:
            raise

    if flver is None:
        raise ValueError("Could not parse FLVER from file")

    # Rebuild child/sibling links that aren't populated after reading
    flver.set_bone_children_siblings()
    bone_idx = {b.name: i for i, b in enumerate(flver.bones)}
    bones = [_bone_to_json(b, bone_idx) for b in flver.bones]

    result = {"bones": bones, "num_bones": len(bones)}
    if dcx_type:
        result["dcx_type"] = str(dcx_type)
    result["file_type"] = "flver"

    # Also include mesh summary for reference
    result["num_meshes"] = len(flver.meshes)

    return result


def list_anibnd(filepath):
    """List entries in an ANIBND file."""
    import soulstruct.containers
    binder = soulstruct.containers.Binder.from_path(filepath)
    entries = []
    for e in binder.entries:
        entries.append({
            "name": e.name,
            "stem": os.path.splitext(os.path.basename(e.name))[0],
            "size": e.data_size,
        })
    return {"entries": entries, "num_entries": len(entries)}


def extract_anibnd_entry(filepath, entry_name, output_path=None):
    """Extract a named entry from ANIBND."""
    import soulstruct.containers
    binder = soulstruct.containers.Binder.from_path(filepath)
    for e in binder.entries:
        basename = os.path.basename(e.name)
        if e.name == entry_name or basename == entry_name or basename == os.path.basename(entry_name):
            data = e.get_uncompressed_data()
            if output_path:
                os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
                with open(output_path, 'wb') as f:
                    f.write(data)
                return {"extracted": True, "path": output_path, "size": len(data)}
            # Return hex-encoded
            return {"extracted": True, "size": len(data), "hex": data.hex()[:100] + "..." if len(data) > 50 else data.hex()}
    raise ValueError(f"Entry '{entry_name}' not found in ANIBND")


# === Main ===
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='FLVER/DCX/ANIBND extractor')
    parser.add_argument('filepath', nargs='?', help='Input file (.flver, .dcx, or .anibnd)')
    parser.add_argument('--anibnd', action='store_true', help='Treat input as ANIBND')
    parser.add_argument('--extract-skel', nargs='?', const=True, help='Extract skeleton.hkx from ANIBND')
    parser.add_argument('--extract-anim', type=str, help='Extract named animation from ANIBND')
    parser.add_argument('--out', type=str, help='Output file path (for --extract-*)')

    args = parser.parse_args()

    try:
        if not args.filepath:
            parser.print_help()
            sys.exit(1)

        if args.anibnd:
            if args.extract_skel:
                # Find skeleton.hkx
                import soulstruct.containers
                binder = soulstruct.containers.Binder.from_path(args.filepath)
                skel_entry = None
                for e in binder.entries:
                    if e.name.endswith('skeleton.hkx') or os.path.basename(e.name) == 'skeleton.hkx':
                        skel_entry = e
                        break
                if not skel_entry:
                    raise ValueError("No skeleton.hkx found in ANIBND")
                result = extract_anibnd_entry(args.filepath, skel_entry.name, args.out)
                result["entry_name"] = skel_entry.name
                print(json.dumps(result))
            elif args.extract_anim:
                result = extract_anibnd_entry(args.filepath, args.extract_anim, args.out)
                print(json.dumps(result))
            else:
                # List entries
                result = list_anibnd(args.filepath)
                print(json.dumps(result))
        else:
            # FLVER bone extraction
            result = extract_flver_bones(args.filepath)
            print(json.dumps(result))

    except Exception as e:
        print(json.dumps({"error": str(e), "type": type(e).__name__}), file=sys.stderr)
        sys.exit(1)
