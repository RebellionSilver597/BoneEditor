"""
Blender FLVER Loader — load FLVER model as Blender armature via Blender MCP.

Usage (via MCP execute_code):
    # Load a FLVER
    bl_info = {"load_flver": "/path/to/model.flver"}
    
    # Export bones to JSON (BoneEditor format)
    bl_info = {"export_bones": "/path/to/output.json"}
"""

import bpy
import mathutils
import json
import os
import sys


def load_flver(filepath):
    """Load FLVER file and create Blender armature with bone hierarchy."""
    import soulstruct.flver
    
    print(f"[FLVER] Loading: {filepath}")
    flver = soulstruct.flver.FLVER.from_path(filepath)
    flver.set_bone_children_siblings()
    
    # Build name→index map
    bone_idx = {b.name: i for i, b in enumerate(flver.bones)}
    num_bones = len(flver.bones)
    
    # Create armature
    arm_data = bpy.data.armatures.new(name=f"FLVER_{os.path.basename(filepath)}")
    arm_obj = bpy.data.objects.new(name=arm_data.name, object_data=arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    
    # Create edit bones with correct head/tail positions
    edit_bones = {}
    for i, b in enumerate(flver.bones):
        eb = arm_data.edit_bones.new(name=b.name)
        edit_bones[i] = eb
        
        if b.parent_bone and b.parent_bone.name in bone_idx:
            pi = bone_idx[b.parent_bone.name]
            eb.parent = edit_bones[pi]
            eb.head = eb.parent.tail
        else:
            eb.head = (0, 0, 0)
        
        # Scale for bone visualization
        bone_length = 0.3
        if i > 0:  # non-root bones
            from math import sqrt
            tx, ty, tz = float(b.translate.x), float(b.translate.y), float(b.translate.z)
            bone_length = max(sqrt(tx*tx + ty*ty + tz*tz), 0.05)
        
        eb.tail = (
            eb.head[0] + bone_length,
            eb.head[1],
            eb.head[2] + bone_length * 0.1,
        )
        
        # Store FLVER bone data as custom properties
        eb["flver_translate_x"] = float(b.translate.x)
        eb["flver_translate_y"] = float(b.translate.y)
        eb["flver_translate_z"] = float(b.translate.z)
        eb["flver_rotate_x"] = float(b.rotate.x)
        eb["flver_rotate_y"] = float(b.rotate.y)
        eb["flver_rotate_z"] = float(b.rotate.z)
        eb["flver_scale_x"] = float(b.scale.x)
        eb["flver_scale_y"] = float(b.scale.y)
        eb["flver_scale_z"] = float(b.scale.z)
    
    # Store bone indices on armature
    arm_data["flver_file"] = filepath
    arm_data["flver_num_bones"] = num_bones
    
    bpy.ops.object.mode_set(mode='OBJECT')
    
    print(f"[FLVER] Loaded {num_bones} bones into armature '{arm_data.name}'")
    return {"num_bones": num_bones, "armature": arm_data.name}


def export_bones_json(filepath):
    """Export current armature bones to BoneEditor JSON format."""
    arm_obj = None
    for obj in bpy.data.objects:
        if obj.type == 'ARMATURE':
            arm_obj = obj
            break
    
    if not arm_obj:
        return {"error": "No armature found in scene"}
    
    arm_data = arm_obj.data
    
    # Build bone name→index map from edit bones
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    
    name_to_idx = {}
    bone_list = []
    for i, eb in enumerate(arm_data.edit_bones):
        name_to_idx[eb.name] = i
        pi = name_to_idx.get(eb.parent.name, -1) if eb.parent else -1
        
        # Try to read FLVER custom props, fall back to defaults
        translate = (
            eb.get("flver_translate_x", 0.0),
            eb.get("flver_translate_y", 0.0),
            eb.get("flver_translate_z", 0.0),
        )
        rotate = (
            eb.get("flver_rotate_x", 0.0),
            eb.get("flver_rotate_y", 0.0),
            eb.get("flver_rotate_z", 0.0),
        )
        scale = (
            eb.get("flver_scale_x", 1.0),
            eb.get("flver_scale_y", 1.0),
            eb.get("flver_scale_z", 1.0),
        )
        
        bone_list.append({
            "Name": eb.name,
            "ParentIndex": pi,
            "ChildIndex": -1,
            "NextSiblingIndex": -1,
            "PreviousSiblingIndex": -1,
            "Translation": {"X": translate[0], "Y": translate[1], "Z": translate[2]},
            "Rotation": {"X": rotate[0], "Y": rotate[1], "Z": rotate[2]},
            "Scale": {"X": scale[0], "Y": scale[1], "Z": scale[2]},
            "BoundingBoxMin": {"X": 0, "Y": 0, "Z": 0},
            "BoundingBoxMax": {"X": 0, "Y": 0, "Z": 0},
            "Unk3C": 0,
        })
    
    bpy.ops.object.mode_set(mode='OBJECT')
    
    with open(filepath, 'w') as f:
        json.dump(bone_list, f, indent=2)
    
    print(f"[FLVER] Exported {len(bone_list)} bones to {filepath}")
    return {"num_bones": len(bone_list), "path": filepath}


# === Dispatch from MCP ===
_params = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}

if "load_flver" in _params or "file" in _params:
    path = _params.get("load_flver") or _params.get("file")
    result = load_flver(path)
    print(json.dumps(result))

elif "export_bones" in _params or "export" in _params:
    path = _params.get("export_bones") or _params.get("export")
    result = export_bones_json(path)
    print(json.dumps(result))
