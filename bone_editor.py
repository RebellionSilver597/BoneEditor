#!/usr/bin/env python3
"""
Bone Editor - Python 版
JSON 骨骼文件编辑工具，支持 3D 视口拖拽操作骨骼
"""

import json
import math
import copy
import os
import sys
from itertools import chain

import numpy as np

# Prevent PyQt5 from aborting on unhandled exceptions in event handlers
_orig_excepthook = getattr(sys, 'excepthook', None)
def _safe_excepthook(exc_type, exc_val, exc_tb):
    print(f"[FATAL] Unhandled exception: {exc_type.__name__}: {exc_val}", file=sys.stderr)
    import traceback
    traceback.print_exception(exc_type, exc_val, exc_tb)
sys.excepthook = _safe_excepthook

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTreeWidget, QTreeWidgetItem, QDockWidget, QFileDialog, QMessageBox,
    QToolBar, QAction, QTabWidget, QPushButton, QDoubleSpinBox,
    QLabel, QFormLayout, QGroupBox, QCheckBox, QSpinBox,
    QSplitter, QSlider, QComboBox, QMenu, QMenuBar, QStatusBar,
    QInputDialog, QLineEdit, QScrollArea, QFrame,
    QDialog, QListWidget, QListWidgetItem, QDialogButtonBox,
    QRadioButton, QButtonGroup, QAbstractItemView
)
from PyQt5.QtCore import Qt, QTimer, QPoint
from PyQt5.QtGui import QFont, QIcon, QColor, QKeySequence
from PyQt5.QtWidgets import QOpenGLWidget

from OpenGL.GL import (
    glBegin, glEnd, glVertex3f, glColor3f, glEnable, glDisable,
    GL_DEPTH_TEST, GL_BLEND, GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA,
    glBlendFunc, glClear, glClearColor, GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT,
    glMatrixMode, glLoadIdentity, glMultMatrixf, glTranslatef, glRotatef,
    GL_MODELVIEW, GL_PROJECTION, glViewport, glLineWidth, glPointSize,
    GL_LINES, GL_TRIANGLES, GL_POINTS, GL_QUADS, GL_LINE_LOOP, GL_LINE_STRIP,
    glPolygonMode, GL_FRONT_AND_BACK, GL_FILL, GL_LINE, glScalef,
    glGetFloatv, glGetDoublev, GL_MODELVIEW_MATRIX, GL_PROJECTION_MATRIX, glReadPixels, GL_DEPTH_COMPONENT,
    glGetIntegerv, GL_VIEWPORT, GLubyte, glDepthFunc, GL_LEQUAL,
    glPushMatrix, glPopMatrix, glLightfv, GL_LIGHT0, GL_LIGHTING,
    GL_AMBIENT, GL_DIFFUSE, GL_POSITION, GL_COLOR_MATERIAL,
    glEnableClientState, GL_VERTEX_ARRAY, GL_NORMAL_ARRAY, glVertexPointer,
    glNormalPointer, glDrawArrays, glDisableClientState, GL_CULL_FACE,
    glShadeModel, GL_SMOOTH, GL_NORMALIZE, glClipPlane, GL_CLIP_PLANE0,
    glMaterialfv, GL_FRONT, GL_AMBIENT_AND_DIFFUSE
)
from OpenGL.GLU import gluUnProject, gluProject, gluPickMatrix, gluPerspective, gluLookAt
from OpenGL.GLUT import glutSolidSphere, glutSolidCube, glutWireCube
from OpenGL.arrays import vbo


# ============================================================
# 数据模型
# ============================================================

class BoneData:
    """单个骨骼数据，对应 JSON 中的 BoneList"""
    # 旋转顺序: XYZ (兼容 EXVS 数据)
    # DSAnimStudio 内部也用四元数缓存，本编辑器用欧拉角即时计算
    ROTATION_ORDER = 'XYZ'

    def __init__(self, data=None):
        if data:
            self.name = data.get("Name", "")
            self.parent_index = data.get("ParentIndex", -1)
            self.child_index = data.get("ChildIndex", -1)
            self.next_sibling_index = data.get("NextSiblingIndex", -1)
            self.previous_sibling_index = data.get("PreviousSiblingIndex", -1)
            t = data.get("Translation", {})
            self.translation = [t.get("X", 0), t.get("Y", 0), t.get("Z", 0)]
            r = data.get("Rotation", {})
            self.rotation = [r.get("X", 0), r.get("Y", 0), r.get("Z", 0)]
            s = data.get("Scale", {})
            self.scale = [s.get("X", 1), s.get("Y", 1), s.get("Z", 1)]
            bbmin = data.get("BoundingBoxMin", {})
            self.bounding_box_min = [bbmin.get("X", 0), bbmin.get("Y", 0), bbmin.get("Z", 0)]
            bbmax = data.get("BoundingBoxMax", {})
            self.bounding_box_max = [bbmax.get("X", 0), bbmax.get("Y", 0), bbmax.get("Z", 0)]
            self.unk3c = data.get("Unk3C", 0)
        else:
            self.name = ""
            self.parent_index = -1
            self.child_index = -1
            self.next_sibling_index = -1
            self.previous_sibling_index = -1
            self.translation = [0, 0, 0]
            self.rotation = [0, 0, 0]
            self.scale = [1, 1, 1]
            self.bounding_box_min = [0, 0, 0]
            self.bounding_box_max = [0, 0, 0]
            self.unk3c = 0

    def to_dict(self):
        return {
            "Name": self.name,
            "ParentIndex": self.parent_index,
            "ChildIndex": self.child_index,
            "NextSiblingIndex": self.next_sibling_index,
            "PreviousSiblingIndex": self.previous_sibling_index,
            "Translation": {"X": self.translation[0], "Y": self.translation[1], "Z": self.translation[2]},
            "Rotation": {"X": self.rotation[0], "Y": self.rotation[1], "Z": self.rotation[2]},
            "Scale": {"X": self.scale[0], "Y": self.scale[1], "Z": self.scale[2]},
            "BoundingBoxMin": {"X": self.bounding_box_min[0], "Y": self.bounding_box_min[1], "Z": self.bounding_box_min[2]},
            "BoundingBoxMax": {"X": self.bounding_box_max[0], "Y": self.bounding_box_max[1], "Z": self.bounding_box_max[2]},
            "Unk3C": self.unk3c,
        }

    def get_world_position(self, all_bones):
        """计算骨骼的世界坐标位置（从根级连乘变换）
        注意：Translation/Rotation都是局部坐标系，Rotation为弧度"""
        pos = np.array(self.translation, dtype=float)
        idx = self.parent_index
        while idx >= 0 and idx < len(all_bones):
            parent = all_bones[idx]
            # 旋转矩阵（弧度直接使用）
            r = parent.rotation
            rot_mat = euler_to_matrix(r[0], r[1], r[2], self.ROTATION_ORDER)
            # 缩放
            s = parent.scale
            pos = pos * [s[0], s[1], s[2]]
            pos = rot_mat @ pos
            pos += parent.translation
            idx = parent.parent_index
        return pos

    def clone(self):
        return BoneData(self.to_dict())


# BONE_CoB_4x4: HKX → FLVER 坐标变换矩阵 (From soulstruct-blender)
# X→Y, Y→X, Z→-Z
BONE_CoB = np.array([[0, 1, 0],
                     [1, 0, 0],
                     [0, 0, -1]], dtype=float)

def hkx_to_flver(pos_hkx, quat_hkx):
    """将 HKX 空间的 position + quaternion 转换到 FLVER 空间
    
    原理：BONE_CoB_4x4 是坐标基变换矩阵。
    对于位置向量: pos' = C @ pos
    对于旋转矩阵: R' = C @ R @ C^T (线性算子的基变换)
    最后将 R' 分解为欧拉角（弧度）。
    """
    # 位置转换
    pos_flver = BONE_CoB @ np.array(pos_hkx, dtype=float)
    # 旋转矩阵转换
    qx, qy, qz, qw = quat_hkx
    R_hkx = quat_to_matrix(qx, qy, qz, qw)
    R_flver = BONE_CoB @ R_hkx @ BONE_CoB.T
    # 分解为欧拉角
    rx, ry, rz = matrix_to_euler_xyz(R_flver)
    return pos_flver.tolist(), [rx, ry, rz]


def euler_to_matrix(rx, ry, rz, order='XYZ'):
    """欧拉角转旋转矩阵 (弧度, 标准XYZ: R = Rz @ Ry @ Rx)"""
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)

    # 各轴旋转矩阵
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])

    if order == 'XYZ':
        return Rz @ Ry @ Rx
    elif order == 'XZY':
        return Ry @ Rz @ Rx
    elif order == 'YXZ':
        return Rz @ Rx @ Ry
    elif order == 'YZX':
        return Rx @ Rz @ Ry
    elif order == 'ZXY':
        return Ry @ Rx @ Rz
    elif order == 'ZYX':
        return Rx @ Ry @ Rz
    else:
        return Rz @ Ry @ Rx  # 默认XYZ


def quat_to_matrix(qx, qy, qz, qw):
    """四元数转 3x3 旋转矩阵"""
    n = math.sqrt(qx*qx + qy*qy + qz*qz + qw*qw)
    if n < 1e-10:
        return np.eye(3)
    qx, qy, qz, qw = qx/n, qy/n, qz/n, qw/n
    return np.array([
        [1-2*(qy*qy+qz*qz), 2*(qx*qy-qz*qw), 2*(qx*qz+qy*qw)],
        [2*(qx*qy+qz*qw), 1-2*(qx*qx+qz*qz), 2*(qy*qz-qx*qw)],
        [2*(qx*qz-qy*qw), 2*(qy*qz+qx*qw), 1-2*(qx*qx+qy*qy)]
    ])


def matrix_to_euler_xyz(m):
    """旋转矩阵分解为欧拉角 (XYZ 顺序: R = Rz @ Ry @ Rx)"""
    sy = -m[2][0]
    if abs(sy) < 0.99999:
        cy = math.sqrt(m[2][1]**2 + m[2][2]**2)
        rx = math.atan2(m[2][1] / cy, m[2][2] / cy)
        ry = math.atan2(sy, cy)
        rz = math.atan2(m[1][0] / cy, m[0][0] / cy)
    else:
        rx = math.atan2(-m[1][2], m[1][1])
        ry = math.atan2(sy, 0)
        rz = 0
    return rx, ry, rz


def matrix_to_euler_yzx(m):
    """旋转矩阵分解为欧拉角 (YZX 顺序: R = Rx @ Rz @ Ry)
    
    用于 DSAnimStudio/FLVER 兼容。
    """
    # R[0][1] = -sin(rz)
    sz = -m[0][1]
    if abs(sz) < 0.99999:
        cz = math.sqrt(1 - sz*sz)
        rz = math.asin(-m[0][1]) if abs(m[0][1]) < 1 else 0
        if cz > 1e-8:
            ry = math.atan2(m[0][2], m[0][0])
            rx = math.atan2(m[2][1], m[1][1])
        else:
            ry = 0
            rx = math.atan2(m[1][2], m[2][2])
    else:
        # Gimbal lock
        rz = math.copysign(math.pi/2, -m[0][1])
        ry = 0
        rx = math.atan2(m[2][0], m[0][0])
    return rx, ry, rz


def quat_to_euler_xyz(qx, qy, qz, qw):
    """四元数转欧拉角 (XYZ 顺序, 弧度)"""
    m = quat_to_matrix(qx, qy, qz, qw)
    return matrix_to_euler_xyz(m)


def _hkx_world_pos(hkx_bone, all_hkx_bones):
    """计算 HKX 骨骼的世界坐标（含全链四元数旋转）"""
    pos = np.array(hkx_bone['position'][:3], dtype=float)
    p = hkx_bone['parent_index']
    while p >= 0 and p < len(all_hkx_bones):
        pb = all_hkx_bones[p]
        qx, qy, qz, qw = pb['rotation']
        R = np.array([
            [1-2*(qy*qy+qz*qz), 2*(qx*qy-qz*qw), 2*(qx*qz+qy*qw)],
            [2*(qx*qy+qz*qw), 1-2*(qx*qx+qz*qz), 2*(qy*qz-qx*qw)],
            [2*(qx*qz-qy*qw), 2*(qy*qz+qx*qw), 1-2*(qx*qx+qy*qy)]
        ])
        pos = R @ pos + np.array(pb['position'][:3], dtype=float)
        p = pb['parent_index']
    return pos.tolist()


def create_octahedron(verts, size=1.0):
    """生成八面体顶点（用于骨骼可视化）"""
    s = size * 0.5
    # 8 个面，每个面 3 个顶点
    faces = [
        (0,1,5),(1,2,5),(2,3,5),(3,0,5),  # top
        (1,0,4),(2,1,4),(3,2,4),(0,3,4),  # bottom
    ]
    # 6 个顶点
    v = np.array([
        [s,0,0],[-s,0,0],[0,s,0],[0,-s,0],[0,0,-s],[0,0,s]
    ], dtype=float)
    indices = []
    for f in faces:
        indices.extend(f)
    return v[indices].reshape(-1, 3)


# ============================================================
# 3D 视口
# ============================================================

class BoneViewport(QOpenGLWidget):
    """基于 OpenGL 的 3D 骨骼视口"""

    MODE_NONE = 0
    MODE_TRANSLATE = 1
    MODE_ROTATE = 2
    MODE_SCALE = 3

    # 步进设置
    TRANSLATE_STEP = 0.1
    ROTATE_STEP = 1.0    # 度
    SCALE_STEP = 0.05

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 300)
        self.setFocusPolicy(Qt.StrongFocus)

        # 相机
        self.cam_dist = 50.0
        self.cam_azimuth = 45.0
        self.cam_elevation = 30.0
        self.cam_target = [0, 0, 0]
        self.cam_fov = 45.0
        self.aspect_ratio = 1.0

        # 交互状态
        self.setMouseTracking(True)
        self.last_mouse_pos = None
        self.last_mouse_global = None
        self.drag_start_value = None
        self.dragging = False
        self.drag_mode = self.MODE_NONE
        self._bone_drag = False
        self._press_pos = None
        self.is_orbiting = False
        self.is_panning = False
        self.resize_timer = QTimer()
        self.resize_timer.setSingleShot(True)
        self.resize_timer.timeout.connect(self.update)

        # Blender 风格 modal 操作
        self.modal_op = None       # None, 'move', 'rotate', 'scale'
        self.modal_axis = -1       # -1=自由, 0=X, 1=Y, 2=Z
        self.modal_saved = None    # 保存操作前数据用于取消
        self._key_g = False        # G 键按下状态
        self._key_r = False
        self._key_s = False

        # 骨骼数据
        self.bones = []  # List[BoneData]
        self.selected_index = -1

        # 拖拽操作
        self.gizmo_axis = -1  # 0:X, 1:Y, 2:Z
        self.constraint_axis = -1  # -1=无约束, 0=X, 1=Y, 2=Z
        self.drag_start_world = None
        self.drag_start_value = None

        # 显示设置
        self.show_octahedral = True
        self.show_sticks = True
        self.show_grid = True
        self.show_axes = True
        self.show_hkx_overlay = False  # HKX 叠加显示
        self.bone_size = 1.0
        self.bone_color = [0.3, 0.6, 1.0]
        self.selected_color = [1.0, 0.8, 0.0]
        self.stick_color = [0.5, 0.5, 1.0]
        self.hkx_color = [0.0, 1.0, 0.8]   # HKX 骨骼颜色（青色）
        self.hkx_stick_color = [0.0, 0.8, 0.6]  # HKX 连线颜色

        # HKX 叠加数据
        self.hkx_bones = []        # List[dict] 带 world_position
        self.hkx_name_to_idx = {}

        # 回调
        self.on_bone_selected = None
        self.on_bone_changed = None
        
        # 动画播放
        self.anim_frames = None       # list of frame data
        self.anim_frame_idx = 0
        self.anim_num_frames = 0
        self.anim_playing = False
        self.anim_timer = QTimer()
        self.anim_timer.setInterval(33)  # ~30fps
        self.anim_timer.timeout.connect(self._anim_tick)
        self.anim_saved_bones = None  # backup of bind pose
        self.anim_saved_hkx = None    # backup of HKX overlay bind pose
        self.anim_saved_flver = None  # backup of FLVER rest pose
        self.anim_flver_applied = False
        self._flver_to_hkx = {}       # FLVER index → HKX index (name match)

        # Timer for continuous update during drag (must init in __init__)
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update)
        self.update_timer.setInterval(16)  # ~60fps

    def load_animation(self, frames):
        """Load animation keyframes for HKX overlay bones, also drives FLVER bones"""
        self.anim_frames = frames
        self.anim_num_frames = len(frames) if frames else 0
        self.anim_frame_idx = 0
        self.anim_playing = False
        self.anim_timer.stop()
        # Save HKX overlay bind pose
        self.anim_saved_hkx = [b.clone() for b in self.hkx_bones] if self.hkx_bones else None
        # Save FLVER rest pose and build name mapping (DSAnimStudio approach)
        self.anim_saved_flver = [b.clone() for b in self.bones] if self.bones else None
        self._build_flver_hkx_map()
        self.anim_flver_applied = False
        self.update()
    
    def play_anim(self, play=True):
        if not self.anim_frames or self.anim_num_frames == 0:
            return
        if not self.hkx_bones:
            return
        self.anim_playing = play
        if play:
            self.anim_timer.start()
        else:
            self.anim_timer.stop()
    
    def _anim_tick(self):
        try:
            if not self.anim_frames or self.anim_num_frames == 0 or not self.hkx_bones:
                return
            self.anim_frame_idx = (self.anim_frame_idx + 1) % self.anim_num_frames
            self._apply_anim_frame_to_hkx(self.anim_frame_idx)
            self.update()
        except Exception as e:
            import traceback
            print(f"[anim] ERROR: {e}")
            traceback.print_exc()
            self.anim_timer.stop()
            self.anim_playing = False

    def _build_flver_hkx_map(self):
        """Build FLVER bone index → HKX bone index mapping by name (DSAnimStudio approach)"""
        self._flver_to_hkx = {}
        if not self.bones or not self.hkx_bones:
            return
        hkx_name_map = {b.name: i for i, b in enumerate(self.hkx_bones)}
        for fi, fb in enumerate(self.bones):
            if fb.name in hkx_name_map:
                self._flver_to_hkx[fi] = hkx_name_map[fb.name]

    def _apply_anim_frame_to_hkx(self, frame_idx):
        """Apply animation frame to HKX overlay bones (cyan) AND matched FLVER bones (DSAnimStudio approach)"""
        try:
            if not self.anim_frames or frame_idx >= len(self.anim_frames):
                return
            frame = self.anim_frames[frame_idx]
            num_bones = min(len(self.hkx_bones), len(frame))
            # 1. Apply to HKX overlay bones (cyan)
            for i in range(num_bones):
                bone = self.hkx_bones[i]
                tx, ty, tz, qx, qy, qz, qw, sx, sy, sz = frame[i]
                bone.translation = [float(tx), float(ty), float(tz)]
                rx, ry, rz = quat_to_euler_xyz(float(qx), float(qy), float(qz), float(qw))
                bone.rotation = [rx, ry, rz]
                bone.scale = [float(sx), float(sy), float(sz)]
            # 2. Apply to matched FLVER bones (DSAnimStudio: direct local copy by name)
            if self.bones:
                for fi, hi in self._flver_to_hkx.items():
                    if hi < num_bones:
                        fb = self.bones[fi]
                        tx, ty, tz, qx, qy, qz, qw, sx, sy, sz = frame[hi]
                        fb.translation = [float(tx), float(ty), float(tz)]
                        rx, ry, rz = quat_to_euler_xyz(float(qx), float(qy), float(qz), float(qw))
                        fb.rotation = [rx, ry, rz]
                        fb.scale = [float(sx), float(sy), float(sz)]
            self.anim_flver_applied = True
        except Exception as e:
            print(f"[anim] apply frame error: {e}")
    
    def reset_pose(self):
        """Restore HKX overlay bind pose and FLVER rest pose"""
        if self.anim_saved_hkx and len(self.anim_saved_hkx) == len(self.hkx_bones):
            for i in range(len(self.hkx_bones)):
                self.hkx_bones[i].translation = list(self.anim_saved_hkx[i].translation)
                self.hkx_bones[i].rotation = list(self.anim_saved_hkx[i].rotation)
                self.hkx_bones[i].scale = list(self.anim_saved_hkx[i].scale)
        # Restore FLVER rest pose
        if self.anim_saved_flver and self.bones and len(self.anim_saved_flver) == len(self.bones):
            for i in range(len(self.bones)):
                self.bones[i].translation = list(self.anim_saved_flver[i].translation)
                self.bones[i].rotation = list(self.anim_saved_flver[i].rotation)
                self.bones[i].scale = list(self.anim_saved_flver[i].scale)
        self.anim_flver_applied = False
        self.anim_playing = False
        self.anim_timer.stop()
        self.anim_frame_idx = 0
        self.update()

    def load_bones(self, bones):
        self.bones = bones
        if bones:
            # 自动计算相机距离
            max_extent = 10.0
            for b in bones:
                p = b.get_world_position(bones)
                d = np.linalg.norm(p)
                if d > max_extent:
                    max_extent = d
            self.cam_dist = max(max_extent * 2.5, 10)
        self.selected_index = -1
        self._build_flver_hkx_map()
        self.update()

    def load_hkx_bones(self, hkx_data):
        """加载 HKX 骨骼数据用于叠加显示
        
        由于 HKX 骨骼的局部位置是在 HKX 父骨骼旋转体系下定义的，
        但叠加显示时不使用旋转，需要将位置"展开"成世界坐标后再重新
        表达为相对于父骨骼世界坐标的偏移。
        """
        raw_bones = hkx_data['bones']
        n = len(raw_bones)
        
        # 1. 计算每根骨骼在 HKX 体系中的世界坐标（含 HKX 四元数旋转）
        hkx_world = [np.zeros(3) for _ in range(n)]
        for i in range(n):
            b = raw_bones[i]
            pos = np.array(b['position'][:3], dtype=float)
            p = b['parent_index']
            while p >= 0 and p < n:
                pb = raw_bones[p]
                qx, qy, qz, qw = pb['rotation']
                # 四元数→旋转矩阵
                R = np.array([
                    [1-2*(qy*qy+qz*qz), 2*(qx*qy-qz*qw), 2*(qx*qz+qy*qw)],
                    [2*(qx*qy+qz*qw), 1-2*(qx*qx+qz*qz), 2*(qy*qz-qx*qw)],
                    [2*(qx*qz-qy*qw), 2*(qy*qz+qx*qw), 1-2*(qx*qx+qy*qy)]
                ])
                pos = R @ pos + np.array(pb['position'][:3], dtype=float)
                p = pb['parent_index']
            hkx_world[i] = pos
        
        self.hkx_bones = []
        self.hkx_name_to_idx = {}
        
        for i, b in enumerate(raw_bones):
            hk_bone = BoneData()
            hk_bone.name = b['name']
            hk_bone.parent_index = b['parent_index']
            # 2. 局部位置 = 自身世界坐标 - 父骨骼世界坐标
            # 这样叠加显示时（identity 旋转），累加结果就是正确的世界坐标
            pi = b['parent_index']
            if pi >= 0 and pi < n:
                hk_bone.translation = (hkx_world[i] - hkx_world[pi]).tolist()
            else:
                hk_bone.translation = hkx_world[i].tolist()
            # 叠加显示忽略旋转，只对齐位置
            hk_bone.rotation = [0, 0, 0]
            hk_bone.scale = [1, 1, 1]
            hk_bone.child_index = -1
            hk_bone.next_sibling_index = -1
            hk_bone.previous_sibling_index = -1
            self.hkx_bones.append(hk_bone)
            self.hkx_name_to_idx[b['name']] = i
        
        self._build_flver_hkx_map()
        self.update()

    def initializeGL(self):
        glClearColor(0.15, 0.15, 0.15, 1.0)
        glEnable(GL_DEPTH_TEST)
        glDepthFunc(GL_LEQUAL)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        glEnable(GL_NORMALIZE)
        glShadeModel(GL_SMOOTH)

    def resizeGL(self, w, h):
        self.aspect_ratio = w / max(h, 1)
        glViewport(0, 0, w, h)
        self.update()

    def paintGL(self):
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

        # 投影矩阵
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(self.cam_fov, self.aspect_ratio, 0.1, 10000.0)

        # 模型视图矩阵
        glMatrixMode(GL_MODELVIEW)
        glLoadIdentity()
        cx = self.cam_dist * math.cos(math.radians(self.cam_elevation)) * math.sin(math.radians(self.cam_azimuth))
        cy = self.cam_dist * math.sin(math.radians(self.cam_elevation))
        cz = self.cam_dist * math.cos(math.radians(self.cam_elevation)) * math.cos(math.radians(self.cam_azimuth))
        eye = [self.cam_target[0] + cx, self.cam_target[1] + cy, self.cam_target[2] + cz]
        gluLookAt(eye[0], eye[1], eye[2],
                  self.cam_target[0], self.cam_target[1], self.cam_target[2],
                  0, 1, 0)

        # 绘制网格
        if self.show_grid:
            self._draw_grid()

        # 绘制坐标轴
        if self.show_axes:
            self._draw_axes()

        # 绘制骨骼
        if self.bones:
            self._draw_skeleton()

        # 绘制 Gizmo（选中的骨骼上）
        if self.selected_index >= 0 and self.selected_index < len(self.bones):
            self._draw_gizmo()

    def _draw_grid(self):
        glColor3f(0.3, 0.3, 0.3)
        glBegin(GL_LINES)
        size = 50
        step = 1
        for i in range(-size, size + 1, step):
            glVertex3f(i, 0, -size)
            glVertex3f(i, 0, size)
            glVertex3f(-size, 0, i)
            glVertex3f(size, 0, i)
        glEnd()

    def _draw_axes(self):
        glBegin(GL_LINES)
        # X - 红
        glColor3f(1, 0, 0)
        glVertex3f(0, 0, 0)
        glVertex3f(5, 0, 0)
        # Y - 绿
        glColor3f(0, 1, 0)
        glVertex3f(0, 0, 0)
        glVertex3f(0, 5, 0)
        # Z - 蓝
        glColor3f(0, 0, 1)
        glVertex3f(0, 0, 0)
        glVertex3f(0, 0, 5)
        glEnd()

    def _draw_skeleton(self):
        bones = self.bones
        for i, bone in enumerate(bones):
            pos = bone.get_world_position(bones)
            is_selected = (i == self.selected_index)

            # 画连线(Stick) - 连接到父级
            if self.show_sticks and bone.parent_index >= 0:
                parent = bones[bone.parent_index]
                parent_pos = parent.get_world_position(bones)
                glColor3f(*self.stick_color)
                glBegin(GL_LINES)
                glVertex3f(*parent_pos)
                glVertex3f(*pos)
                glEnd()

            # 画八面体(Octahedral)
            if self.show_octahedral:
                color = self.selected_color if is_selected else self.bone_color
                # 选中时放大1.5倍
                scale_factor = 1.5 if is_selected else 1.0
                s = self.bone_size * max(bone.scale) * 0.5 * scale_factor
                s = max(s, 0.2)

                octa = create_octahedron(None, s)
                glBegin(GL_TRIANGLES)
                for v in octa:
                    glColor3f(*color)
                    glVertex3f(*(pos + v))
                glEnd()

                # 选中骨骼加发光外圈
                if is_selected:
                    glLineWidth(3)
                    glColor3f(1, 0.8, 0)
                    glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
                    glBegin(GL_TRIANGLES)
                    for v in octa:
                        glVertex3f(*(pos + v))
                    glEnd()
                    glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)
                    glLineWidth(1)
                else:
                    # 普通骨骼的白色边框
                    glColor3f(1, 1, 1)
                    glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
                    glBegin(GL_TRIANGLES)
                    for v in octa:
                        glVertex3f(*(pos + v))
                    glEnd()
                    glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)

            # 选中时高亮一个点
            if is_selected:
                glPointSize(8)
                glColor3f(1, 1, 0)
                glBegin(GL_POINTS)
                glVertex3f(*pos)
                glEnd()

        # 绘制 HKX 叠加骨骼（青色）
        if self.show_hkx_overlay and self.hkx_bones:
            hkxb = self.hkx_bones
            # 画连线
            if self.show_sticks:
                glColor3f(*self.hkx_stick_color)
                glLineWidth(2)
                glBegin(GL_LINES)
                for bi in hkxb:
                    pi = bi.parent_index
                    if pi >= 0 and pi < len(hkxb):
                        p = hkxb[pi].get_world_position(hkxb)
                        c = bi.get_world_position(hkxb)
                        glVertex3f(float(p[0]), float(p[1]), float(p[2]))
                        glVertex3f(float(c[0]), float(c[1]), float(c[2]))
                glEnd()
                glLineWidth(1)
            # 画八面体
            if self.show_octahedral:
                for bi in hkxb:
                    pos_w = bi.get_world_position(hkxb)
                    s = max(self.bone_size * 0.3, 0.15)
                    octa = create_octahedron(None, s)
                    glColor3f(*self.hkx_color)
                    glBegin(GL_TRIANGLES)
                    for v in octa:
                        glVertex3f(float(pos_w[0] + v[0]), float(pos_w[1] + v[1]), float(pos_w[2] + v[2]))
                    glEnd()
                    # 边框
                    glColor3f(0.8, 1.0, 0.9)
                    glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
                    glBegin(GL_TRIANGLES)
                    for v in octa:
                        glVertex3f(float(pos_w[0] + v[0]), float(pos_w[1] + v[1]), float(pos_w[2] + v[2]))
                    glEnd()
                    glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)

    def _draw_gizmo(self):
        """在选中的骨骼上画操纵器"""
        if self.selected_index < 0 or self.selected_index >= len(self.bones):
            return
        bone = self.bones[self.selected_index]
        pos = bone.get_world_position(self.bones)

        # 移动 Gizmo（三个轴向箭头）
        gizmo_size = self.bone_size * 2.0
        glDisable(GL_DEPTH_TEST)
        glLineWidth(3)

        axes = [
            (0, [1, 0, 0]),  # X
            (1, [0, 1, 0]),  # Y
            (2, [0, 0, 1]),  # Z
        ]
        colors = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        highlights = [[1, 0.5, 0.5], [0.5, 1, 0.5], [0.5, 0.5, 1]]

        for axis_idx, (axis, direction) in enumerate(axes):
            if self.drag_mode == self.MODE_TRANSLATE:
                c = highlights[axis] if self.gizmo_axis == axis else colors[axis]
                glColor3f(*c)
                glBegin(GL_LINES)
                glVertex3f(*pos)
                glVertex3f(pos[0] + direction[0] * gizmo_size,
                           pos[1] + direction[1] * gizmo_size,
                           pos[2] + direction[2] * gizmo_size)
                glEnd()
                # 箭头头
                tip = [pos[i] + direction[i] * gizmo_size for i in range(3)]
                for j in range(3):
                    if j != axis:
                        offset = [0, 0, 0]
                        offset[j] = gizmo_size * 0.15
                        glBegin(GL_LINES)
                        glVertex3f(*tip)
                        glVertex3f(tip[0] + offset[0], tip[1] + offset[1], tip[2] + offset[2])
                        glEnd()
                        offset[j] = -gizmo_size * 0.15
                        glBegin(GL_LINES)
                        glVertex3f(*tip)
                        glVertex3f(tip[0] + offset[0], tip[1] + offset[1], tip[2] + offset[2])
                        glEnd()

        glLineWidth(1)
        glEnable(GL_DEPTH_TEST)

    def _get_world_ray(self, mouse_pos):
        """从鼠标位置发射射线"""
        import sys
        x, y = mouse_pos.x(), mouse_pos.y()
        try:
            viewport = glGetIntegerv(GL_VIEWPORT)
            h = viewport[3]
            modelview = glGetDoublev(GL_MODELVIEW_MATRIX)
            projection = glGetDoublev(GL_PROJECTION_MATRIX)

            near = gluUnProject(x, h - y, 0.0, modelview, projection, viewport)
            far = gluUnProject(x, h - y, 1.0, modelview, projection, viewport)

            origin = np.array(near, dtype=float)
            direction = np.array(far, dtype=float) - origin
            norm = np.linalg.norm(direction)
            if norm < 1e-10:
                return np.array([0, 0, 0], dtype=float), np.array([0, 0, 1], dtype=float)
            direction = direction / norm
            return origin, direction
        except Exception as e:
            sys.stderr.write(f"[ERROR] _get_world_ray: {e}\n")
            sys.stderr.flush()
            return np.array([0, 0, 0], dtype=float), np.array([0, 0, 1], dtype=float)

    def _hit_test(self, mouse_pos):
        """屏幕投影法检测骨骼点击"""
        try:
            self.makeCurrent()
            x, y = mouse_pos.x(), mouse_pos.y()
            viewport = glGetIntegerv(GL_VIEWPORT)
            h = viewport[3]
            modelview = glGetDoublev(GL_MODELVIEW_MATRIX)
            projection = glGetDoublev(GL_PROJECTION_MATRIX)

            best_dist = 40.0  # 像素阈值放大
            best_idx = -1

            for i, bone in enumerate(self.bones):
                pos3d = bone.get_world_position(self.bones)
                try:
                    sx, sy, sz = gluProject(pos3d[0], pos3d[1], pos3d[2],
                                            modelview, projection, viewport)
                except:
                    continue
                sy2 = h - sy
                dist = math.sqrt((x - sx)**2 + (y - sy2)**2)
                if 0 < sz < 1 and dist < best_dist:
                    best_dist = dist
                    best_idx = i

            with open('/tmp/bone_editor_debug.log', 'a') as f:
                f.write(f"[HIT] x={x} y={y} best_idx={best_idx} dist={best_dist:.1f}\n")
            return best_idx
        except Exception as e:
            with open('/tmp/bone_editor_debug.log', 'a') as f:
                f.write(f"[HIT_ERROR] {e}\n")
            return -1

    def _get_axis_hit(self, mouse_pos):
        """检测点击到了哪个 Gizmo 轴"""
        if self.selected_index < 0:
            return -1
        bone = self.bones[self.selected_index]
        pos = bone.get_world_position(self.bones)

        origin, direction = self._get_world_ray(mouse_pos)
        gizmo_size = self.bone_size * 2.0

        axes = [(0, [1, 0, 0]), (1, [0, 1, 0]), (2, [0, 0, 1])]
        best_dist = 0.1  # 阈值
        best_axis = -1

        for axis, dir_vec in axes:
            # 计算点到轴线的距离
            axis_end = [pos[i] + dir_vec[i] * gizmo_size for i in range(3)]
            axis_dir = np.array(axis_end) - pos
            axis_len = np.linalg.norm(axis_dir)
            if axis_len == 0:
                continue
            axis_dir = axis_dir / axis_len

            to_point = origin - pos
            t = np.dot(to_point, axis_dir)
            closest_on_axis = pos + t * axis_dir
            dist = np.linalg.norm(origin - closest_on_axis)

            # 检查射线和轴线的最短距离
            cross_prod = np.cross(direction, axis_dir)
            cross_len = np.linalg.norm(cross_prod)
            if cross_len < 0.001:
                continue
            dist_ray_to_axis = abs(np.dot(np.cross(axis_dir, origin - pos), direction)) / cross_len

            hit_radius = gizmo_size * 0.15
            if 0 <= t <= gizmo_size and dist_ray_to_axis < hit_radius:
                if dist_ray_to_axis < best_dist:
                    best_dist = dist_ray_to_axis
                    best_axis = axis

        return best_axis

    # ---- 鼠标/键盘交互 (简化版) ----
    # 操作方式:
    #   左键点骨骼 = 选中
    #   左键拖拽空白 = 旋转视角
    #   Ctrl+左键拖拽 = 移动/旋转/缩放(根据工具栏模式)
    #   右键拖拽 = 旋转视角
    #   中键拖拽 = 平移
    #   滚轮 = 缩放
    #   方向键 = 移动/旋转/缩放(根据工具栏模式)

    def mousePressEvent(self, event):
        try:
            self.setFocus()
            self.makeCurrent()
            self.last_mouse_pos = event.pos()

            if event.button() == Qt.LeftButton:
                # 点击选中骨骼
                idx = self._hit_test(event.pos())
                if idx >= 0:
                    self.selected_index = idx
                    if self.on_bone_selected:
                        self.on_bone_selected(idx)
                    self.update()
                    return

                # 空白=旋转
                self.dragging = True
                self.is_orbiting = True

            elif event.button() == Qt.MiddleButton:
                self.dragging = True
                self.is_panning = True

            elif event.button() == Qt.RightButton:
                self.dragging = True
                self.is_orbiting = True
        except Exception as e:
            print(f"[ERROR] mousePress: {e}")

    def mouseMoveEvent(self, event):
        try:
            if not self.dragging:
                return
            dx = event.pos().x() - self.last_mouse_pos.x()
            dy = event.pos().y() - self.last_mouse_pos.y()
            self.last_mouse_pos = event.pos()

            if self.is_orbiting:
                self.cam_azimuth += dx * 0.5
                self.cam_elevation = max(-89, min(89, self.cam_elevation - dy * 0.5))
                self.update()
            elif self.is_panning:
                self.cam_target[0] -= dx * self.cam_dist * 0.002
                self.cam_target[1] += dy * self.cam_dist * 0.002
                self.update()
        except Exception as e:
            print(f"[ERROR] mouseMove: {e}")

    def mouseReleaseEvent(self, event):
        try:
            self.dragging = False
            self.is_orbiting = False
            self.is_panning = False
            self._bone_drag = False
            self.gizmo_axis = -1
            self.drag_start_world = None
            self.drag_start_value = None
            self.update_timer.stop()
            self.update()
        except Exception as e:
            print(f"[ERROR] mouseRelease: {e}")

    def keyPressEvent(self, event):
        """方向键: 根据工具栏模式移动/旋转/缩放"""
        try:
            key = event.key()
            step = 0.1
            if self.drag_mode == self.MODE_ROTATE:
                step = math.radians(1.0)
            elif self.drag_mode == self.MODE_SCALE:
                step = 0.05
            if event.modifiers() & Qt.ShiftModifier:
                step *= 10
            if event.modifiers() & Qt.ControlModifier:
                step *= 0.1

            world_delta = [0.0, 0.0, 0.0]
            if key == Qt.Key_Up:
                world_delta[1] = step
            elif key == Qt.Key_Down:
                world_delta[1] = -step
            elif key == Qt.Key_Left:
                world_delta[0] = -step
            elif key == Qt.Key_Right:
                world_delta[0] = step
            elif key == Qt.Key_PageUp:
                world_delta[2] = step
            elif key == Qt.Key_PageDown:
                world_delta[2] = -step
            else:
                return

            if self.selected_index < 0:
                return
            bone = self.bones[self.selected_index]

            if self.drag_mode == self.MODE_TRANSLATE:
                ld = self._world_to_local_delta(bone, world_delta)
                bone.translation[0] += ld[0]; bone.translation[1] += ld[1]; bone.translation[2] += ld[2]
            elif self.drag_mode == self.MODE_ROTATE:
                ld = self._world_to_local_delta(bone, world_delta)
                bone.rotation[0] += ld[0]; bone.rotation[1] += ld[1]; bone.rotation[2] += ld[2]
            elif self.drag_mode == self.MODE_SCALE:
                bone.scale[0] = max(0.01, bone.scale[0] + world_delta[0])
                bone.scale[1] = max(0.01, bone.scale[1] + world_delta[1])
                bone.scale[2] = max(0.01, bone.scale[2] + world_delta[2])

            if self.on_bone_changed:
                self.on_bone_changed(self.selected_index)
            self.update()
        except Exception as e:
            print(f"[ERROR] keyPress: {e}")

    def _drag_bone(self, dx, dy):
        """根据工具栏模式拖拽骨骼(世界空间)"""
        if self.selected_index < 0:
            return
        bone = self.bones[self.selected_index]

        # 计算视角的右/上向量
        try:
            self.makeCurrent()
            glMatrixMode(GL_MODELVIEW)
            mv = glGetDoublev(GL_MODELVIEW_MATRIX)
            right = np.array([mv[0], mv[4], mv[8]], dtype=float)
            up = np.array([mv[1], mv[5], mv[9]], dtype=float)
            rn, un = np.linalg.norm(right), np.linalg.norm(up)
            if rn > 1e-10 and un > 1e-10:
                right, up = right/rn, up/un
            else:
                return
        except:
            return

        speed = self.cam_dist * 0.002
        world_delta = (right * dx + up * (-dy)) * speed

        if self.drag_mode == self.MODE_TRANSLATE:
            ld = self._world_to_local_delta(bone, world_delta)
            bone.translation[0] += ld[0]; bone.translation[1] += ld[1]; bone.translation[2] += ld[2]
        elif self.drag_mode == self.MODE_ROTATE:
            # 旋转：鼠标移动映射到弧度
            rot = world_delta * 0.5
            ld = self._world_to_local_delta(bone, rot)
            bone.rotation[0] += ld[0]; bone.rotation[1] += ld[1]; bone.rotation[2] += ld[2]
        elif self.drag_mode == self.MODE_SCALE:
            bone.scale[0] = max(0.01, bone.scale[0] + world_delta[0] * 0.5)
            bone.scale[1] = max(0.01, bone.scale[1] + world_delta[1] * 0.5)
            bone.scale[2] = max(0.01, bone.scale[2] + world_delta[2] * 0.5)

        if self.on_bone_changed:
            self.on_bone_changed(self.selected_index)
        self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y() / 120
        self.cam_dist *= (1.0 - delta * 0.1)
        self.cam_dist = max(0.5, min(5000, self.cam_dist))
        self.update()

    def _update_status(self, msg):
        parent = self.parent()
        while parent:
            if hasattr(parent, 'statusBar'):
                parent.statusBar().showMessage(msg)
                break
            parent = parent.parent()

    def _on_mode_changed_signal(self, idx):
        parent = self.parent()
        while parent:
            if hasattr(parent, '_set_toolbar_mode'):
                parent._set_toolbar_mode(idx)
                break
            parent = parent.parent()

    def _world_to_local_delta(self, bone, world_delta):
        """将世界坐标移动量转为父骨骼的局部空间移动量"""
        if bone.parent_index < 0 or bone.parent_index >= len(self.bones):
            return world_delta

        r = np.eye(3)
        idx = bone.parent_index
        chain = []
        while idx >= 0 and idx < len(self.bones):
            chain.append(self.bones[idx])
            idx = self.bones[idx].parent_index
        chain.reverse()

        for p in chain:
            rx, ry, rz = p.rotation
            rot_mat = euler_to_matrix(rx, ry, rz, BoneData.ROTATION_ORDER)
            r = rot_mat @ r

        inv_r = np.linalg.inv(r)
        local = inv_r @ np.array(world_delta, dtype=float)
        return [local[0], local[1], local[2]]

    def set_drag_mode(self, mode):
        self.drag_mode = mode
        self.update()


# ============================================================
# 主窗口
# ============================================================

class BoneEditorWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Bone Editor")
        self.resize(1400, 900)

        self.current_file = None
        self.bones = []
        self.undo_stack = []
        self.redo_stack = []
        self.max_undo = 50

        self._setup_ui()
        self._setup_menus()
        self._setup_toolbar()

    def _setup_ui(self):
        # 中央组件 - 3D 视口
        self.viewport = BoneViewport()
        self.viewport.on_bone_selected = self._on_bone_selected
        self.viewport.on_bone_changed = self._on_bone_changed
        self.setCentralWidget(self.viewport)

        # 右侧属性面板
        self._setup_property_panel()
        # 左侧骨骼树
        self._setup_bone_tree()

        # 底部状态栏
        self.statusBar().showMessage("就绪")

    def _setup_bone_tree(self):
        dock = QDockWidget("骨骼树", self)
        dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        dock.setMinimumWidth(250)

        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(2, 2, 2, 2)

        self.bone_tree = QTreeWidget()
        self.bone_tree.setHeaderLabels(["名称", "索引"])
        self.bone_tree.setColumnWidth(0, 180)
        self.bone_tree.itemClicked.connect(self._on_tree_clicked)
        layout.addWidget(self.bone_tree)

        # 搜索框
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索骨骼...")
        self.search_edit.textChanged.connect(self._filter_tree)
        layout.addWidget(self.search_edit)

        dock.setWidget(widget)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

    def _setup_property_panel(self):
        dock = QDockWidget("属性", self)
        dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        dock.setMinimumWidth(280)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        self.prop_layout = QVBoxLayout(panel)
        self.prop_layout.setContentsMargins(5, 5, 5, 5)

        # 基本信息分组
        info_group = QGroupBox("基本信息")
        info_form = QFormLayout()
        self.prop_name = QLabel("未选择")
        self.prop_index = QLabel("-")
        info_form.addRow("名称:", self.prop_name)
        info_form.addRow("索引:", self.prop_index)
        info_group.setLayout(info_form)
        self.prop_layout.addWidget(info_group)

        # Translation
        trans_group = QGroupBox("位移 (Translation)")
        trans_form = QFormLayout()
        self.trans_x = self._make_spin(-99999, 99999, 3, lambda v: self._on_prop_changed())
        self.trans_y = self._make_spin(-99999, 99999, 3, lambda v: self._on_prop_changed())
        self.trans_z = self._make_spin(-99999, 99999, 3, lambda v: self._on_prop_changed())
        trans_form.addRow("X:", self.trans_x)
        trans_form.addRow("Y:", self.trans_y)
        trans_form.addRow("Z:", self.trans_z)
        trans_group.setLayout(trans_form)
        self.prop_layout.addWidget(trans_group)

        # Rotation (显示为角度，存储为弧度)
        rot_group = QGroupBox("旋转 (Rotation)")
        rot_form = QFormLayout()
        self.rot_x = self._make_spin(-360, 360, 1, lambda v: self._on_prop_changed())
        self.rot_y = self._make_spin(-360, 360, 1, lambda v: self._on_prop_changed())
        self.rot_z = self._make_spin(-360, 360, 1, lambda v: self._on_prop_changed())
        rot_form.addRow("X:", self.rot_x)
        rot_form.addRow("Y:", self.rot_y)
        rot_form.addRow("Z:", self.rot_z)
        rot_group.setLayout(rot_form)
        self.prop_layout.addWidget(rot_group)

        # Scale
        scale_group = QGroupBox("缩放 (Scale)")
        scale_form = QFormLayout()
        self.scale_x = self._make_spin(-100, 100, 3, lambda v: self._on_prop_changed())
        self.scale_y = self._make_spin(-100, 100, 3, lambda v: self._on_prop_changed())
        self.scale_z = self._make_spin(-100, 100, 3, lambda v: self._on_prop_changed())
        scale_form.addRow("X:", self.scale_x)
        scale_form.addRow("Y:", self.scale_y)
        scale_form.addRow("Z:", self.scale_z)
        scale_group.setLayout(scale_form)
        self.prop_layout.addWidget(scale_group)

        # 层级信息
        hier_group = QGroupBox("层级关系")
        hier_form = QFormLayout()
        self.prop_parent = QLabel("-")
        self.prop_child = QLabel("-")
        self.prop_next = QLabel("-")
        self.prop_prev = QLabel("-")
        hier_form.addRow("父级:", self.prop_parent)
        hier_form.addRow("子级:", self.prop_child)
        hier_form.addRow("下一个兄弟:", self.prop_next)
        hier_form.addRow("上一个兄弟:", self.prop_prev)
        hier_group.setLayout(hier_form)
        self.prop_layout.addWidget(hier_group)

        # Unk3C
        unk_group = QGroupBox("其他")
        unk_form = QFormLayout()
        self.unk3c_spin = QSpinBox()
        self.unk3c_spin.setRange(-99999, 99999)
        self.unk3c_spin.valueChanged.connect(lambda v: self._on_prop_changed())
        unk_form.addRow("Unk3C:", self.unk3c_spin)
        unk_group.setLayout(unk_form)
        self.prop_layout.addWidget(unk_group)

        # 操作按钮
        btn_group = QGroupBox("操作")
        btn_layout = QVBoxLayout()
        self.btn_add = QPushButton("添加骨骼")
        self.btn_add.clicked.connect(self._add_bone_dialog)
        self.btn_dup = QPushButton("复制骨骼")
        self.btn_dup.clicked.connect(self._duplicate_bone)
        self.btn_del = QPushButton("删除骨骼")
        self.btn_del.clicked.connect(self._delete_bone)
        btn_layout.addWidget(self.btn_add)
        btn_layout.addWidget(self.btn_dup)
        btn_layout.addWidget(self.btn_del)
        btn_group.setLayout(btn_layout)
        self.prop_layout.addWidget(btn_group)

        self.prop_layout.addStretch()

        scroll.setWidget(panel)
        dock.setWidget(scroll)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)

        # 属性面板默认隐藏
        self._set_prop_enabled(False)

    def _make_spin(self, min_v, max_v, decimals, callback):
        spin = QDoubleSpinBox()
        spin.setRange(min_v, max_v)
        spin.setDecimals(decimals)
        spin.setSingleStep(0.1)
        spin.valueChanged.connect(callback)
        return spin

    def _set_prop_enabled(self, enabled):
        for w in [self.trans_x, self.trans_y, self.trans_z,
                   self.rot_x, self.rot_y, self.rot_z,
                   self.scale_x, self.scale_y, self.scale_z,
                   self.unk3c_spin]:
            w.setEnabled(enabled)
        self.btn_dup.setEnabled(enabled)
        self.btn_del.setEnabled(enabled)

    def _setup_menus(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("文件(&F)")
        open_action = QAction("打开(&O)...", self)
        open_action.setShortcut(QKeySequence.Open)
        open_action.triggered.connect(self._open_file)
        file_menu.addAction(open_action)

        file_menu.addSeparator()

        open_flver_action = QAction("打开 FLVER/DCX(&L)...", self)
        open_flver_action.triggered.connect(self._open_flver_file)
        file_menu.addAction(open_flver_action)

        open_anibnd_action = QAction("打开 ANIBND(&B)...", self)
        open_anibnd_action.triggered.connect(self._open_anibnd_file)
        file_menu.addAction(open_anibnd_action)

        file_menu.addSeparator()

        save_action = QAction("保存(&S)", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self._save_file)
        file_menu.addAction(save_action)

        save_as_action = QAction("另存为(&A)...", self)
        save_as_action.setShortcut("Ctrl+Shift+S")
        save_as_action.triggered.connect(self._save_as_file)
        file_menu.addAction(save_as_action)

        file_menu.addSeparator()

        view_hkx_action = QAction("查看 HKX 骨架(&K)...", self)
        view_hkx_action.triggered.connect(self._view_hkx_file)
        file_menu.addAction(view_hkx_action)

        load_anim_action = QAction("加载 HKX 动画(&M)...", self)
        load_anim_action.triggered.connect(self._load_animation_file)
        file_menu.addAction(load_anim_action)

        import_hkx_action = QAction("导入 HKX 骨骼(&H)...", self)
        import_hkx_action.setShortcut("Ctrl+H")
        import_hkx_action.triggered.connect(self._import_hkx)
        file_menu.addAction(import_hkx_action)

        file_menu.addSeparator()
        exit_action = QAction("退出(&X)", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        edit_menu = menubar.addMenu("编辑(&E)")
        undo_action = QAction("撤销(&U)", self)
        undo_action.setShortcut("Ctrl+Z")
        undo_action.triggered.connect(self._undo)
        edit_menu.addAction(undo_action)

        redo_action = QAction("重做(&R)", self)
        redo_action.setShortcut("Ctrl+Y")
        redo_action.triggered.connect(self._redo)
        edit_menu.addAction(redo_action)

        view_menu = menubar.addMenu("视图(&V)")
        octa_action = QAction("八面体显示", self)
        octa_action.setCheckable(True)
        octa_action.setChecked(True)
        octa_action.triggered.connect(lambda v: setattr(self.viewport, 'show_octahedral', v) or self.viewport.update())
        view_menu.addAction(octa_action)

        stick_action = QAction("连线显示", self)
        stick_action.setCheckable(True)
        stick_action.setChecked(True)
        stick_action.triggered.connect(lambda v: setattr(self.viewport, 'show_sticks', v) or self.viewport.update())
        view_menu.addAction(stick_action)

        grid_action = QAction("网格显示", self)
        grid_action.setCheckable(True)
        grid_action.setChecked(True)
        grid_action.triggered.connect(lambda v: setattr(self.viewport, 'show_grid', v) or self.viewport.update())
        view_menu.addAction(grid_action)

    def _setup_toolbar(self):
        toolbar = QToolBar("工具")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        # 打开按钮加粗显示
        open_btn = QAction("📂 打开...", self)
        open_btn.setShortcut("Ctrl+O")
        open_btn.triggered.connect(self._open_file)
        toolbar.addAction(open_btn)

        view_hkx_btn = QAction("🦴 查看HKX", self)
        view_hkx_btn.triggered.connect(self._view_hkx_file)
        toolbar.addAction(view_hkx_btn)

        anim_btn = QAction("🎬 动画", self)
        anim_btn.triggered.connect(self._load_animation_file)
        toolbar.addAction(anim_btn)

        save_btn = QAction("💾 保存", self)
        save_btn.setShortcut("Ctrl+S")
        save_btn.triggered.connect(self._save_file)
        toolbar.addAction(save_btn)

        import_hkx_btn = QAction("📥 导入HKX", self)
        import_hkx_btn.setShortcut("Ctrl+H")
        import_hkx_btn.triggered.connect(self._import_hkx)
        toolbar.addAction(import_hkx_btn)

        toolbar.addSeparator()

        # 操作模式
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["移动 (Translate)", "旋转 (Rotate)", "缩放 (Scale)"])
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        toolbar.addWidget(QLabel(" 模式: "))
        toolbar.addWidget(self.mode_combo)

        toolbar.addSeparator()

        # 骨骼大小
        toolbar.addWidget(QLabel(" 骨骼大小: "))
        self.size_slider = QSlider(Qt.Horizontal)
        self.size_slider.setRange(1, 50)
        self.size_slider.setValue(10)
        self.size_slider.valueChanged.connect(self._on_size_changed)
        toolbar.addWidget(self.size_slider)

        # 恢复视角
        reset_view = QAction("重置视角", self)
        reset_view.triggered.connect(self._reset_view)
        toolbar.addAction(reset_view)

    def _on_mode_changed(self, idx):
        self.viewport.set_drag_mode(idx + 1)

    def _set_toolbar_mode(self, idx):
        """从视口快捷键同步工具栏下拉框"""
        self.mode_combo.blockSignals(True)
        self.mode_combo.setCurrentIndex(idx)
        self.mode_combo.blockSignals(False)
        self.viewport.set_drag_mode(idx + 1)

    def _on_size_changed(self, val):
        self.viewport.bone_size = val / 10.0
        self.viewport.update()

    def _reset_view(self):
        self.viewport.cam_azimuth = 45
        self.viewport.cam_elevation = 30
        self.viewport.cam_dist = 50
        if self.bones:
            max_ext = 10.0
            for b in self.bones:
                p = b.get_world_position(self.bones)
                d = np.linalg.norm(p)
                if d > max_ext:
                    max_ext = d
            self.viewport.cam_dist = max(max_ext * 2.5, 10)
            self.viewport.cam_target = [0, 0, 0]
        self.viewport.update()

    # ---- 文件操作 ----

    def _open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开骨骼文件", "",
            "JSON 文件 (*.json);;所有文件 (*)")
        if not path:
            return
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, list):
                self.bones = [BoneData(item) for item in data]
            elif isinstance(data, dict) and "bones" in data:
                self.bones = [BoneData(item) for item in data["bones"]]
            else:
                raise ValueError("不支持的 JSON 格式")

            self.current_file = path
            # 清除旧的 HKX 叠加和动画（新模型要重新导入）
            self.viewport.reset_pose()
            self.viewport.hkx_bones = []
            self.viewport.hkx_name_to_idx = {}
            self.viewport.anim_frames = None
            self.viewport.anim_num_frames = 0
            self.viewport.anim_frame_idx = 0
            self.viewport.anim_playing = False
            self.viewport.anim_timer.stop()
            self.viewport.anim_saved_hkx = None
            self.viewport.anim_saved_flver = None
            self.viewport._flver_to_hkx = {}
            self.viewport.anim_flver_applied = False
            self.viewport.show_hkx_overlay = False
            self._rebuild_tree()
            self.viewport.load_bones(self.bones)
            self.undo_stack.clear()
            self.redo_stack.clear()
            if self.bones:
                self._set_prop_enabled(True)
            self.statusBar().showMessage(f"已加载: {path} ({len(self.bones)} 骨骼)")

        except Exception as e:
            QMessageBox.critical(self, "打开失败", str(e))

    def _open_flver_file(self):
        """打开 FLVER/DCX 二进制文件提取骨骼"""
        path, _ = QFileDialog.getOpenFileName(
            self, "打开 FLVER/DCX 文件", "",
            "所有支持的模型 (*.flver *.dcx *.hkx);;FLVER 文件 (*.flver);;DCX 文件 (*.dcx);;所有文件 (*)")
        if not path:
            return
        try:
            import sys
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from flver_parser import extract_flver_bones
            print(f"[FLVER] Loading: {path}")
            data = extract_flver_bones(path)
            bones = [BoneData(item) for item in data['bones']]
            self.current_file = path
            # 清除旧的 HKX 叠加和动画（新模型要重新导入）
            self.viewport.reset_pose()
            self.viewport.hkx_bones = []
            self.viewport.hkx_name_to_idx = {}
            self.viewport.anim_frames = None
            self.viewport.anim_num_frames = 0
            self.viewport.anim_frame_idx = 0
            self.viewport.anim_playing = False
            self.viewport.anim_timer.stop()
            self.viewport.anim_saved_hkx = None
            self.viewport.anim_saved_flver = None
            self.viewport._flver_to_hkx = {}
            self.viewport.anim_flver_applied = False
            self.viewport.show_hkx_overlay = False

            self.bones = bones
            self._rebuild_tree()
            self.viewport.load_bones(self.bones)
            self.undo_stack.clear()
            self.redo_stack.clear()
            if self.bones:
                self._set_prop_enabled(True)
            self.statusBar().showMessage(
                f"已加载: {os.path.basename(path)} ({len(bones)} 骨骼, {data.get('num_meshes',0)} 网格)")
        except ImportError:
            QMessageBox.critical(self, "缺少模块",
                "缺少 flver_parser.py 模块\n请确保文件在编辑器目录下")
        except Exception as e:
            import traceback
            QMessageBox.critical(self, "FLVER 加载失败",
                str(e) + "\n" + traceback.format_exc())

    def _open_anibnd_file(self):
        """打开 ANIBND 并选择加载动画"""
        path, _ = QFileDialog.getOpenFileName(
            self, "打开 ANIBND 文件", "",
            "所有支持的动画包 (*.anibnd *.anibnd.bak);;ANIBND 文件 (*.anibnd);;备份文件 (*.anibnd.bak);;所有文件 (*)")
        if not path:
            return
        try:
            from flver_parser import list_anibnd_entries, extract_anibnd_skeleton, extract_anibnd_anim
            entries_data = list_anibnd_entries(path)
            entries = entries_data['entries']

            # Filter HKX files
            hkx_entries = [(e['name'], e['size']) for e in entries
                           if e['name'].endswith('.hkx')]
            skel_entry = next((e for e in entries if e['name'].endswith('skeleton.hkx')), None)
            anim_entries = [e for e in entries if e['name'].endswith('.hkx')
                           and not e['name'].endswith('skeleton.hkx')]

            # Show dialog
            dialog = QDialog(self)
            dialog.setWindowTitle(f"ANIBND 动画 — {os.path.basename(path)}")
            dialog.resize(600, 400)
            layout = QVBoxLayout(dialog)

            # Info
            layout.addWidget(QLabel(f"共 {len(entries)} 个条目 • 骨架: {'已加载' if skel_entry else '无'} • 动画: {len(anim_entries)} 个"))
            layout.addWidget(QLabel("选择动画加载（选中骨架 + 一个动画 HKX）："))

            # List
            list_widget = QListWidget()
            if skel_entry:
                item = QListWidgetItem(f"🦴 skeleton.hkx ({skel_entry['size']:,} bytes)")
                item.setData(Qt.UserRole, ('skel', skel_entry['name']))
                list_widget.addItem(item)
            for e in anim_entries:
                name = os.path.basename(e['name'])
                item = QListWidgetItem(f"🎬 {name} ({e['size']:,} bytes)")
                item.setData(Qt.UserRole, ('anim', e['name']))
                list_widget.addItem(item)
            layout.addWidget(list_widget)

            # Buttons
            btn_box = QDialogButtonBox()
            load_all_btn = QPushButton("加载骨架 + 全部动画")
            load_all_btn.clicked.connect(dialog.accept)
            load_sel_btn = QPushButton("加载选中动画")
            load_sel_btn.clicked.connect(lambda: setattr(dialog, '_mode', 'selected') or dialog.accept())
            cancel_btn = QPushButton("取消")
            cancel_btn.clicked.connect(dialog.reject)
            btn_box.addButton(load_all_btn, QDialogButtonBox.AcceptRole)
            btn_box.addButton(load_sel_btn, QDialogButtonBox.AcceptRole)
            btn_box.addButton(cancel_btn, QDialogButtonBox.RejectRole)
            layout.addWidget(btn_box)

            dialog._mode = 'all'

            if dialog.exec_() != QDialog.Accepted:
                return

            selected_items = list_widget.selectedItems()
            mode = getattr(dialog, '_mode', 'all')

            # Always extract skeleton
            skel_path = os.path.join(os.path.dirname(path), 'skeleton.hkx')
            extract_anibnd_skeleton(path, skel_path)

            # Determine which animations to load
            anims_to_load = []
            if mode == 'all' or not selected_items:
                anims_to_load = [(e['name'], os.path.basename(e['name'])) for e in anim_entries]
            else:
                for item in selected_items:
                    typ, entry_name = item.data(Qt.UserRole)
                    if typ == 'anim':
                        anims_to_load.append((entry_name, os.path.basename(entry_name)))

            # Extract animations to temp
            anim_paths = []
            for full_name, short_name in anims_to_load:
                out_path = os.path.join(os.path.dirname(path), short_name)
                extract_anibnd_anim(path, full_name, out_path)
                anim_paths.append(out_path)

            # Load skeleton as HKX overlay
            if skel_path and os.path.exists(skel_path):
                from hkx_parser import parse_hkx_skeleton
                hkx_data = parse_hkx_skeleton(skel_path)
                self.viewport.load_hkx_bones(hkx_data)
                self.viewport.show_hkx_overlay = True

            # Load first animation
            if anim_paths:
                from hkx_parser import parse_hkx_skeleton
                anim_data = parse_hkx_skeleton(anim_paths[0], extract_anim=True)
                anim = anim_data.get('animation')
                if anim:
                    self.viewport.load_animation(anim['frames'])
                    self.viewport.play_anim(True)

            self.statusBar().showMessage(
                f"ANIBND 已加载: {len(anim_paths)} 动画, 骨架从 {os.path.basename(skel_path)}")

        except ImportError:
            QMessageBox.critical(self, "缺少模块",
                "缺少 flver_parser.py 或 hkx_parser.py 模块")
        except Exception as e:
            import traceback
            QMessageBox.critical(self, "ANIBND 加载失败",
                str(e) + "\n" + traceback.format_exc())

    def _view_hkx_file(self):
        """独立查看 HKX 骨架，不依赖 FLVER"""
        path, _ = QFileDialog.getOpenFileName(
            self, "查看 HKX 骨架", "",
            "HKX 文件 (*.hkx);;所有文件 (*)")
        if not path:
            return
        try:
            from hkx_parser import parse_hkx_skeleton
            hkx_data = parse_hkx_skeleton(path)
            hkx_bones = hkx_data['bones']

            # 将 HKX 骨骼转换为 BoneData（保留旋转，显示真正的 HKX 骨架形状）
            bones = []
            for b in hkx_bones:
                bone = BoneData()
                bone.name = b['name']
                bone.parent_index = b['parent_index']
                bone.translation = b['position'][:3]
                qx, qy, qz, qw = b['rotation']
                rx, ry, rz = quat_to_euler_xyz(qx, qy, qz, qw)
                bone.rotation = [rx, ry, rz]
                bone.scale = [1.0, 1.0, 1.0]
                bone.child_index = -1
                bone.next_sibling_index = -1
                bone.previous_sibling_index = -1
                bones.append(bone)

            self.bones = bones
            self.current_file = None  # 不关联文件路径（实际上是 HKX 原始数据）
            self.undo_stack.clear()
            self.redo_stack.clear()

            # 重建树形
            self._rebuild_tree()
            self.viewport.load_bones(self.bones)
            # 清除 HKX 叠加显示（当前主骨架已包含 HKX）
            self.viewport.hkx_bones = []
            self.viewport.show_hkx_overlay = False

            if self.bones:
                self._set_prop_enabled(True)
            self.statusBar().showMessage(
                f"HKX 骨架已加载: {path} ({len(self.bones)} 骨骼，含旋转)")

        except ImportError:
            QMessageBox.critical(self, "解析失败",
                "缺少 HKX 解析模块 hkx_parser.py\n请确保文件在编辑器目录下")
        except Exception as e:
            QMessageBox.critical(self, "解析失败", str(e))

    def _load_animation_file(self):
        """加载 HKX 动画并播放"""
        path, _ = QFileDialog.getOpenFileName(
            self, "加载 HKX 动画", "",
            "HKX 文件 (*.hkx);;所有文件 (*)")
        if not path:
            return
        try:
            from hkx_parser import parse_hkx_skeleton
            data = parse_hkx_skeleton(path, extract_anim=True)
            
            anim = data.get('animation')
            if not anim:
                QMessageBox.information(self, "提示", "该文件不包含动画数据")
                return
            
            frames = anim['frames']
            track_to_bone = anim.get('track_to_bone')
            self.viewport.load_animation(frames)
            self.viewport.play_anim(True)
            
            info = f"动画已加载: {len(frames)}帧 x {anim['num_tracks']}轨道, {anim['duration']}秒"
            if track_to_bone:
                info += f", {len(track_to_bone)}个骨骼映射"
            self.statusBar().showMessage(info)
            
        except ImportError as e:
            QMessageBox.critical(self, "解析失败", str(e))
        except Exception as e:
            import traceback
            QMessageBox.critical(self, "动画加载失败", str(e) + "\n" + traceback.format_exc())

    def _save_file(self):
        """保存骨骼文件 — 始终弹出选择路径的对话框"""
        self._save_as_file()

    def _save_as_file(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "保存骨骼文件", "", "JSON 文件 (*.json);;所有文件 (*)")
        if path:
            self.current_file = path
            self._do_save(path)

    def _do_save(self, path):
        try:
            # 保存前重建 child/sibling 链接，确保一致性
            self._rebuild_hierarchy()
            data = [b.to_dict() for b in self.bones]
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self.statusBar().showMessage(f"已保存: {path}")
        except Exception as e:
            QMessageBox.critical(self, "保存失败", str(e))

    # ---- 骨骼树 ----

    def _rebuild_tree(self):
        self.bone_tree.clear()
        if not self.bones:
            return

        # 找到根骨骼 (parent = -1)
        items = {}
        for i, bone in enumerate(self.bones):
            item = QTreeWidgetItem()
            item.setText(0, bone.name)
            item.setText(1, str(i))
            item.setData(0, Qt.UserRole, i)
            items[i] = item

        for i, bone in enumerate(self.bones):
            if bone.parent_index >= 0 and bone.parent_index in items:
                items[bone.parent_index].addChild(items[i])
            else:
                self.bone_tree.addTopLevelItem(items[i])

        self.bone_tree.expandAll()

    def _filter_tree(self, text):
        root = self.bone_tree.invisibleRootItem()
        for i in range(root.childCount()):
            self._filter_node(root.child(i), text)

    def _filter_node(self, item, text):
        visible = not text or text.lower() in item.text(0).lower()
        child_visible = False
        for i in range(item.childCount()):
            if self._filter_node(item.child(i), text):
                child_visible = True
        item.setHidden(not (visible or child_visible))
        return visible or child_visible

    def _on_tree_clicked(self, item, col):
        idx = item.data(0, Qt.UserRole)
        if idx is not None and 0 <= idx < len(self.bones):
            self.viewport.selected_index = idx
            self._update_property_panel(idx)
            self.viewport.update()

    def _on_bone_selected(self, idx):
        """3D 视口中选择骨骼的回调"""
        self._update_property_panel(idx)
        # 在树中选中对应项
        self._select_tree_item(idx)

    def _select_tree_item(self, idx):
        root = self.bone_tree.invisibleRootItem()
        self._find_and_select(root, idx)

    def _find_and_select(self, parent, idx):
        for i in range(parent.childCount()):
            child = parent.child(i)
            if child.data(0, Qt.UserRole) == idx:
                self.bone_tree.setCurrentItem(child)
                return True
            if self._find_and_select(child, idx):
                return True
        return False

    # ---- 属性面板 ----

    def _update_property_panel(self, idx):
        if idx < 0 or idx >= len(self.bones):
            self._set_prop_enabled(False)
            return
        bone = self.bones[idx]
        self.prop_name.setText(bone.name)
        self.prop_index.setText(str(idx))

        # 阻断信号避免触发回调
        for w in [self.trans_x, self.trans_y, self.trans_z,
                   self.rot_x, self.rot_y, self.rot_z,
                   self.scale_x, self.scale_y, self.scale_z,
                   self.unk3c_spin]:
            w.blockSignals(True)

        self.trans_x.setValue(bone.translation[0])
        self.trans_y.setValue(bone.translation[1])
        self.trans_z.setValue(bone.translation[2])
        # 弧度→角度显示
        self.rot_x.setValue(math.degrees(bone.rotation[0]))
        self.rot_y.setValue(math.degrees(bone.rotation[1]))
        self.rot_z.setValue(math.degrees(bone.rotation[2]))
        self.scale_x.setValue(bone.scale[0])
        self.scale_y.setValue(bone.scale[1])
        self.scale_z.setValue(bone.scale[2])
        self.unk3c_spin.setValue(bone.unk3c)

        for w in [self.trans_x, self.trans_y, self.trans_z,
                   self.rot_x, self.rot_y, self.rot_z,
                   self.scale_x, self.scale_y, self.scale_z,
                   self.unk3c_spin]:
            w.blockSignals(False)

        # 层级关系
        def bone_name(i):
            return self.bones[i].name if 0 <= i < len(self.bones) else "-"
        self.prop_parent.setText(bone_name(bone.parent_index))
        self.prop_child.setText(bone_name(bone.child_index))
        self.prop_next.setText(bone_name(bone.next_sibling_index))
        self.prop_prev.setText(bone_name(bone.previous_sibling_index))

        self._set_prop_enabled(True)

    def _on_prop_changed(self):
        idx = self.viewport.selected_index
        if idx < 0 or idx >= len(self.bones):
            return
        # 保存撤销状态
        self._save_undo()
        bone = self.bones[idx]
        old = [bone.translation.copy(), bone.rotation.copy(), bone.scale.copy()]
        bone.translation = [self.trans_x.value(), self.trans_y.value(), self.trans_z.value()]
        # 角度→弧度存储
        bone.rotation = [math.radians(self.rot_x.value()), math.radians(self.rot_y.value()), math.radians(self.rot_z.value())]
        bone.scale = [self.scale_x.value(), self.scale_y.value(), self.scale_z.value()]
        bone.unk3c = self.unk3c_spin.value()
        self.viewport.update()

    def _on_bone_changed(self, idx):
        """3D 拖拽后的回调"""
        self._update_property_panel(idx)

    # ---- 骨骼操作 ----

    def _save_undo(self):
        state = [b.clone() for b in self.bones]
        self.undo_stack.append(state)
        if len(self.undo_stack) > self.max_undo:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append([b.clone() for b in self.bones])
        self.bones = self.undo_stack.pop()
        self._rebuild_tree()
        self.viewport.load_bones(self.bones)
        if self.viewport.selected_index >= 0:
            self._update_property_panel(self.viewport.selected_index)

    def _redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append([b.clone() for b in self.bones])
        self.bones = self.redo_stack.pop()
        self._rebuild_tree()
        self.viewport.load_bones(self.bones)
        if self.viewport.selected_index >= 0:
            self._update_property_panel(self.viewport.selected_index)

    def _add_bone_dialog(self):
        name, ok = QInputDialog.getText(self, "添加骨骼", "骨骼名称:")
        if not ok or not name:
            return
        self._save_undo()
        bone = BoneData()
        bone.name = name
        if self.bones:
            # 默认挂到根
            bone.parent_index = 0
        self.bones.append(bone)
        self._rebuild_tree()
        self.viewport.load_bones(self.bones)

    def _duplicate_bone(self):
        idx = self.viewport.selected_index
        if idx < 0:
            return
        self._save_undo()
        bone = self.bones[idx].clone()
        bone.name += "_copy"
        self.bones.append(bone)
        self._rebuild_tree()
        self.viewport.load_bones(self.bones)

    def _delete_bone(self):
        idx = self.viewport.selected_index
        if idx < 0:
            return
        reply = QMessageBox.question(self, "确认", f"确定删除骨骼 '{self.bones[idx].name}'?",
                                     QMessageBox.Yes | QMessageBox.No)
        if reply == QMessageBox.No:
            return
        self._save_undo()
        self.bones.pop(idx)
        self.viewport.selected_index = -1
        self._rebuild_tree()
        self.viewport.load_bones(self.bones)
        self._set_prop_enabled(False)

    # ---- HKX 导入 ----

    def _import_hkx(self):
        """导入 HKX 骨骼文件并同步到当前骨骼列表"""
        if not self.bones:
            QMessageBox.warning(self, "提示", "请先打开一个 FLVER 骨骼文件")
            return

        path, _ = QFileDialog.getOpenFileName(
            self, "选择 HKX 文件", "",
            "HKX 文件 (*.hkx);;所有文件 (*)")
        if not path:
            return

        # Use soulstruct-havok based parser
        try:
            from hkx_parser import parse_hkx_skeleton
        except ImportError:
            QMessageBox.critical(self, "解析失败",
                "缺少 HKX 解析模块 hkx_parser.py\n请确保文件在编辑器目录下")
            return

        try:
            hkx_data = parse_hkx_skeleton(path)
        except Exception as e:
            QMessageBox.critical(self, "解析失败", str(e))
            return

        hkx_bones = hkx_data['bones']
        self.statusBar().showMessage(
            f"HKX 解析成功: {hkx_data['num_bones']} 根骨骼")

        # 在 3D 视口中叠加显示 HKX 骨骼
        self.viewport.load_hkx_bones(hkx_data)
        self.viewport.show_hkx_overlay = True

        # 缓存到实例，供同步/添加复用
        self._hkx_bones = hkx_bones
        self._hkx_name_to_idx = {b['name']: i for i, b in enumerate(hkx_bones)}
        self._flver_name_to_idx = {b.name: i for i, b in enumerate(self.bones)}

        # 选择操作
        from PyQt5.QtWidgets import QDialog, QVBoxLayout, QPushButton, QLabel
        orphans = self._detect_orphans()
        choice = QDialog(self)
        choice.setWindowTitle("HKX 骨骼操作")
        choice.setMinimumWidth(320)
        cl = QVBoxLayout(choice)
        cl.addWidget(QLabel(
            f"HKX 解析成功: {hkx_data['num_bones']} 根骨骼\n"
            f"当前 FLVER: {len(self.bones)} 根骨骼\n"
            f"匹配: {self._count_matched()}  "
            f"HKX独有: {self._count_hkx_only()}  "
            f"FLVER独有: {self._count_flver_only()}\n"
            f"孤立骨骼 (无父子关系): {len(orphans)}"))
        fix_btn = QPushButton(f"🔗 修复孤立骨骼层级 ({len(orphans)})")
        fix_btn.setToolTip("根据 HKX 层级关系修复 FLVER 中孤立骨骼的 ParentIndex")
        fix_btn.clicked.connect(lambda: choice.done(3))
        fix_btn.setEnabled(len(orphans) > 0)
        sync_btn = QPushButton("📐 同步匹配骨骼")
        sync_btn.clicked.connect(lambda: choice.done(1))
        add_btn = QPushButton("➕ 添加 HKX 独有骨骼")
        add_btn.clicked.connect(lambda: choice.done(2))
        cl.addWidget(fix_btn)
        cl.addWidget(sync_btn)
        cl.addWidget(add_btn)
        r = choice.exec_()
        if r == 3:
            self._do_fix_hierarchy()
        elif r == 1:
            self._do_sync_bones()
        elif r == 2:
            self._do_add_bones()

    def _count_matched(self):
        return sum(1 for b in self.bones if b.name in self._hkx_name_to_idx)

    def _count_hkx_only(self):
        return sum(1 for hb in self._hkx_bones
                   if hb['name'] not in self._flver_name_to_idx)

    def _count_flver_only(self):
        return sum(1 for b in self.bones
                   if b.name not in self._hkx_name_to_idx)

    def _get_matched(self):
        matched = []
        for i, fb in enumerate(self.bones):
            if fb.name in self._hkx_name_to_idx:
                matched.append((i, self._hkx_name_to_idx[fb.name], fb.name))
        return matched

    def _get_hkx_only(self):
        hkx_only = []
        for i, hb in enumerate(self._hkx_bones):
            if hb['name'] not in self._flver_name_to_idx:
                hkx_only.append((i, hb['name']))
        return hkx_only

    def _get_flver_only(self):
        flver_only = []
        for i, b in enumerate(self.bones):
            if b.name not in self._hkx_name_to_idx:
                flver_only.append((i, b.name))
        return flver_only

    def _detect_orphans(self):
        """检测孤立骨骼: parent_index == -1 且不是 index 0 (根骨骼),
        或者 parent_index >= 0 但实际不在任何骨骼的 child/sibling 链中"""
        orphans = []
        # 构建"被引用"集合: 所有出现在 child_index 或 next_sibling_index 中的骨骼
        referenced = set()
        for b in self.bones:
            if b.child_index >= 0:
                referenced.add(b.child_index)
            if b.next_sibling_index >= 0:
                referenced.add(b.next_sibling_index)
        for i, b in enumerate(self.bones):
            if i == 0:
                continue  # 根骨骼不算孤立
            if b.parent_index == -1 and i not in referenced:
                orphans.append(i)
            elif b.parent_index >= 0 and b.parent_index < len(self.bones):
                # parent_index 指向某个骨骼，但没被 child/sibling 链引用
                # 且 parent 的 child 链里找不到自己
                parent = self.bones[b.parent_index]
                found = False
                # 遍历 parent 的 child 链
                ci = parent.child_index
                visited = set()
                while ci >= 0 and ci < len(self.bones) and ci not in visited:
                    visited.add(ci)
                    if ci == i:
                        found = True
                        break
                    ci = self.bones[ci].next_sibling_index
                if not found:
                    orphans.append(i)
        return orphans

    def _do_fix_hierarchy(self):
        """根据 HKX 层级修复 FLVER 孤立骨骼的 ParentIndex"""
        orphans = self._detect_orphans()
        if not orphans:
            QMessageBox.information(self, "提示", "没有孤立骨骼需要修复")
            return

        flver_name_map = {b.name: i for i, b in enumerate(self.bones)}
        fixes = []
        no_hkx_match = []
        for oi in orphans:
            fb = self.bones[oi]
            if fb.name not in self._hkx_name_to_idx:
                no_hkx_match.append((oi, fb.name))
                continue
            hi = self._hkx_name_to_idx[fb.name]
            hb = self._hkx_bones[hi]
            hpi = hb['parent_index']
            if hpi < 0 or hpi >= len(self._hkx_bones):
                no_hkx_match.append((oi, fb.name))
                continue
            parent_name = self._hkx_bones[hpi]['name']
            if parent_name in flver_name_map:
                new_parent = flver_name_map[parent_name]
                fixes.append((oi, fb.name, new_parent, parent_name))
            else:
                no_hkx_match.append((oi, f"{fb.name} (父 {parent_name} 不在FLVER)"))

        if not fixes:
            QMessageBox.information(self, "提示",
                f"没有可修复的孤立骨骼\n"
                f"无法匹配 HKX: {len(no_hkx_match)}")
            return

        # 显示修复预览对话框
        from PyQt5.QtWidgets import QDialog, QVBoxLayout, QLabel, QListWidget, \
            QListWidgetItem, QDialogButtonBox, QCheckBox
        dlg = QDialog(self)
        dlg.setWindowTitle("修复孤立骨骼层级")
        dlg.setMinimumSize(550, 450)
        layout = QVBoxLayout(dlg)
        layout.addWidget(QLabel(
            f"将根据 HKX 层级修复以下 {len(fixes)} 根孤立骨骼的 ParentIndex:"))

        select_all = QCheckBox("全选/取消全选")
        select_all.setChecked(True)
        layout.addWidget(select_all)

        fix_list = QListWidget()
        for oi, name, new_parent, parent_name in fixes:
            old_parent = self.bones[oi].parent_index
            old_name = self.bones[old_parent].name if 0 <= old_parent < len(self.bones) else "(无)"
            text = f"{name}  :  {old_name} → {parent_name}"
            item = QListWidgetItem(text)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, (oi, new_parent))
            item.setToolTip(f"当前 ParentIndex={old_parent} ({old_name})\n修复为 {new_parent} ({parent_name})")
            fix_list.addItem(item)
        layout.addWidget(fix_list)

        if no_hkx_match:
            layout.addWidget(QLabel(f"以下 {len(no_hkx_match)} 根孤立骨骼在 HKX 中无匹配 (无法修复):"))
            no_match_list = QListWidget()
            no_match_list.setMaximumHeight(100)
            for oi, name in no_hkx_match:
                no_match_list.addItem(f"[{oi}] {name}")
            layout.addWidget(no_match_list)

        def toggle_all(state):
            check = Qt.Checked if state == Qt.Checked else Qt.Unchecked
            for i in range(fix_list.count()):
                fix_list.item(i).setCheckState(check)
        select_all.stateChanged.connect(toggle_all)

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(dlg.accept)
        btn_box.rejected.connect(dlg.reject)
        layout.addWidget(btn_box)

        if dlg.exec_() != QDialog.Accepted:
            return

        self._save_undo()
        fixed_count = 0
        for i in range(fix_list.count()):
            item = fix_list.item(i)
            if item.checkState() == Qt.Checked:
                oi, new_parent = item.data(Qt.UserRole)
                self.bones[oi].parent_index = new_parent
                fixed_count += 1

        # 重建完整的 child/sibling 链接
        self._rebuild_hierarchy()
        self._rebuild_tree()
        self.viewport.load_bones(self.bones)
        self.statusBar().showMessage(f"层级修复完成: {fixed_count} 根骨骼")

    def _rebuild_hierarchy(self):
        """根据 parent_index 重建 child_index, next_sibling_index, previous_sibling_index"""
        for b in self.bones:
            b.child_index = -1
            b.next_sibling_index = -1
            b.previous_sibling_index = -1

        # 按 parent 分组 (保持原始顺序)
        children_of = {}
        for i, b in enumerate(self.bones):
            pi = b.parent_index
            if pi < 0:
                continue
            if pi not in children_of:
                children_of[pi] = []
            children_of[pi].append(i)

        for pi, children in children_of.items():
            self.bones[pi].child_index = children[0]
            for j in range(len(children)):
                ci = children[j]
                if j > 0:
                    self.bones[ci].previous_sibling_index = children[j - 1]
                if j < len(children) - 1:
                    self.bones[ci].next_sibling_index = children[j + 1]

    def _do_sync_bones(self):
        """同步匹配骨骼"""
        matched = self._get_matched()
        if not matched:
            QMessageBox.information(self, "提示", "没有匹配的骨骼")
            return
        dlg = HkxSyncDialog(self, matched, self.bones, self._hkx_bones)
        if dlg.exec_() == QDialog.Accepted:
            actions = dlg.get_actions()
            if not actions:
                return
            self._save_undo()
            synced_count = 0
            for action in actions:
                fi = action['flver_idx']
                hi = action['hkx_idx']
                mode = action.get('mode', 'full')
                hb = self._hkx_bones[hi]
                self._apply_hkx_transform(fi, hb, mode, self._hkx_bones)
                synced_count += 1
            self._rebuild_tree()
            self.viewport.load_bones(self.bones)
            self.statusBar().showMessage(f"同步完成: {synced_count} 根骨骼")

    def _do_add_bones(self):
        """添加 HKX 独有骨骼"""
        hkx_only = self._get_hkx_only()
        flver_only = self._get_flver_only()
        if not hkx_only:
            QMessageBox.information(self, "提示", "HKX 中没有独有骨骼可添加")
            return
        flver_name_map = {b.name: i for i, b in enumerate(self.bones)}
        dlg = HkxAddDialog(self, hkx_only, flver_only,
                           self._hkx_bones, flver_name_map)
        if dlg.exec_() == QDialog.Accepted:
            indices = dlg.get_selected()
            if not indices:
                return
            self._save_undo()
            flver_name_to_idx = {b.name: i for i, b in enumerate(self.bones)}
            added_count = 0
            for hi in indices:
                hb = self._hkx_bones[hi]
                new_bone = self._create_bone_from_hkx(
                    hb, self._hkx_bones, flver_name_to_idx, self.bones)
                self.bones.append(new_bone)
                flver_name_to_idx[new_bone.name] = len(self.bones) - 1
                added_count += 1
            # 重建完整的 child/sibling 链接
            self._rebuild_hierarchy()
            self._rebuild_tree()
            self.viewport.load_bones(self.bones)
            self.statusBar().showMessage(f"添加完成: {added_count} 根骨骼")

    def _apply_hkx_transform(self, flver_idx, hkx_bone, mode='full', all_hkx_bones=None):
        """将 HKX 骨骼的 Transform 应用到 FLVER 骨骼
        
        mode:
            'full' - 完整同步 (世界坐标 + 旋转 + 缩放)
            'position' - 仅同步世界坐标（不动旋转/缩放）
            'rotation_only' - 仅同步旋转（不动位置/缩放）
        """
        fb = self.bones[flver_idx]
        
        # 位置同步（full 和 position 模式都做世界坐标对齐）
        if mode in ('full', 'position'):
            if all_hkx_bones and fb.parent_index >= 0:
                hk_world = _hkx_world_pos(hkx_bone, all_hkx_bones)
                fb.translation = self._world_to_flver_local(
                    self.bones, fb.parent_index, hk_world)
            else:
                fb.translation = hkx_bone['position'][:3]
        
        # 旋转处理
        if mode in ('full', 'rotation_only'):
            qx, qy, qz, qw = hkx_bone['rotation']
            rx, ry, rz = quat_to_euler_xyz(qx, qy, qz, qw)
            fb.rotation = [rx, ry, rz]
        
        # 缩放 (仅完整模式)
        if mode == 'full':
            # HKX 可能有负缩放（镜像标记），FLVER 需要归一化
            fb.scale = [abs(s) for s in hkx_bone['scale'][:3]]

    def _compute_hkx_world_pos(self, hkx_bone, all_hkx_bones):
        """在 HKX 层级中计算骨骼的世界坐标（含 HKX 旋转）"""
        pos = np.array(hkx_bone['position'][:3], dtype=float)
        p = hkx_bone['parent_index']
        while p >= 0 and p < len(all_hkx_bones):
            pb = all_hkx_bones[p]
            # HKX 四元数 → 旋转矩阵
            qx, qy, qz, qw = pb['rotation']
            R = quat_to_matrix(qx, qy, qz, qw)
            # 应用父级变换: pos = R @ pos + translation
            pos = R @ pos + np.array(pb['position'][:3], dtype=float)
            p = pb['parent_index']
        return pos.tolist()

    def _world_to_flver_local(self, flver_bones, parent_idx, world_pos):
        """将世界坐标转换为 FLVER 父骨骼下的局部坐标（考虑父骨骼旋转/缩放）"""
        pos = np.array(world_pos, dtype=float)
        # 从根到父骨骼逐个逆变换
        ancestors = []
        idx = parent_idx
        while idx >= 0 and idx < len(flver_bones):
            ancestors.append(flver_bones[idx])
            idx = flver_bones[idx].parent_index
        ancestors.reverse()  # 根在前
        for p in ancestors:
            pos -= np.array(p.translation)
            R = euler_to_matrix(p.rotation[0], p.rotation[1], p.rotation[2], BoneData.ROTATION_ORDER)
            pos = R.T @ pos  # 逆旋转 = 转置
            s = p.scale
            pos = pos / [s[0], s[1], s[2]]
        return pos.tolist()

    def _create_bone_from_hkx(self, hkx_bone, all_hkx_bones, flver_name_map, flver_bones):
        """从 HKX 数据创建新的 BoneData 对象
        先算 HKX 世界坐标（含 HKX 旋转），再逆变换到 FLVER 父骨骼下的局部坐标。
        """
        bone = BoneData()
        bone.name = hkx_bone['name']
        # HKX 世界坐标（含全链四元数旋转）
        hkx_world = self._compute_hkx_world_pos(hkx_bone, all_hkx_bones)
        # 找 FLVER 父骨骼
        hpi = hkx_bone['parent_index']
        parent_in_flver = False
        if hpi >= 0 and hpi < len(all_hkx_bones):
            parent_name = all_hkx_bones[hpi]['name']
            if parent_name in flver_name_map:
                parent_idx = flver_name_map[parent_name]
                bone.parent_index = parent_idx
                parent_in_flver = True
        if not parent_in_flver:
            bone.parent_index = 0
        # 世界→FLVER局部（仅当父骨骼在 FLVER 中时）
        if parent_in_flver:
            bone.translation = self._world_to_flver_local(
                flver_bones, bone.parent_index, hkx_world)
        else:
            bone.translation = hkx_bone['position'][:3]
        # 旋转：带上 HKX 旋转（无顶点权重，不影响动画蒙皮）
        qx, qy, qz, qw = hkx_bone['rotation']
        rx, ry, rz = quat_to_euler_xyz(qx, qy, qz, qw)
        bone.rotation = [rx, ry, rz]
        # HKX 可能有负缩放（镜像标记），FLVER 需要归一化
        bone.scale = [abs(s) for s in hkx_bone['scale'][:3]]
        # 其他字段
        bone.child_index = -1
        bone.next_sibling_index = -1
        bone.previous_sibling_index = -1
        bone.bounding_box_min = [0, 0, 0]
        bone.bounding_box_max = [0, 0, 0]
        bone.unk3c = 0
        return bone


class HkxSyncDialog(QDialog):
    """HKX 骨骼同步对话框"""

    def __init__(self, parent, matched, flver_bones, hkx_bones):
        super().__init__(parent)
        self.setWindowTitle("同步匹配骨骼")
        self.setMinimumSize(600, 500)
        self.matched = matched  # list of (flver_idx, hkx_idx, name)
        self.flver_bones = flver_bones
        self.hkx_bones = hkx_bones
        self._actions = []
        self._sync_mode = 'full'
        
        # 预计算世界坐标差异
        self._world_diffs = {}
        for fi, hi, name in self.matched:
            fb = flver_bones[fi]
            hb = hkx_bones[hi]
            hk_w = _hkx_world_pos(hb, hkx_bones)
            fl_w = fb.get_world_position(flver_bones)
            self._world_diffs[name] = float(np.linalg.norm(np.array(hk_w) - np.array(fl_w)))
        
        self._setup_ui()
    def _setup_ui(self):
        layout = QVBoxLayout(self)

        # 统计信息
        info = QLabel(f"匹配骨骼: {len(self.matched)}")
        layout.addWidget(info)

        # 同步模式选择
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("同步模式:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("完整同步 (位置+旋转+缩放)", "full")
        self.mode_combo.addItem("仅同步位置 (世界坐标)", "position")
        self.mode_combo.addItem("仅同步旋转", "rotation_only")
        mode_layout.addWidget(self.mode_combo)
        mode_layout.addStretch()
        layout.addLayout(mode_layout)

        # 匹配骨骼列表
        self.sync_all_cb = QCheckBox("全选/取消全选")
        self.sync_all_cb.setChecked(True)
        self.sync_all_cb.stateChanged.connect(self._toggle_sync_all)
        layout.addWidget(self.sync_all_cb)

        self.matched_list = QListWidget()
        self.matched_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for fi, hi, name in self.matched:
            fb = self.flver_bones[fi]
            hb = self.hkx_bones[hi]
            wd = self._world_diffs.get(name, 0)
            display_name = f"{name}  [世界差: {wd:.3f}]"
            item = QListWidgetItem(display_name)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, (fi, hi))
            item.setToolTip(f"世界坐标差异: {wd:.3f}")
            self.matched_list.addItem(item)
        layout.addWidget(self.matched_list)

        # 详情
        self.matched_list.currentRowChanged.connect(self._on_matched_select)
        self.detail_label = QLabel("")
        self.detail_label.setWordWrap(True)
        self.detail_label.setStyleSheet("font-family: monospace; font-size: 11px;")
        layout.addWidget(self.detail_label)

        # Buttons
        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _toggle_sync_all(self, state):
        check = Qt.Checked if state == Qt.Checked else Qt.Unchecked
        for i in range(self.matched_list.count()):
            self.matched_list.item(i).setCheckState(check)

    def _on_matched_select(self, row):
        if row < 0:
            self.detail_label.setText("")
            return
        fi, hi, name = self.matched[row]
        fb = self.flver_bones[fi]
        hb = self.hkx_bones[hi]
        qx, qy, qz, qw = hb['rotation']
        rx, ry, rz = quat_to_euler_xyz(qx, qy, qz, qw)
        flver_len = math.sqrt(sum(t*t for t in fb.translation))
        hkx_len = math.sqrt(sum(t*t for t in hb['position'][:3]))
        length_diff = abs(flver_len - hkx_len)
        world_diff = self._world_diffs.get(name, 0)
        flver_pos = fb.get_world_position(self.flver_bones)
        hkx_pos = _hkx_world_pos(hb, self.hkx_bones)
        
        text = (
            f"世界差异: {world_diff:.3f}\n"
            f"FLVER 世界: ({flver_pos[0]:.3f}, {flver_pos[1]:.3f}, {flver_pos[2]:.3f})\n"
            f"HKX   世界: ({hkx_pos[0]:.3f}, {hkx_pos[1]:.3f}, {hkx_pos[2]:.3f})\n"
            f"---\n"
            f"FLVER 局部: T({fb.translation[0]:.3f}, {fb.translation[1]:.3f}, {fb.translation[2]:.3f})  "
            f"R({math.degrees(fb.rotation[0]):.1f}°, {math.degrees(fb.rotation[1]):.1f}°, {math.degrees(fb.rotation[2]):.1f}°)  "
            f"长度={flver_len:.3f}\n"
            f"HKX   局部: T({hb['position'][0]:.3f}, {hb['position'][1]:.3f}, {hb['position'][2]:.3f})  "
            f"R({math.degrees(rx):.1f}°, {math.degrees(ry):.1f}°, {math.degrees(rz):.1f}°)  "
            f"长度={hkx_len:.3f}"
        )
        self.detail_label.setText(text)

    def _on_accept(self):
        self._actions = []
        self._sync_mode = self.mode_combo.currentData()
        for i in range(self.matched_list.count()):
            item = self.matched_list.item(i)
            if item.checkState() == Qt.Checked:
                fi, hi = item.data(Qt.UserRole)
                self._actions.append({'flver_idx': fi,
                                      'hkx_idx': hi, 'mode': self._sync_mode})
        self.accept()

    def get_actions(self):
        return self._actions


class HkxAddDialog(QDialog):
    """HKX 独有骨骼添加对话框"""

    def __init__(self, parent, hkx_only, flver_only, hkx_bones=None, flver_name_map=None):
        super().__init__(parent)
        self.setWindowTitle("添加 HKX 独有骨骼")
        self.setMinimumSize(600, 500)
        self.hkx_only = hkx_only
        self.flver_only = flver_only
        self.hkx_bones = hkx_bones or []
        self.flver_name_map = flver_name_map or {}
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel(
            f"HKX 独有骨骼: {len(self.hkx_only)}  |  "
            f"FLVER 独有骨骼: {len(self.flver_only)} (仅供参考)"))

        # Tab
        tabs = QTabWidget()

        # HKX 独有
        tab_hkx = QWidget()
        hkx_layout = QVBoxLayout(tab_hkx)
        self.add_all_cb = QCheckBox("全选/取消全选")
        self.add_all_cb.setChecked(False)
        self.add_all_cb.stateChanged.connect(self._toggle_all)
        hkx_layout.addWidget(self.add_all_cb)

        self.hkx_list = QListWidget()
        self.hkx_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for hi, name in self.hkx_only:
            # 查找 HKX 中的父骨骼，映射到 FLVER
            parent_display = ""
            if self.hkx_bones and hi < len(self.hkx_bones):
                hb = self.hkx_bones[hi]
                hpi = hb['parent_index']
                if 0 <= hpi < len(self.hkx_bones):
                    hkx_parent_name = self.hkx_bones[hpi]['name']
                    if hkx_parent_name in self.flver_name_map:
                        parent_display = f"  → 父: {hkx_parent_name}"
                    else:
                        parent_display = f"  → 父: {hkx_parent_name} (⚠不在FLVER, 将挂根)"
                else:
                    parent_display = "  → 根骨骼"
            display = f"{name}{parent_display}"
            item = QListWidgetItem(display)
            item.setCheckState(Qt.Unchecked)
            item.setData(Qt.UserRole, hi)
            item.setToolTip(f"HKX 索引: {hi}\n{parent_display.strip()}")
            self.hkx_list.addItem(item)
        hkx_layout.addWidget(self.hkx_list)

        # 详情
        self.hkx_list.currentRowChanged.connect(self._on_hkx_select)
        self.detail_label = QLabel("")
        self.detail_label.setWordWrap(True)
        self.detail_label.setStyleSheet("font-family: monospace; font-size: 11px;")
        hkx_layout.addWidget(self.detail_label)

        tabs.addTab(tab_hkx, f"HKX 独有 ({len(self.hkx_only)})")

        # FLVER 独有 (只读参考)
        tab_flver = QWidget()
        flver_layout = QVBoxLayout(tab_flver)
        flver_layout.addWidget(QLabel("以下骨骼仅存在于 FLVER 中 (HKX 无对应):"))
        self.flver_list = QListWidget()
        for fi, name in self.flver_only:
            self.flver_list.addItem(name)
        flver_layout.addWidget(self.flver_list)
        tabs.addTab(tab_flver, f"FLVER 独有 ({len(self.flver_only)})")

        layout.addWidget(tabs)

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _on_hkx_select(self, row):
        if row < 0:
            self.detail_label.setText("")
            return
        hi = self.hkx_list.item(row).data(Qt.UserRole)
        if not self.hkx_bones or hi >= len(self.hkx_bones):
            self.detail_label.setText("")
            return
        hb = self.hkx_bones[hi]
        qx, qy, qz, qw = hb['rotation']
        rx, ry, rz = quat_to_euler_xyz(qx, qy, qz, qw)
        pos_len = math.sqrt(sum(t*t for t in hb['position'][:3]))
        parent_info = "(根)"
        hpi = hb['parent_index']
        if 0 <= hpi < len(self.hkx_bones):
            pn = self.hkx_bones[hpi]['name']
            in_flver = "✓ FLVER有" if pn in self.flver_name_map else "✗ FLVER无"
            parent_info = f"{pn} [{in_flver}]"
        text = (
            f"名称: {hb['name']}\n"
            f"父级: {parent_info}\n"
            f"T({hb['position'][0]:.3f}, {hb['position'][1]:.3f}, {hb['position'][2]:.3f})  长度={pos_len:.3f}\n"
            f"R({math.degrees(rx):.1f}°, {math.degrees(ry):.1f}°, {math.degrees(rz):.1f}°)")
        self.detail_label.setText(text)

    def _toggle_all(self, state):
        check = Qt.Checked if state == Qt.Checked else Qt.Unchecked
        for i in range(self.hkx_list.count()):
            self.hkx_list.item(i).setCheckState(check)

    def get_selected(self):
        indices = []
        for i in range(self.hkx_list.count()):
            item = self.hkx_list.item(i)
            if item.checkState() == Qt.Checked:
                indices.append(item.data(Qt.UserRole))
        return indices


# ============================================================
# 入口
# ============================================================

def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Arial", 10))
    window = BoneEditorWindow()
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
