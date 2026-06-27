#!/usr/bin/env python3
"""
HKX 导入功能自动化测试
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bone_editor import parse_hkx_skeleton, quat_to_euler_xyz, BoneData
import json
import math

def test_hkx_parser():
    """测试 HKX 文件解析"""
    print("=" * 60)
    print("测试 1: HKX 文件解析")
    print("=" * 60)
    
    hkx_path = "/Users/yangzhiling/Desktop/Xi Gundam/bd_m_8050-partsbnd-dcx/BD_M_8050-anibnd/hkx_compendium/skeleton.hkx"
    
    try:
        hkx_data = parse_hkx_skeleton(hkx_path)
        print(f"✓ 成功解析 {hkx_data['num_bones']} 根骨骼")
        
        # 检查根骨骼
        root = hkx_data['bones'][0]
        print(f"✓ 根骨骼: {root['name']} (parent_index={root['parent_index']})")
        
        # 检查四元数归一化
        for bone in hkx_data['bones']:
            qx, qy, qz, qw = bone['rotation']
            mag = math.sqrt(qx*qx + qy*qy + qz*qz + qw*qw)
            if abs(mag - 1.0) > 0.01:
                print(f"✗ {bone['name']}: 四元数模长异常 {mag:.6f}")
                return False
        
        print(f"✓ 所有骨骼四元数归一化检查通过")
        
        # 显示前 5 个骨骼的数据
        print("\n前 5 根骨骼数据:")
        for i, bone in enumerate(hkx_data['bones'][:5]):
            print(f"  [{i}] {bone['name']}")
            print(f"      父级: {bone['parent_index']}")
            print(f"      位置: ({bone['position'][0]:.3f}, {bone['position'][1]:.3f}, {bone['position'][2]:.3f})")
            qx, qy, qz, qw = bone['rotation']
            rx, ry, rz = quat_to_euler_xyz(qx, qy, qz, qw)
            print(f"      旋转 (四元数): ({qx:.4f}, {qy:.4f}, {qz:.4f}, {qw:.4f})")
            print(f"      旋转 (欧拉角): ({math.degrees(rx):.1f}°, {math.degrees(ry):.1f}°, {math.degrees(rz):.1f}°)")
        
        return True, hkx_data
        
    except Exception as e:
        print(f"✗ 解析失败: {e}")
        import traceback
        traceback.print_exc()
        return False, None


def test_quat_conversion():
    """测试四元数转换"""
    print("\n" + "=" * 60)
    print("测试 2: 四元数 → 欧拉角转换")
    print("=" * 60)
    
    # 测试用例
    test_cases = [
        # (qx, qy, qz, qw, expected_rx, expected_ry, expected_rz)
        (0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0),  # 无旋转
        (0.0, 0.7071, 0.0, 0.7071, 0.0, 90.0, 0.0),  # Y轴90度
        (0.7071, 0.0, 0.0, 0.7071, 90.0, 0.0, 0.0),  # X轴90度
    ]
    
    for qx, qy, qz, qw, exp_rx, exp_ry, exp_rz in test_cases:
        rx, ry, rz = quat_to_euler_xyz(qx, qy, qz, qw)
        rx_deg = math.degrees(rx)
        ry_deg = math.degrees(ry)
        rz_deg = math.degrees(rz)
        
        # 允许 0.1 度误差
        if (abs(rx_deg - exp_rx) < 0.1 and 
            abs(ry_deg - exp_ry) < 0.1 and 
            abs(rz_deg - exp_rz) < 0.1):
            print(f"✓ ({qx:.4f}, {qy:.4f}, {qz:.4f}, {qw:.4f}) → ({rx_deg:.1f}°, {ry_deg:.1f}°, {rz_deg:.1f}°)")
        else:
            print(f"✗ ({qx:.4f}, {qy:.4f}, {qz:.4f}, {qw:.4f})")
            print(f"  期望: ({exp_rx:.1f}°, {exp_ry:.1f}°, {exp_rz:.1f}°)")
            print(f"  实际: ({rx_deg:.1f}°, {ry_deg:.1f}°, {rz_deg:.1f}°)")
            return False
    
    return True


def test_bone_matching():
    """测试骨骼匹配逻辑"""
    print("\n" + "=" * 60)
    print("测试 3: FLVER ↔ HKX 骨骼匹配")
    print("=" * 60)
    
    # 读取 FLVER 骨骼
    flver_path = "/Users/yangzhiling/Desktop/Xi Gundam/bd_m_8050-partsbnd-dcx/bone.json"
    hkx_path = "/Users/yangzhiling/Desktop/Xi Gundam/bd_m_8050-partsbnd-dcx/BD_M_8050-anibnd/hkx_compendium/skeleton.hkx"
    
    try:
        with open(flver_path, 'r') as f:
            flver_bones = json.load(f)
        
        hkx_data = parse_hkx_skeleton(hkx_path)
        hkx_bones = hkx_data['bones']
        
        # 建立名称索引
        flver_name_to_idx = {b['Name']: i for i, b in enumerate(flver_bones)}
        hkx_name_to_idx = {b['name']: i for i, b in enumerate(hkx_bones)}
        
        # 分类
        matched = []
        hkx_only = []
        flver_only = []
        
        for i, fb in enumerate(flver_bones):
            if fb['Name'] in hkx_name_to_idx:
                matched.append((i, hkx_name_to_idx[fb['Name']], fb['Name']))
            else:
                flver_only.append((i, fb['Name']))
        
        for i, hb in enumerate(hkx_bones):
            if hb['name'] not in flver_name_to_idx:
                hkx_only.append((i, hb['name']))
        
        print(f"FLVER 骨骼数: {len(flver_bones)}")
        print(f"HKX 骨骼数: {len(hkx_bones)}")
        print(f"匹配骨骼: {len(matched)}")
        print(f"HKX 独有: {len(hkx_only)}")
        print(f"FLVER 独有: {len(flver_only)}")
        
        # 显示一些匹配示例
        print("\n匹配示例 (前 5 个):")
        for fi, hi, name in matched[:5]:
            fb = flver_bones[fi]
            hb = hkx_bones[hi]
            ft = fb['Translation']
            print(f"  {name}:")
            print(f"    FLVER T: ({ft['X']:.3f}, {ft['Y']:.3f}, {ft['Z']:.3f})")
            print(f"    HKX   T: ({hb['position'][0]:.3f}, {hb['position'][1]:.3f}, {hb['position'][2]:.3f})")
        
        # 显示一些差异示例
        print("\n差异较大的匹配 (位移差 > 1.0):")
        large_diff_count = 0
        for fi, hi, name in matched:
            fb = flver_bones[fi]
            hb = hkx_bones[hi]
            ft = fb['Translation']
            dx = abs(ft['X'] - hb['position'][0])
            dy = abs(ft['Y'] - hb['position'][1])
            dz = abs(ft['Z'] - hb['position'][2])
            diff = math.sqrt(dx*dx + dy*dy + dz*dz)
            if diff > 1.0 and large_diff_count < 5:
                print(f"  {name}: 差异 {diff:.3f}")
                large_diff_count += 1
        
        if large_diff_count == 0:
            print("  (无)")
        
        return True
        
    except Exception as e:
        print(f"✗ 匹配测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    print("\n" + "=" * 60)
    print("HKX 导入功能自动化测试")
    print("=" * 60 + "\n")
    
    results = []
    
    # 测试 1: HKX 解析
    result1, hkx_data = test_hkx_parser()
    results.append(("HKX 文件解析", result1))
    
    # 测试 2: 四元数转换
    result2 = test_quat_conversion()
    results.append(("四元数转换", result2))
    
    # 测试 3: 骨骼匹配
    result3 = test_bone_matching()
    results.append(("骨骼匹配", result3))
    
    # 汇总
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    
    all_passed = True
    for name, passed in results:
        status = "✓ 通过" if passed else "✗ 失败"
        print(f"{name}: {status}")
        if not passed:
            all_passed = False
    
    print("=" * 60)
    
    if all_passed:
        print("✓ 所有测试通过!")
        return 0
    else:
        print("✗ 部分测试失败")
        return 1


if __name__ == "__main__":
    sys.exit(main())
