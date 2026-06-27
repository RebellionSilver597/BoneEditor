#!/usr/bin/env python3.11
"""
Python port of SplineCompressedAnimation.cs from DSAnimStudio/SoulsAssetPipeline.
Decompresses Havok hkaSplineCompressedAnimation data into per-frame bone transforms.
Original C# by Meowmaritus/Katalash, adapted from HavokLib by Lukas Cone.
"""
import struct
import math
from typing import List, Optional, Tuple

# --- Binary Reader ---
class BinaryReader:
    """Simple binary reader (little-endian)"""
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
    
    def read_byte(self) -> int:
        v = self.data[self.pos]
        self.pos += 1
        return v
    
    def read_bytes(self, n: int) -> bytes:
        v = self.data[self.pos:self.pos+n]
        self.pos += n
        return v
    
    def read_int16(self) -> int:
        v = struct.unpack_from('<h', self.data, self.pos)[0]
        self.pos += 2
        return v
    
    def read_uint16(self) -> int:
        v = struct.unpack_from('<H', self.data, self.pos)[0]
        self.pos += 2
        return v
    
    def read_uint32(self) -> int:
        v = struct.unpack_from('<I', self.data, self.pos)[0]
        self.pos += 4
        return v
    
    def read_float(self) -> float:
        v = struct.unpack_from('<f', self.data, self.pos)[0]
        self.pos += 4
        return v
    
    def pad(self, alignment: int):
        """Pad position to alignment boundary"""
        if self.pos % alignment != 0:
            self.pos += alignment - (self.pos % alignment)
    
    def tell(self) -> int:
        return self.pos


# --- Flag types ---
class FlagOffset:
    STATIC_X = 0x01
    STATIC_Y = 0x02
    STATIC_Z = 0x04
    STATIC_W = 0x08
    SPLINE_X = 0x10
    SPLINE_Y = 0x20
    SPLINE_Z = 0x40
    SPLINE_W = 0x80


class ScalarQuantType:
    BITS8 = 0
    BITS16 = 1


class RotQuantType:
    POLAR32 = 0      # 4 bytes
    THREECOMP40 = 1  # 5 bytes
    THREECOMP48 = 2  # 6 bytes
    THREECOMP24 = 3  # 3 bytes
    STRAIGHT16 = 4   # 2 bytes
    UNCOMPRESSED = 5 # 16 bytes


def get_rotation_align(qt: int) -> int:
    return {0: 4, 1: 1, 2: 2, 3: 1, 4: 2, 5: 4}.get(qt, 4)

def get_rotation_byte_count(qt: int) -> int:
    return {0: 4, 1: 5, 2: 6, 3: 3, 4: 2, 5: 16}.get(qt, 4)


# --- Quaternion Readers ---
def read_quat_polar32(br: BinaryReader) -> Tuple[float, float, float, float]:
    RMASK = (1 << 10) - 1
    RFrac = 1.0 / RMASK
    FPI = 3.14159265
    FPI2 = 0.5 * FPI
    FPI4 = 0.5 * FPI2
    PHI_FRAC = FPI2 / 511.0
    
    cval = br.read_uint32()
    
    R_raw = (cval >> 18) & RMASK
    R_bytes = struct.pack('<I', R_raw)
    R = struct.unpack('<f', R_bytes)[0] * RFrac
    R = 1.0 - (R * R)
    
    phi_theta = float(cval & 0x3FFFF)
    phi = math.floor(math.sqrt(phi_theta))
    theta = 0.0
    
    if phi > 0.0:
        theta = FPI4 * (phi_theta - (phi * phi)) / phi
        phi = PHI_FRAC * phi
    
    magnitude = math.sqrt(1.0 - R * R)
    x = math.sin(phi) * math.cos(theta) * magnitude
    y = math.sin(phi) * math.sin(theta) * magnitude
    z = math.cos(phi) * magnitude
    w = R
    
    if cval & 0x10000000: x *= -1
    if cval & 0x20000000: y *= -1
    if cval & 0x40000000: z *= -1
    if cval & 0x80000000: w *= -1
    
    return (x, y, z, w)


def read_quat_threecomp48(br: BinaryReader) -> Tuple[float, float, float, float]:
    MASK = (1 << 15) - 1
    FRACTAL = 0.000043161
    
    x = br.read_int16()
    y = br.read_int16()
    z = br.read_int16()
    
    result_shift = ((y >> 14) & 2) | ((x >> 15) & 1)
    r_sign = (z >> 15) != 0
    
    x &= MASK; x -= (MASK >> 1)
    y &= MASK; y -= (MASK >> 1)
    z &= MASK; z -= (MASK >> 1)
    
    tv = [float(x) * FRACTAL, float(y) * FRACTAL, float(z) * FRACTAL]
    rv = [0.0, 0.0, 0.0, 0.0]
    
    for i in range(4):
        if i < result_shift:
            rv[i] = tv[i]
        elif i > result_shift:
            rv[i] = tv[i - 1]
    
    sq = tv[0]*tv[0] + tv[1]*tv[1] + tv[2]*tv[2]
    rv[result_shift] = 1.0 - sq
    if rv[result_shift] <= 0.0:
        rv[result_shift] = 0.0
    else:
        rv[result_shift] = math.sqrt(rv[result_shift])
    
    if r_sign:
        rv[result_shift] *= -1
    
    return (rv[0], rv[1], rv[2], rv[3])


def read_40bit_value(br: BinaryReader) -> int:
    b = br.read_bytes(5)
    return struct.unpack('<Q', b + b'\x00\x00\x00')[0]


def read_quat_threecomp40(br: BinaryReader) -> Tuple[float, float, float, float]:
    MASK = (1 << 12) - 1
    POSITIVE_MASK = MASK >> 1
    FRACTAL = 0.000345436
    
    cval = read_40bit_value(br)
    x = int(cval & MASK)
    y = int((cval >> 12) & MASK)
    z = int((cval >> 24) & MASK)
    result_shift = int((cval >> 36) & 3)
    
    x -= POSITIVE_MASK; y -= POSITIVE_MASK; z -= POSITIVE_MASK
    tv = [float(x) * FRACTAL, float(y) * FRACTAL, float(z) * FRACTAL]
    rv = [0.0, 0.0, 0.0, 0.0]
    
    for i in range(4):
        if i < result_shift:
            rv[i] = tv[i]
        elif i > result_shift:
            rv[i] = tv[i - 1]
    
    sq = tv[0]*tv[0] + tv[1]*tv[1] + tv[2]*tv[2]
    rv[result_shift] = 1.0 - sq
    if rv[result_shift] <= 0.0:
        rv[result_shift] = 0.0
    else:
        rv[result_shift] = math.sqrt(rv[result_shift])
    
    if (cval >> 38) & 1:
        rv[result_shift] *= -1
    
    return (rv[0], rv[1], rv[2], rv[3])


def read_quantized_quaternion(br: BinaryReader, qt: int) -> Tuple[float, float, float, float]:
    if qt == RotQuantType.POLAR32:
        return read_quat_polar32(br)
    elif qt == RotQuantType.THREECOMP40:
        return read_quat_threecomp40(br)
    elif qt == RotQuantType.THREECOMP48:
        return read_quat_threecomp48(br)
    elif qt == RotQuantType.UNCOMPRESSED:
        return (br.read_float(), br.read_float(), br.read_float(), br.read_float())
    else:
        return (0, 0, 0, 1)  # Identity


def read_quantized_float(br: BinaryReader, qmin: float, qmax: float, qt: int) -> float:
    if qt == ScalarQuantType.BITS8:
        ratio = br.read_byte() / 255.0
    elif qt == ScalarQuantType.BITS16:
        ratio = br.read_uint16() / 65535.0
    else:
        ratio = 0.0
    return qmin + (qmax - qmin) * ratio


# --- NURBS Interpolation ---
def find_knot_span(degree: int, frame: float, cpoints_size: int, knots: List[int], frame_count: int) -> int:
    f = frame
    if f < 0:
        loop_mult = math.ceil(abs(f) / frame_count)
        f += frame_count * loop_mult
        if f < 0:
            f += frame_count
    if f >= knots[cpoints_size]:
        return cpoints_size - 1
    low, high = degree, cpoints_size
    mid = (low + high) // 2
    while f < knots[mid] or f >= knots[mid + 1]:
        if f < knots[mid]:
            high = mid
        else:
            low = mid
        mid = (low + high) // 2
    return mid


def get_single_point_float(knot_span: int, degree: int, frame: float,
                            knots: List[int], cpoints: List[float], frame_count: int) -> float:
    f = frame
    if f < 0:
        loop_mult = math.ceil(abs(f) / frame_count)
        f += frame_count * loop_mult
        if f < 0:
            f += frame_count
    N = [1.0, 0.0, 0.0, 0.0, 0.0]
    for i in range(1, degree + 1):
        for j in range(i - 1, -1, -1):
            A = (f - knots[knot_span - j]) / (knots[knot_span + i - j] - knots[knot_span - j])
            tmp = N[j] * A
            N[j + 1] += N[j] - tmp
            N[j] = tmp
    ret = 0.0
    for i in range(degree + 1):
        ret += cpoints[knot_span - i] * N[i]
    return ret


def get_single_point_quat(knot_span: int, degree: int, frame: float,
                            knots: List[int], cpoints: List[Tuple[float, float, float, float]],
                            frame_count: int) -> Tuple[float, float, float, float]:
    f = frame
    if f < 0:
        loop_mult = math.ceil(abs(f) / frame_count)
        f += frame_count * loop_mult
        if f < 0:
            f += frame_count
    N = [1.0, 0.0, 0.0, 0.0, 0.0]
    for i in range(1, degree + 1):
        for j in range(i - 1, -1, -1):
            A = (f - knots[knot_span - j]) / (knots[knot_span + i - j] - knots[knot_span - j])
            tmp = N[j] * A
            N[j + 1] += N[j] - tmp
            N[j] = tmp
    qx, qy, qz, qw = 0.0, 0.0, 0.0, 0.0
    if knot_span > 0:
        for i in range(degree + 1):
            cp = cpoints[knot_span - i]
            w = N[i]
            qx += cp[0] * w
            qy += cp[1] * w
            qz += cp[2] * w
            qw += cp[3] * w
    # Normalize
    mag = math.sqrt(qx*qx + qy*qy + qz*qz + qw*qw)
    if mag > 1e-10:
        qx /= mag; qy /= mag; qz /= mag; qw /= mag
    return (qx, qy, qz, qw)


# --- Spline Track Classes ---
class SplineChannel:
    def __init__(self):
        self.is_dynamic = True
        self.values = []

class SplineTrackQuaternion:
    def __init__(self, br: BinaryReader, qt: int):
        num_items = br.read_int16()
        self.degree = br.read_byte()
        knot_count = num_items + self.degree + 2
        self.knots = [br.read_byte() for _ in range(knot_count)]
        br.pad(get_rotation_align(qt))
        self.channel = SplineChannel()
        for _ in range(num_items + 1):
            self.channel.values.append(read_quantized_quaternion(br, qt))
    
    def get_value(self, frame: float, frame_count: int) -> Tuple[float, float, float, float]:
        ks = find_knot_span(self.degree, frame, len(self.channel.values), self.knots, frame_count)
        return get_single_point_quat(ks, self.degree, frame, self.knots, self.channel.values, frame_count)


class SplineTrackVector3:
    def __init__(self, br: BinaryReader, channel_types: List[int], qt: int, is_position: bool, track_idx: int):
        num_items = br.read_int16()
        self.degree = br.read_byte()
        knot_count = num_items + self.degree + 2
        self.knots = [br.read_byte() for _ in range(knot_count)]
        br.pad(4)
        
        self.channel_x = SplineChannel()
        self.channel_y = SplineChannel()
        self.channel_z = SplineChannel()
        
        def read_bounds(ch_type_flag):
            if ch_type_flag in channel_types:
                bounds_min = br.read_float()
                bounds_max = br.read_float()
                return bounds_min, bounds_max
            return None, None
        
        def read_static(ch_type_flag):
            if ch_type_flag in channel_types:
                return br.read_float()
            return None
        
        def read_spline(ch_type_flag, bounds_min, bounds_max):
            if ch_type_flag in channel_types:
                values = []
                for _ in range(num_items + 1):
                    values.append(read_quantized_float(br, bounds_min, bounds_max, qt))
                return values
            return None
        
        bx_min, bx_max = read_bounds(FlagOffset.SPLINE_X)
        if bx_min is not None:
            pass  # spline
        sx = read_static(FlagOffset.STATIC_X)
        if sx is not None:
            self.channel_x.values = [sx]
            self.channel_x.is_dynamic = False
        
        by_min, by_max = read_bounds(FlagOffset.SPLINE_Y)
        sy = read_static(FlagOffset.STATIC_Y)
        if sy is not None:
            self.channel_y.values = [sy]
            self.channel_y.is_dynamic = False
        
        bz_min, bz_max = read_bounds(FlagOffset.SPLINE_Z)
        sz = read_static(FlagOffset.STATIC_Z)
        if sz is not None:
            self.channel_z.values = [sz]
            self.channel_z.is_dynamic = False
        
        # Read spline quantized values
        spline_x_vals = read_spline(FlagOffset.SPLINE_X, bx_min, bx_max) if bx_min is not None else None
        spline_y_vals = read_spline(FlagOffset.SPLINE_Y, by_min, by_max) if by_min is not None else None
        spline_z_vals = read_spline(FlagOffset.SPLINE_Z, bz_min, bz_max) if bz_min is not None else None
        
        if spline_x_vals:
            self.channel_x.values = spline_x_vals
        if spline_y_vals:
            self.channel_y.values = spline_y_vals
        if spline_z_vals:
            self.channel_z.values = spline_z_vals
    
    def _get_value(self, channel, frame, frame_count):
        if channel is None or not channel.values:
            return None
        if len(channel.values) == 1:
            return channel.values[0]
        ks = find_knot_span(self.degree, frame, len(channel.values), self.knots, frame_count)
        return get_single_point_float(ks, self.degree, frame, self.knots, channel.values, frame_count)
    
    def get_value_x(self, frame, frame_count):
        return self._get_value(self.channel_x, frame, frame_count)
    def get_value_y(self, frame, frame_count):
        return self._get_value(self.channel_y, frame, frame_count)
    def get_value_z(self, frame, frame_count):
        return self._get_value(self.channel_z, frame, frame_count)


# --- Transform Mask ---
class TransformMask:
    def __init__(self, br: BinaryReader):
        byte_qt = br.read_byte()
        byte_pos = br.read_byte()
        byte_rot = br.read_byte()
        byte_scl = br.read_byte()
        
        self.position_quant = byte_qt & 3
        self.rotation_quant = (byte_qt >> 2) & 0xF
        self.scale_quant = (byte_qt >> 6) & 3
        
        self.position_types = []
        self.rotation_types = []
        self.scale_types = []
        
        for flag in [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80]:
            if byte_pos & flag: self.position_types.append(flag)
            if byte_rot & flag: self.rotation_types.append(flag)
            if byte_scl & flag: self.scale_types.append(flag)


# --- Transform Track ---
class TransformTrack:
    def __init__(self):
        self.mask = None
        self.has_spline_position = False
        self.has_spline_rotation = False
        self.has_spline_scale = False
        self.has_static_rotation = False
        self.static_position = (0.0, 0.0, 0.0)
        self.static_rotation = (0.0, 0.0, 0.0, 1.0)
        self.static_scale = (1.0, 1.0, 1.0)
        self.spline_position = None
        self.spline_rotation = None
        self.spline_scale = None


# --- Main Decompression ---
def read_spline_compressed_blocks(data: bytes, num_tracks: int, num_blocks: int) -> List[List[TransformTrack]]:
    br = BinaryReader(data)
    blocks = []
    for block_idx in range(num_blocks):
        tracks = [TransformTrack() for _ in range(num_tracks)]
        
        # Read masks
        for i in range(num_tracks):
            tracks[i].mask = TransformMask(br)
        
        br.pad(4)
        
        # Read track data
        for i in range(num_tracks):
            m = tracks[i].mask
            track = tracks[i]
            
            track.has_spline_position = (FlagOffset.SPLINE_X in m.position_types or
                FlagOffset.SPLINE_Y in m.position_types or FlagOffset.SPLINE_Z in m.position_types)
            track.has_spline_rotation = (FlagOffset.SPLINE_X in m.rotation_types or
                FlagOffset.SPLINE_Y in m.rotation_types or FlagOffset.SPLINE_Z in m.rotation_types or
                FlagOffset.SPLINE_W in m.rotation_types)
            track.has_static_rotation = (FlagOffset.STATIC_X in m.rotation_types or
                FlagOffset.STATIC_Y in m.rotation_types or FlagOffset.STATIC_Z in m.rotation_types or
                FlagOffset.STATIC_W in m.rotation_types)
            track.has_spline_scale = (FlagOffset.SPLINE_X in m.scale_types or
                FlagOffset.SPLINE_Y in m.scale_types or FlagOffset.SPLINE_Z in m.scale_types)
            
            # Position
            if track.has_spline_position:
                track.spline_position = SplineTrackVector3(br, m.position_types, m.position_quant, True, i)
            else:
                has_static_pos = any(f in m.position_types for f in [FlagOffset.STATIC_X, FlagOffset.STATIC_Y, FlagOffset.STATIC_Z])
                if has_static_pos:
                    sx = br.read_float() if FlagOffset.STATIC_X in m.position_types else 0.0
                    sy = br.read_float() if FlagOffset.STATIC_Y in m.position_types else 0.0
                    sz = br.read_float() if FlagOffset.STATIC_Z in m.position_types else 0.0
                    track.static_position = (sx, sy, sz)
            br.pad(4)
            
            # Rotation
            if track.has_spline_rotation:
                track.spline_rotation = SplineTrackQuaternion(br, m.rotation_quant)
            elif track.has_static_rotation:
                br.pad(get_rotation_align(m.rotation_quant))
                track.static_rotation = read_quantized_quaternion(br, m.rotation_quant)
            br.pad(4)
            
            # Scale
            if track.has_spline_scale:
                track.spline_scale = SplineTrackVector3(br, m.scale_types, m.scale_quant, False, i)
            else:
                has_static_scl = any(f in m.scale_types for f in [FlagOffset.STATIC_X, FlagOffset.STATIC_Y, FlagOffset.STATIC_Z])
                if has_static_scl:
                    sx = br.read_float() if FlagOffset.STATIC_X in m.scale_types else 1.0
                    sy = br.read_float() if FlagOffset.STATIC_Y in m.scale_types else 1.0
                    sz = br.read_float() if FlagOffset.STATIC_Z in m.scale_types else 1.0
                    track.static_scale = (sx, sy, sz)
            br.pad(4)
        
        br.pad(16)
        blocks.append(tracks)
    
    return blocks


def decompress_animation(data: bytes, num_tracks: int, num_blocks: int,
                          num_frames: int, max_frames_per_block: int,
                          loop: bool = True) -> List[List[Tuple]]:
    """
    Decompress spline compressed animation into per-frame bone transforms.
    Returns: list of frames, each frame is list of (tx,ty,tz, qx,qy,qz,qw, sx,sy,sz) per track.
    """
    blocks = read_spline_compressed_blocks(data, num_tracks, num_blocks)
    
    def get_transform(block_idx, track_idx, frame, fc):
        f = frame % max_frames_per_block
        track = blocks[block_idx][track_idx]
        
        tx, ty, tz = 0.0, 0.0, 0.0
        qx, qy, qz, qw = 0.0, 0.0, 0.0, 1.0
        sx, sy, sz = 1.0, 1.0, 1.0
        
        # Position
        if track.spline_position:
            tx = track.spline_position.get_value_x(f, fc) or 0.0
            ty = track.spline_position.get_value_y(f, fc) or 0.0
            tz = track.spline_position.get_value_z(f, fc) or 0.0
        else:
            m = track.mask
            tx = track.static_position[0] if FlagOffset.STATIC_X in m.position_types else 0.0
            ty = track.static_position[1] if FlagOffset.STATIC_Y in m.position_types else 0.0
            tz = track.static_position[2] if FlagOffset.STATIC_Z in m.position_types else 0.0
        
        # Rotation
        if track.spline_rotation:
            qx, qy, qz, qw = track.spline_rotation.get_value(f, fc)
        elif track.has_static_rotation:
            qx, qy, qz, qw = track.static_rotation
        
        # Scale
        if track.spline_scale:
            sx = track.spline_scale.get_value_x(f, fc) or 1.0
            sy = track.spline_scale.get_value_y(f, fc) or 1.0
            sz = track.spline_scale.get_value_z(f, fc) or 1.0
        else:
            m = track.mask
            sx = track.static_scale[0] if FlagOffset.STATIC_X in m.scale_types else 1.0
            sy = track.static_scale[1] if FlagOffset.STATIC_Y in m.scale_types else 1.0
            sz = track.static_scale[2] if FlagOffset.STATIC_Z in m.scale_types else 1.0
        
        return (tx, ty, tz, qx, qy, qz, qw, sx, sy, sz)
    
    result = []
    for f_idx in range(num_frames):
        frame = float(f_idx)
        current_block = int(f_idx / max_frames_per_block) if max_frames_per_block > 0 else 0
        
        frame_transforms = []
        for t in range(num_tracks):
            if frame >= num_frames - 1 and loop:
                # Lerp between last and first frame for looping
                cur = get_transform(current_block, t, frame, num_frames)
                nxt = get_transform(0, t, 0.0, num_frames)
                frac = frame % 1.0
                # Lerp position
                ltx = cur[0] + (nxt[0] - cur[0]) * frac
                lty = cur[1] + (nxt[1] - cur[1]) * frac
                ltz = cur[2] + (nxt[2] - cur[2]) * frac
                # Slerp quaternion
                qa = (cur[3], cur[4], cur[5], cur[6])
                qb = (nxt[3], nxt[4], nxt[5], nxt[6])
                dot = qa[0]*qb[0] + qa[1]*qb[1] + qa[2]*qb[2] + qa[3]*qb[3]
                if dot < 0: qb = (-qb[0], -qb[1], -qb[2], -qb[3]); dot = -dot
                theta = math.acos(min(1.0, max(-1.0, dot)))
                if theta > 1e-6:
                    sin_t = math.sin(theta)
                    wa = math.sin((1-frac)*theta) / sin_t
                    wb = math.sin(frac*theta) / sin_t
                else:
                    wa, wb = 1-frac, frac
                lqx = wa*qa[0] + wb*qb[0]
                lqy = wa*qa[1] + wb*qb[1]
                lqz = wa*qa[2] + wb*qb[2]
                lqw = wa*qa[3] + wb*qb[3]
                lmag = math.sqrt(lqx*lqx + lqy*lqy + lqz*lqz + lqw*lqw)
                if lmag > 0: lqx/=lmag; lqy/=lmag; lqz/=lmag; lqw/=lmag
                # Lerp scale
                lsx = cur[7] + (nxt[7] - cur[7]) * frac
                lsy = cur[8] + (nxt[8] - cur[8]) * frac
                lsz = cur[9] + (nxt[9] - cur[9]) * frac
                frame_transforms.append((ltx, lty, ltz, lqx, lqy, lqz, lqw, lsx, lsy, lsz))
            else:
                tform = get_transform(current_block, t, frame, num_frames)
                frame_transforms.append(tform)
        
        result.append(frame_transforms)
    
    return result
