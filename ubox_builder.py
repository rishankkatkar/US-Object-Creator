"""Universe Sandbox 36.1 (Build 47557) Object and Multi-Body Simulation .ubox builder."""

import base64
import copy
import datetime
import io
import json
import math
import os
import re
import struct
import uuid
import zipfile
import zlib
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None
    ImageDraw = None

from researcher import (
    G_CONST,
    YEAR_S,
    kepler_to_cartesian_y_up,
    planck_color_rgb,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

DEFAULT_USERDATA_DIR = r"E:\Universe Sandbox\UserData"
DEFAULT_OBJECTS_DIR = os.path.join(DEFAULT_USERDATA_DIR, "Objects")
DEFAULT_SIMULATIONS_DIR = os.path.join(DEFAULT_USERDATA_DIR, "Simulations")

TYPE_TO_TEMPLATE = {
    "planet": "planet",
    "ocean_planet": "planet",
    "lava_planet": "planet",
    "gas_giant": "gas_giant",
    "ice_giant": "gas_giant",
    "dwarf_planet": "sso",
    "star": "star",
    "red_dwarf": "star",
    "white_dwarf": "star",
    "brown_dwarf": "star",
    "pulsar": "star",
    "magnetar": "star",
    "nebula": "star",
    "galaxy": "star",
    "moon": "moon",
    "sso": "sso",
    "comet": "comet",
    "blackhole": "blackhole",
    "hso": "hso",
}

TYPE_TO_BODY_CATEGORY = {
    "planet": "planet",
    "ocean_planet": "planet",
    "lava_planet": "planet",
    "gas_giant": "planet",
    "ice_giant": "planet",
    "dwarf_planet": "sso",
    "star": "star",
    "red_dwarf": "star",
    "white_dwarf": "star",
    "brown_dwarf": "star",
    "pulsar": "star",
    "magnetar": "star",
    "nebula": "star",
    "galaxy": "star",
    "moon": "moon",
    "sso": "sso",
    "comet": "sso",
    "blackhole": "blackhole",
    "hso": "hso",
}

TYPE_TO_CELESTIAL_CATEGORY = {
    "blackhole": 1,
    "star": 2,
    "red_dwarf": 2,
    "white_dwarf": 2,
    "brown_dwarf": 2,
    "pulsar": 2,
    "magnetar": 2,
    "nebula": 2,
    "galaxy": 2,
    "planet": 3,
    "ocean_planet": 3,
    "lava_planet": 3,
    "gas_giant": 3,
    "ice_giant": 3,
    "dwarf_planet": 3,
    "moon": 3,
    "sso": 3,
    "comet": 3,
    "hso": 4,
}

SOLAR_SYSTEM_PRESET_NAMES = {
    "sun", "earth", "moon", "jupiter", "pluto", "1p/halley", "halley", "hubble space telescope"
}


def new_us_id() -> str:
    """Generate a 22-character URL-safe base64 ID matching Universe Sandbox format."""
    return base64.urlsafe_b64encode(uuid.uuid4().bytes).decode("ascii").rstrip("=")


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "").strip())
    cleaned = cleaned.strip(". ")
    return cleaned or "Custom_Object"


def utc_now_str() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def check_userdata_paths(userdata_dir: str = DEFAULT_USERDATA_DIR) -> Dict[str, Any]:
    objects_dir = os.path.join(userdata_dir, "Objects")
    sims_dir = os.path.join(userdata_dir, "Simulations")
    return {
        "userdata_dir": userdata_dir,
        "userdata_exists": os.path.isdir(userdata_dir),
        "objects_dir": objects_dir,
        "objects_exists": os.path.isdir(objects_dir),
        "simulations_dir": sims_dir,
        "simulations_exists": os.path.isdir(sims_dir),
    }


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = (hex_color or "#4A90E2").lstrip("#")
    if len(h) != 6:
        return (74, 144, 226)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return (74, 144, 226)


def _rgb_to_us_rgba(r: float, g: float, b: float, a: float = 1.0) -> str:
    return f"RGBA({max(0.0, min(1.0, r/255.0)):.3f}, {max(0.0, min(1.0, g/255.0)):.3f}, {max(0.0, min(1.0, b/255.0)):.3f}, {a:.3f})"


# ---------------------------------------------------------------------------
# Thumbnail Generation (Pillow when available, pure-Python PNG/JPEG fallback)
# ---------------------------------------------------------------------------

def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)


def _pure_python_png(pixels: List[bytearray], w: int, h: int) -> bytes:
    raw = b"".join(b"\x00" + bytes(row) for row in pixels)
    ihdr = struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = zlib.compress(raw, level=6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _pure_python_baseline_jpeg(pixels: List[bytearray], w: int, h: int) -> bytes:
    """Encode a valid baseline YCbCr 4:4:4 JFIF JPEG using 8x8 DC blocks (zero external deps)."""
    # Standard 8x8 quantization table (scaled moderately)
    q_y = [16] * 64
    q_c = [16] * 64
    # DC Huffman table (std ITU-T T.81 Table K.3 & K.4)
    # Minimal valid bit writer using category-0..11 DC codes + EOB (0x00 for AC)
    dc_y_codes = [
        (0b00, 2), (0b010, 3), (0b011, 3), (0b100, 3), (0b101, 3),
        (0b110, 3), (0b1110, 4), (0b11110, 5), (0b111110, 6),
        (0b1111110, 7), (0b11111110, 8), (0b111111110, 9),
    ]
    dc_c_codes = [
        (0b00, 2), (0b01, 2), (0b10, 2), (0b110, 3), (0b1110, 4),
        (0b11110, 5), (0b111110, 6), (0b1111110, 7), (0b11111110, 8),
        (0b111111110, 9), (0b1111111110, 10), (0b11111111110, 11),
    ]
    ac_eob = (0b1010, 4)
    ac_c_eob = (0b00, 2)

    out = bytearray()
    # SOI + APP0 JFIF
    out += b"\xFF\xD8\xFF\xE0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    # DQT Y (0) and C (1)
    out += b"\xFF\xDB\x00\x43\x00" + bytes(q_y)
    out += b"\xFF\xDB\x00\x43\x01" + bytes(q_c)
    # SOF0 (8-bit, YCbCr 3 components, 1x1 sampling)
    out += b"\xFF\xC0\x00\x11\x08" + struct.pack("!HH", h, w) + b"\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    # DHT DC0 (Y)
    dc_y_bits = bytes([0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0])
    dc_vals = bytes(range(12))
    out += b"\xFF\xC4\x00\x1F\x00" + dc_y_bits + dc_vals
    # DHT DC1 (C)
    dc_c_bits = bytes([0, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0])
    out += b"\xFF\xC4\x00\x1F\x01" + dc_c_bits + dc_vals
    # DHT AC0 (only need EOB at 0x00 -> code length 4: 0b1010)
    ac_y_bits = bytes([0, 2, 1, 3, 3, 2, 4, 3, 5, 5, 4, 4, 0, 0, 1, 0x7D])
    # Simpler single-symbol AC DHT tables (only symbol 0x00 = EOB):
    out = out[:len(out)]  # build minimal AC0/AC1 tables cleanly
    out += b"\xFF\xC4\x00\x14\x10" + bytes([1] + [0] * 15) + b"\x00"
    out += b"\xFF\xC4\x00\x14\x11" + bytes([1] + [0] * 15) + b"\x00"
    # SOS
    out += b"\xFF\xDA\x00\x0C\x03\x01\x00\x02\x11\x03\x11\x00\x3F\x00"

    bit_buf = 0
    bit_len = 0

    def write_bits(val: int, nbits: int):
        nonlocal bit_buf, bit_len
        for i in range(nbits - 1, -1, -1):
            bit_buf = (bit_buf << 1) | ((val >> i) & 1)
            bit_len += 1
            if bit_len == 8:
                out.append(bit_buf)
                if bit_buf == 0xFF:
                    out.append(0x00)
                bit_buf = 0
                bit_len = 0

    def enc_dc(diff: int, use_c: bool):
        if diff == 0:
            code, clen = (0, 2) if use_c else (0, 2)
            write_bits(code, clen)
            return
        mag = abs(diff)
        cat = mag.bit_length()
        code, clen = dc_c_codes[cat] if use_c else dc_y_codes[cat]
        write_bits(code, clen)
        bits = diff if diff > 0 else ((1 << cat) - 1 + diff)
        write_bits(bits, cat)

    prev_y = prev_cb = prev_cr = 0
    for by in range(0, h, 8):
        for bx in range(0, w, 8):
            sy = scb = scr = 0.0
            cnt = 0
            for dy in range(min(8, h - by)):
                row = pixels[by + dy]
                for dx in range(min(8, w - bx)):
                    idx = (bx + dx) * 3
                    r, g, b = row[idx], row[idx + 1], row[idx + 2]
                    sy += 0.299 * r + 0.587 * g + 0.114 * b - 128.0
                    scb += -0.168736 * r - 0.331264 * g + 0.5 * b
                    scr += 0.5 * r - 0.418688 * g - 0.081312 * b
                    cnt += 1
            # DC DCT factor = 8 * mean / q
            qy_dc = int(round((8.0 * (sy / max(cnt, 1))) / 16.0))
            qcb_dc = int(round((8.0 * (scb / max(cnt, 1))) / 16.0))
            qcr_dc = int(round((8.0 * (scr / max(cnt, 1))) / 16.0))
            # Y block: DC + EOB(0, len=1)
            enc_dc(qy_dc - prev_y, False)
            write_bits(0, 1)
            prev_y = qy_dc
            # Cb block
            enc_dc(qcb_dc - prev_cb, True)
            write_bits(0, 1)
            prev_cb = qcb_dc
            # Cr block
            enc_dc(qcr_dc - prev_cr, True)
            write_bits(0, 1)
            prev_cr = qcr_dc

    if bit_len > 0:
        write_bits((1 << (8 - bit_len)) - 1, 8 - bit_len)
    out += b"\xFF\xD9"
    return bytes(out)


def generate_thumbnail(
    color_hex: str,
    object_type: str,
    size: Tuple[int, int] = (256, 256),
    fmt: str = "PNG",
) -> bytes:
    """Render a clean space-themed thumbnail image in memory (works with or without Pillow)."""
    w, h = size
    r0, g0, b0 = _hex_to_rgb(color_hex)

    if Image is not None and ImageDraw is not None:
        img = Image.new("RGB", (w, h), (8, 10, 18))
        draw = ImageDraw.Draw(img)
        cx, cy = w // 2, h // 2
        rad = int(min(w, h) * 0.34)
        if object_type == "blackhole":
            for step in range(18, 0, -1):
                frac = step / 18.0
                rr = int(rad * (1.0 + frac * 0.45))
                c = (int(r0 * (1 - frac * 0.5)), int(g0 * (1 - frac * 0.5)), int(b0 * (1 - frac * 0.5)))
                draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=c)
            draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(0, 0, 0))
        else:
            for step in range(20, 0, -1):
                frac = step / 20.0
                rr = int(rad * frac)
                shade = 0.35 + 0.65 * (1.0 - frac * 0.5)
                c = (min(255, int(r0 * shade)), min(255, int(g0 * shade)), min(255, int(b0 * shade)))
                draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=c)
        buf = io.BytesIO()
        img.save(buf, format=fmt)
        return buf.getvalue()

    # Pure-Python pixel renderer fallback
    pixels: List[bytearray] = [bytearray([8, 10, 18] * w) for _ in range(h)]
    cx, cy = w * 0.5, h * 0.5
    rad = min(w, h) * 0.34
    rad_out = rad * 1.45
    rad2 = rad * rad
    rad_out2 = rad_out * rad_out

    for y in range(h):
        dy = y - cy
        row = pixels[y]
        for x in range(w):
            dx = x - cx
            d2 = dx * dx + dy * dy
            if object_type == "blackhole":
                if d2 <= rad2:
                    row[x * 3:x * 3 + 3] = bytes((0, 0, 0))
                elif d2 <= rad_out2:
                    frac = (math.sqrt(d2) - rad) / max(rad_out - rad, 1.0)
                    fade = max(0.0, 1.0 - frac)
                    row[x * 3:x * 3 + 3] = bytes((int(r0 * fade), int(g0 * fade), int(b0 * fade)))
            elif d2 <= rad2:
                # Pseudo-3D lighting from top-left
                nx, ny = dx / rad, dy / rad
                nz = math.sqrt(max(0.0, 1.0 - nx * nx - ny * ny))
                shade = max(0.2, min(1.15, 0.35 + 0.75 * max(0.0, -0.45 * nx - 0.45 * ny + 0.77 * nz)))
                row[x * 3:x * 3 + 3] = bytes((min(255, int(r0 * shade)), min(255, int(g0 * shade)), min(255, int(b0 * shade))))

    if fmt.upper() in ("JPG", "JPEG"):
        return _pure_python_baseline_jpeg(pixels, w, h)
    return _pure_python_png(pixels, w, h)


# ---------------------------------------------------------------------------
# Quaternions, Band Colors, & Body Mapping
# ---------------------------------------------------------------------------

def _qmul(q1: Tuple[float, float, float, float], q2: Tuple[float, float, float, float]) -> Tuple[float, float, float, float]:
    x1, y1, z1, w1 = q1
    x2, y2, z2, w2 = q2
    return (
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
    )


def _orientation_quat(obliq_deg: float, arg_obliq_deg: float, yaw_deg: float) -> str:
    hx = math.radians(obliq_deg) * 0.5
    hy_arg = math.radians(arg_obliq_deg) * 0.5
    hy_yaw = math.radians(yaw_deg) * 0.5
    q_arg = (0.0, math.sin(hy_arg), 0.0, math.cos(hy_arg))
    q_obl = (math.sin(hx), 0.0, 0.0, math.cos(hx))
    q_yaw = (0.0, math.sin(hy_yaw), 0.0, math.cos(hy_yaw))
    qx, qy, qz, qw = _qmul(_qmul(q_arg, q_obl), q_yaw)
    return f"{qx:.7g};{qy:.7g};{qz:.7g};{qw:.7g}"


def _gas_giant_band_colors(temp_k: float, base_rgb: Tuple[int, int, int], methane_pct: float) -> List[str]:
    """Generate 24 atmospheric latitude band RGBA strings for GasGiant AppearanceComponent."""
    r0, g0, b0 = base_rgb
    cols: List[str] = []
    for i in range(24):
        phase = math.sin(i * 0.78) * 0.16 + math.cos(i * 1.45) * 0.09
        if methane_pct >= 1.5 or temp_k <= 95:
            # Cyan / Ice Giant subtle bands
            f = 0.85 + phase
            cols.append(_rgb_to_us_rgba(r0 * f * 0.85, g0 * f, min(255.0, b0 * f * 1.08), 1.0))
        elif temp_k >= 950:
            # Hot Jupiter dark charcoal / glowing ember bands
            f = 0.75 + phase * 1.4
            cols.append(_rgb_to_us_rgba(r0 * f, g0 * f * 0.72, b0 * f * 0.55, 1.0))
        else:
            # Jovian cream/ochre/terracotta bands
            f = 0.86 + phase * 1.15
            cols.append(_rgb_to_us_rgba(r0 * f, g0 * f * 0.94, b0 * f * 0.86, 1.0))
    return cols


def _get_float(params: Dict[str, Any], key: str, default: float) -> float:
    try:
        val = params.get(key)
        if val is None or val == "":
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def apply_params_to_body(
    body: Dict[str, Any],
    params: Dict[str, Any],
    object_type: str,
    preserve_horizon_id: bool = False,
) -> Dict[str, Any]:
    """Apply validated parameters onto a Universe Sandbox 36.1 Body JSON dict."""
    b = copy.deepcopy(body)
    name = str(params.get("name") or b.get("Name") or "Custom Object").strip()
    mass = max(_get_float(params, "mass_kg", float(b.get("Mass") or 5.972e24)), 1.0)
    radius = max(_get_float(params, "radius_m", float(b.get("Radius") or 6.371e6)), 1.0)

    volume = (4.0 / 3.0) * math.pi * (radius ** 3)
    density = _get_float(params, "density_kg_m3", mass / volume if volume > 0 else 5514.0)
    age_s = _get_float(params, "age_years", 4.5e9) * YEAR_S

    b["Name"] = name
    b["Mass"] = mass
    b["PhysicsMass"] = mass
    b["Radius"] = radius
    b["Density"] = density
    b["Age"] = age_s
    b["DatabaseID"] = str(uuid.uuid4())
    b["LockRotation"] = bool(params.get("lock_rotation", False))
    b["Category"] = TYPE_TO_BODY_CATEGORY.get(object_type, "planet")
    if not preserve_horizon_id and name.lower() not in SOLAR_SYSTEM_PRESET_NAMES:
        b["HorizonID"] = None

    desc = re.sub(r"Created with US Object Creator.*$", "", str(params.get("description") or ""), flags=re.I).strip()
    b["Description"] = desc if desc else None

    if object_type == "blackhole":
        b["LockedProperties"] = [{"$v": "DisplayDensity"}]
    elif object_type in ("pulsar", "magnetar", "white_dwarf"):
        b["LockedProperties"] = [{"$v": "DisplayMass"}, {"$v": "DisplayDensity"}, {"$v": "Age"}]
    elif object_type in ("star", "red_dwarf", "brown_dwarf", "nebula", "galaxy"):
        b["LockedProperties"] = [{"$v": "DisplayMass"}, {"$v": "Age"}] if not params.get("simulate_radius") else [{"$v": "Age"}]
    else:
        b["LockedProperties"] = [{"$v": "DisplayDensity"}] if not params.get("simulate_radius") else []

    # Orientation quaternion
    obliq = _get_float(params, "obliquity_deg", 0.0)
    arg_obliq = _get_float(params, "arg_obliquity_deg", 0.0)
    yaw = _get_float(params, "yaw_deg", 0.0)
    b["Orientation"] = _orientation_quat(obliq, arg_obliq, yaw)

    # Rotation axis & angular velocity (Universe Sandbox Y-up prograde uses -Y!)
    rot_hours = _get_float(params, "rotation_period_hours", 0.0)
    if params.get("tidally_locked") and _get_float(params, "orbital_period_days", 0.0) > 0:
        rot_hours = _get_float(params, "orbital_period_days", 1.0) * 24.0
    if params.get("lock_rotation") or rot_hours == 0.0:
        b["RotationAxis"] = "0;-1;0"
        b["AngularVelocity"] = "0;0;0"
    else:
        omega = (2.0 * math.pi) / (abs(rot_hours) * 3600.0)
        if rot_hours < 0:
            b["RotationAxis"] = "0;1;0"
            b["AngularVelocity"] = f"0;{omega:.10g};0"
        else:
            b["RotationAxis"] = "0;-1;0"
            b["AngularVelocity"] = f"0;{-omega:.10g};0"

    # Primary color
    color_hex = str(params.get("color_hex") or "#4A90E2")
    cr, cg, cb = _hex_to_rgb(color_hex)
    rgba = _rgb_to_us_rgba(cr, cg, cb, 1.0)
    b["Color"] = rgba
    b["DefaultGUIColor"] = rgba
    b["UserChangedColor"] = bool(params.get("use_custom_color", False))
    b["ColorMode"] = 1 if params.get("use_custom_color", False) else 0

    # 3D Position & Velocity: exact Keplerian if semi_major_axis_m > 0, else params pos/vel
    a_m = max(_get_float(params, "semi_major_axis_m", 0.0), 0.0)
    host_mass = max(_get_float(params, "host_mass_kg", 0.0), 0.0)
    px = _get_float(params, "pos_x_m", 0.0)
    py = _get_float(params, "pos_y_m", 0.0)
    pz = _get_float(params, "pos_z_m", 0.0)
    vx = _get_float(params, "vel_x_m_s", 0.0)
    vy = _get_float(params, "vel_y_m_s", 0.0)
    vz = _get_float(params, "vel_z_m_s", 0.0)

    if a_m > 0 and host_mass > 0 and (px == 0.0 and py == 0.0 and pz == 0.0):
        (px, py, pz), (vx, vy, vz), _ = kepler_to_cartesian_y_up(
            a_m,
            _get_float(params, "eccentricity", 0.0),
            _get_float(params, "inclination_deg", 0.0),
            _get_float(params, "arg_pericenter_deg", 0.0),
            _get_float(params, "long_asc_node_deg", 0.0),
            _get_float(params, "true_anomaly_deg", 0.0),
            G_CONST * (host_mass + mass),
        )
    b["Position"] = f"{px:.15g};{py:.15g};{pz:.15g}"
    b["Velocity"] = f"{vx:.15g};{vy:.15g};{vz:.15g}"

    # Physical & visual component fields
    raw_temp = _get_float(params, "surface_temp_k", 288.0)
    temp_k = max(raw_temp, 0.0) if object_type == "blackhole" else max(raw_temp, 2.7)
    albedo = min(max(_get_float(params, "albedo", 0.3), 0.0), 1.0)
    atm_mass = max(_get_float(params, "atmosphere_mass_kg", 0.0), 0.0)
    atm_layers = int(max(_get_float(params, "atmosphere_layers", 1), 0))
    mag_field = max(_get_float(params, "magnetic_field_gauss", 0.0), 0.0)
    mag_angle = _get_float(params, "mag_pole_angle_deg", 0.0)
    luminosity = max(_get_float(params, "luminosity_w", 0.0), 0.0)
    emissivity = min(max(_get_float(params, "emissivity_ir", 0.8), 0.0), 1.0)
    elev_ratio = max(_get_float(params, "elevation_span_ratio", 0.0025), 0.0)
    cloud_cov = min(max(_get_float(params, "cloud_coverage", 35.0) / 100.0, 0.0), 1.0)
    cloud_op = min(max(_get_float(params, "cloud_opacity", 80.0) / 100.0, 0.0), 1.0)
    atm_op = min(max(_get_float(params, "atm_opacity_pct", 20.0) / 100.0, 0.0), 1.0)

    # Tilted MagPoleAxis in body frame (spin along Y)
    mag_rad = math.radians(mag_angle)
    mp_x = math.sin(mag_rad)
    mp_y = math.cos(mag_rad)
    mag_axis_str = f"({mp_x:.2f}, {mp_y:.2f}, 0.00)"

    # Material depots
    stellar_like = object_type in ("star", "red_dwarf", "white_dwarf", "brown_dwarf", "pulsar", "magnetar", "nebula", "galaxy")
    degenerate_remnant = object_type in ("pulsar", "magnetar", "white_dwarf")
    giant_types = ("gas_giant", "ice_giant")

    if object_type == "blackhole":
        depots = {"Degenerate Matter": {"Mass": mass, "LockSurfaceTracking": False}}
        simulate_radius = False
    else:
        comp_map = [
            ("Iron", "comp_iron_pct", 0.0),
            ("Silicate", "comp_silicate_pct", 0.0),
            ("Water", "comp_water_pct", 0.0),
            ("Hydrogen", "comp_gas_pct", 0.0),
            ("Helium", "comp_helium_pct", 0.0),
            ("Carbon Dioxide", "comp_co2_pct", 0.0),
            ("Nitrogen", "comp_nitrogen_pct", 0.0),
            ("Oxygen", "comp_oxygen_pct", 0.0),
            ("Methane", "comp_methane_pct", 0.0),
            ("Sulfur Dioxide", "comp_so2_pct", 0.0),
            ("Argon", "comp_argon_pct", 0.0),
            ("Ammonia", "comp_ammonia_pct", 0.0),
            ("Degenerate Matter", "comp_degenerate_pct", 0.0),
        ]
        comp_vals = {m: max(_get_float(params, key, dflt), 0.0) for m, key, dflt in comp_map}
        tot = sum(comp_vals.values())
        if tot <= 0.0:
            if degenerate_remnant:
                comp_vals["Degenerate Matter"] = 100.0
            elif stellar_like:
                comp_vals["Hydrogen"], comp_vals["Helium"] = 73.0, 27.0
            else:
                comp_vals["Silicate"], comp_vals["Iron"] = 70.0, 30.0
            tot = 100.0
        depots = {
            mat: {"Mass": mass * (pct / tot), "LockSurfaceTracking": False}
            for mat, pct in comp_vals.items()
            if pct > 0.0
        }
        simulate_radius = False if degenerate_remnant else bool(params.get("simulate_radius", False))

    water_pct = max(_get_float(params, "comp_water_pct", 0.0), 0.0)
    methane_pct = max(_get_float(params, "comp_methane_pct", 0.0), 0.0)
    no_atm_types = ("star", "red_dwarf", "white_dwarf", "pulsar", "magnetar", "blackhole", "nebula", "galaxy", "hso")
    non_realistic_stellar = ("pulsar", "magnetar", "white_dwarf", "brown_dwarf", "nebula", "galaxy")

    for comp in b.get("Components", []):
        ctype = comp.get("$type")
        if ctype == "Celestial":
            comp["AtmosphereMass"] = 0.0 if object_type in no_atm_types else atm_mass
            comp["AtmosphereLayers"] = 0 if object_type in no_atm_types else atm_layers
            comp["MeanMolecularWeightDryAir"] = max(_get_float(params, "mean_molecular_weight", 28.97), 1.0)
            comp["DegreesOfFreedom"] = int(max(_get_float(params, "degrees_of_freedom", 5), 3))
            comp["AtmosphereHeightMultiplier"] = max(_get_float(params, "atm_height_multiplier", 1.0), 0.0)
            if "CustomScaleHeight" in comp and atm_mass > 0 and _get_float(params, "atmosphere_scale_height_m", 0.0) > 0:
                comp["CustomScaleHeight"] = _get_float(params, "atmosphere_scale_height_m", float(comp.get("CustomScaleHeight") or 8500.0))
            comp["MagneticField"] = mag_field
            comp["MagPoleAngle"] = mag_angle
            comp["MagPoleAxis"] = mag_axis_str
            comp["Luminosity"] = 0.0 if object_type == "blackhole" else luminosity
            comp["EmissivityIR"] = 0.0 if object_type in no_atm_types else emissivity
            comp["Category"] = TYPE_TO_CELESTIAL_CATEGORY.get(object_type, 3)

            if object_type in non_realistic_stellar:
                # CRITICAL FIX FOR PROBLEM 2: prevent US main-sequence H-R evolution from killing pulsars/remnants in ~20s
                comp["StarType"] = 1
                comp["Realistic"] = False
                comp["CanBeRealistic"] = False
                comp["SmoothLuminosityToIsochrone"] = False
                comp["SmoothRadiusToIsochrone"] = False
                comp["SmoothTemperatureToIsochrone"] = False
                comp["NeedsStabilization"] = bool(params.get("stabilize_temp", True))
            elif object_type in ("star", "red_dwarf"):
                comp["StarType"] = 1
                comp["Realistic"] = True
                comp["CanBeRealistic"] = True
                comp["NeedsStabilization"] = bool(params.get("stabilize_temp", False))
            else:
                comp["StarType"] = 0
                comp["NeedsStabilization"] = bool(params.get("stabilize_temp", False))

        elif ctype == "HeatComponent":
            if object_type == "blackhole":
                comp["SurfaceTemperature"] = 0.0
                comp["StartingTemperature"] = 0.0
                comp["Albedo"] = 0.0
                comp["EmitsLight"] = False
                comp["CustomLuminosity"] = 0.0
            elif object_type == "hso":
                comp["SurfaceTemperature"] = temp_k
                comp["StartingTemperature"] = temp_k
                comp["Albedo"] = albedo
                comp["EmitsLight"] = bool(params.get("heat_glow", False))
                comp["CustomLuminosity"] = 0.0
            else:
                comp["SurfaceTemperature"] = temp_k
                comp["StartingTemperature"] = temp_k
                comp["Albedo"] = albedo
                comp["EmitsLight"] = bool(params.get("heat_glow", True))
                if _get_float(params, "specific_heat_cp", 0.0) > 0:
                    comp["SpecificHeatCapacity"] = _get_float(params, "specific_heat_cp", 1000.0)
                if stellar_like:
                    comp["CustomLuminosity"] = luminosity
                    if object_type in non_realistic_stellar:
                        comp["LuminanceMode"] = 1
                    else:
                        comp["LuminanceMode"] = 0
                    bb_r, bb_g, bb_b = planck_color_rgb(max(temp_k, 1800.0))
                    bb_rgba = _rgb_to_us_rgba(bb_r, bb_g, bb_b, 1.0)
                    comp["originalBlackbodyColor"] = bb_rgba
                    comp["customBlackbodyColor"] = bb_rgba
        elif ctype == "SurfaceGridComponent":
            elev_eff = elev_ratio * (2.5 if params.get("exaggerated_terrain") else 1.0)
            no_relief = stellar_like or object_type in ("blackhole", "gas_giant", "ice_giant", "hso")
            comp["ElevationToRadiusRatio"] = 0.0 if no_relief else elev_eff
            if "AtlasIndex" in comp:
                comp["AtlasIndex"] = -1
        elif ctype == "CompositionComponent":
            comp["targetRadius"] = radius
            comp["SimulateRadius"] = simulate_radius
            if not simulate_radius:
                comp["RadiusTuningFactor"] = 1.0
            comp["depots"] = depots
        elif ctype == "AppearanceComponent":
            no_surface_map = stellar_like or object_type in ("blackhole", "gas_giant", "ice_giant", "hso")
            comp["UseHeightMap0"] = False if no_surface_map else bool(params.get("show_elevation_map", True))
            if no_surface_map:
                if "Planet" in comp and isinstance(comp["Planet"], dict):
                    pl = comp["Planet"]
                    pl["ShowAtmosphere"] = (object_type in giant_types) and bool(params.get("show_atmosphere", True))
                    pl["ShowAtmosphereClouds"] = (object_type in giant_types) and bool(params.get("show_clouds", True))
                    pl["UseWater"] = False
                    pl["UseIce"] = False
                    pl["UseSnow"] = False
                    pl["UseVegetation"] = False
                    pl["UseDynamicEmissive"] = False
                if object_type in giant_types and "GasGiant" in comp and isinstance(comp["GasGiant"], dict):
                    band_cols = _gas_giant_band_colors(temp_k, (cr, cg, cb), methane_pct)
                    gg = comp["GasGiant"]
                    gg["Colors"] = band_cols
                    gg["originalColors"] = list(band_cols)
                    gg["customColors"] = list(band_cols)
                    gg["UserChangedColors"] = True
                    gg["Contrast"] = 0.25
            else:
                if name.lower() != "earth":
                    comp["ColorMapSource"] = ""
                    comp["IceMapSource"] = ""
                    comp["VegetationMapSource"] = ""
                    comp["UseDiffuse"] = False
                    if not params.get("use_city_lights", False):
                        comp["EmissiveMapSource"] = ""
                if "Planet" in comp and isinstance(comp["Planet"], dict):
                    pl = comp["Planet"]
                    has_atm = atm_mass > 1e12
                    pl["ShowAtmosphere"] = bool(params.get("show_atmosphere", has_atm)) and has_atm
                    pl["ShowAtmosphereClouds"] = bool(params.get("show_clouds", atm_mass > 1e15)) and has_atm
                    pl["customAtmosphereOpacity"] = atm_op
                    pl["CloudCoverage"] = cloud_cov if pl["ShowAtmosphereClouds"] else 0.0
                    pl["CloudOpacity"] = cloud_op if pl["ShowAtmosphereClouds"] else 0.0
                    pl["UseWater"] = bool(params.get("use_water", object_type == "ocean_planet"))
                    pl["UseIce"] = bool(params.get("use_ice", water_pct > 0.05 and temp_k < 290.0))
                    pl["UseSnow"] = bool(params.get("use_snow", has_atm and water_pct > 0.02 and 180.0 <= temp_k < 295.0))
                    pl["UseVegetation"] = bool(params.get("use_vegetation", False))
                    pl["UseDynamicEmissive"] = bool(params.get("use_city_lights", False))

                    if temp_k >= 1100.0 or object_type == "lava_planet":
                        t_cols = [
                            "RGBA(0.950, 0.350, 0.080, 1.000)",
                            "RGBA(0.320, 0.160, 0.120, 1.000)",
                            "RGBA(0.140, 0.100, 0.100, 1.000)",
                        ]
                    elif temp_k <= 175.0 and water_pct >= 15.0:
                        t_cols = [
                            "RGBA(0.840, 0.900, 0.960, 1.000)",
                            "RGBA(0.580, 0.650, 0.740, 1.000)",
                            "RGBA(0.360, 0.410, 0.480, 1.000)",
                        ]
                    elif water_pct >= 20.0 or object_type == "ocean_planet":
                        t_cols = [
                            "RGBA(0.180, 0.440, 0.680, 1.000)",
                            "RGBA(0.360, 0.520, 0.340, 1.000)",
                            "RGBA(0.580, 0.540, 0.460, 1.000)",
                        ]
                    else:
                        t_cols = [
                            _rgb_to_us_rgba(cr, cg, cb, 1.0),
                            _rgb_to_us_rgba(cr * 0.72, cg * 0.72, cb * 0.72, 1.0),
                            _rgb_to_us_rgba(cr * 0.45, cg * 0.45, cb * 0.45, 1.0),
                        ]
                    pl["Colors"] = t_cols
                    pl["originalColors"] = list(t_cols)
                    pl["customColors"] = list(t_cols)
                    if pl["ShowAtmosphere"]:
                        pl["AtmosphereColor"] = "RGBA(0.320, 0.620, 0.980, 1.000)"
                        pl["originalAtmosphereColor"] = "RGBA(0.320, 0.620, 0.980, 1.000)"
                        pl["customAtmosphereColor"] = "RGBA(0.320, 0.620, 0.980, 1.000)"

            if params.get("use_custom_color") or object_type == "blackhole":
                if object_type == "blackhole" and "BlackHole" in comp and params.get("use_custom_color"):
                    comp["BlackHole"]["Color"] = rgba
                    comp["BlackHole"]["customColor"] = rgba
                    comp["BlackHole"]["ColorMode"] = 1
        elif ctype == "TrailComponent":
            show_trail = bool(params.get("show_trail", True))
            if not show_trail:
                comp["Opacity"] = 0.0
                comp["Length"] = 0.0
            else:
                comp["Opacity"] = 1.0
                comp["Length"] = 1.0
            if "Positions" in comp and isinstance(comp["Positions"], dict):
                comp["Positions"]["array"] = [b["Position"]] * 4
                comp["Positions"]["full"] = False
                comp["Positions"]["index"] = 0

    return b


def _unique_ubox_path(output_dir: str, stem: str, overwrite: bool = False) -> str:
    candidate = os.path.join(output_dir, f"{stem}.ubox")
    if overwrite or not os.path.exists(candidate):
        return candidate
    idx = 1
    while os.path.exists(os.path.join(output_dir, f"{stem}_{idx}.ubox")):
        idx += 1
    return os.path.join(output_dir, f"{stem}_{idx}.ubox")


def _surface_material_names(params: Dict[str, Any], object_type: str) -> List[str]:
    if object_type in ("star", "red_dwarf", "white_dwarf", "brown_dwarf", "pulsar", "magnetar", "blackhole", "gas_giant", "ice_giant", "nebula", "galaxy", "hso"):
        return []
    candidates = [
        ("Water", "comp_water_pct"),
        ("Nitrogen", "comp_nitrogen_pct"),
        ("Oxygen", "comp_oxygen_pct"),
        ("Carbon Dioxide", "comp_co2_pct"),
        ("Methane", "comp_methane_pct"),
        ("Argon", "comp_argon_pct"),
    ]
    return [mat for mat, pk in candidates if _get_float(params, pk, 0.0) > 0.0]


# ---------------------------------------------------------------------------
# Single Object .ubox (Bytes & File)
# ---------------------------------------------------------------------------

def build_object_ubox_bytes(params: Dict[str, Any], object_type: str, filename_stem: Optional[str] = None) -> Tuple[bytes, str]:
    """Build a valid Object .ubox in memory and return (zip_bytes, sanitized_filename)."""
    tkey = TYPE_TO_TEMPLATE.get(object_type, "planet")
    tdir = os.path.join(TEMPLATES_DIR, "objects", tkey)
    with open(os.path.join(tdir, "object-TEMPLATE.json"), encoding="utf-8") as f:
        body_tmpl = json.load(f)
    with open(os.path.join(tdir, "object-TEMPLATE-surface.json"), encoding="utf-8") as f:
        surf_json = json.load(f)
    rocky_surf = os.path.join(tdir, "rocky-data.surface")
    body_name_low = str(params.get("name") or "").strip().lower()
    if tkey == "planet" and body_name_low != "earth" and os.path.exists(rocky_surf):
        surf_path = rocky_surf
    else:
        surf_path = os.path.join(tdir, "object-TEMPLATE-data.surface")
    with open(surf_path, "rb") as f:
        surf_data = f.read()
    with open(os.path.join(tdir, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)

    body = apply_params_to_body(body_tmpl, params, object_type)
    safe_name = sanitize_filename(filename_stem or body["Name"])
    now_utc = utc_now_str()
    body["Header"]["LastModifiedUTC"] = now_utc

    surf_json["Header"]["LastModifiedUTC"] = now_utc
    surf_json["materialNames"] = _surface_material_names(params, object_type)

    json_name = f"object-{safe_name}.json"
    png_name = f"object-{safe_name}.png"
    sjson_name = f"object-{safe_name}-surface.json"
    sdata_name = f"object-{safe_name}-data.surface"

    id_main, id_png, id_sjson, id_sdata = new_us_id(), new_us_id(), new_us_id(), new_us_id()
    rev = manifest["Header"].get("BuildRevision", 47557)

    manifest["Header"]["LastModifiedUTC"] = now_utc
    manifest["Header"]["EntryPoint"] = id_main
    manifest["Header"]["EntryPoints"] = [id_main]
    manifest["Entries"] = [
        {"Name": body["Name"], "AssetType": "JSON", "BaseType": "Object", "TypeName": "body.json", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": json_name, "ID": id_main, "Dependencies": [{"$v": id_png}, {"$v": id_sjson}, {"$v": id_sdata}]},
        {"AssetType": "Thumbnail", "TypeName": "thumbnail.png", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": png_name, "ID": id_png, "Dependencies": []},
        {"Name": f"object-{safe_name}-surface", "AssetType": "JSON", "BaseType": "SurfaceData", "TypeName": "surface.json", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": sjson_name, "ID": id_sjson, "Dependencies": []},
        {"Name": f"object-{safe_name}-data", "AssetType": "Texture", "BaseType": "SurfaceData", "TypeName": "data.surface", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": sdata_name, "ID": id_sdata, "Dependencies": []},
    ]

    thumb_bytes = generate_thumbnail(str(params.get("color_hex") or "#4A90E2"), object_type, (256, 256), "PNG")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(json_name, json.dumps(body, separators=(",", ":")))
        zf.writestr(png_name, thumb_bytes)
        zf.writestr(sjson_name, json.dumps(surf_json, separators=(",", ":")))
        zf.writestr(sdata_name, surf_data)
        zf.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
    return buf.getvalue(), f"{safe_name}.ubox"


def build_object_ubox(
    params: Dict[str, Any],
    object_type: str,
    output_dir: str = DEFAULT_OBJECTS_DIR,
    filename_stem: Optional[str] = None,
    overwrite: bool = False,
) -> str:
    if not os.path.isdir(output_dir):
        raise FileNotFoundError(f"Objects folder does not exist: {output_dir}")
    raw, fname = build_object_ubox_bytes(params, object_type, filename_stem=filename_stem)
    out_path = _unique_ubox_path(output_dir, os.path.splitext(fname)[0], overwrite=overwrite)
    with open(out_path, "wb") as f:
        f.write(raw)
    return out_path


# ---------------------------------------------------------------------------
# Single-Body & Multi-Body Whole-System Simulation .ubox Builder
# ---------------------------------------------------------------------------

def _apply_sim_settings(sim: Dict[str, Any], sim_params: Dict[str, Any]):
    g_enabled = bool(sim_params.get("sim_gravity", True))
    sim["Gravity"] = _get_float(sim_params, "sim_gravity_const", 6.6740831e-11) if g_enabled else 0.0
    sim["TargetTimeStepPerRealSec"] = _get_float(sim_params, "sim_target_speed", 4800.0)
    sim["ConstantCenterOfMass"] = bool(sim_params.get("sim_constant_com", False))
    auto_lim = bool(sim_params.get("sim_auto_limit_speed", True))
    sim["AdaptiveIntegration"] = auto_lim
    sim["UserChangedAdaptiveIntegration"] = auto_lim
    acc_mult = max(_get_float(sim_params, "sim_accuracy_mult", 1.0), 0.01)
    sim["Accuracy"] = 2.33333333333333 * acc_mult
    sim["Tolerance"] = 1.0 * acc_mult
    sim["NBodySystemTolerance"] = 1.0 * acc_mult

    vol_on = bool(sim_params.get("sim_volatiles", True))
    heat_cool_on = bool(sim_params.get("sim_heating_cooling", True))
    prom_on = bool(sim_params.get("sim_stellar_prominences", True))

    if "Settings" in sim and isinstance(sim["Settings"], dict):
        s = sim["Settings"]
        s["TidalHeatingMultiplier"] = _get_float(sim_params, "sim_tidal_heating", 1.0)
        s["CoolingMultiplier"] = _get_float(sim_params, "sim_cooling_mult", 1.0) if heat_cool_on else 0.0
        s["VolatileAccelerationMultiplier"] = _get_float(sim_params, "sim_volatile_accel", 1.0) if vol_on else 0.0
        s["VolatilityMassMultiplier"] = _get_float(sim_params, "sim_mass_loss_mult", 1.0) if vol_on else 0.0
        s["VolatileSpeedMultiplier"] = _get_float(sim_params, "sim_volatiles_mult", 1.0) if vol_on else 0.0
        s["ProminenceFrequencyMultiplier"] = _get_float(sim_params, "sim_prominence_freq", 1.0) if prom_on else 0.0
        s["ProminenceDurationMultiplier"] = _get_float(sim_params, "sim_prominence_dur", 1.0) if prom_on else 0.0
        s["LightIntensity"] = _get_float(sim_params, "sim_light_intensity", 1.0)
        if "View" in s and isinstance(s["View"], dict):
            s["View"]["EnhanceSurfaceDetail"] = bool(sim_params.get("sim_enhance_detail", True))
            s["View"]["EnhancedStarSurface"] = bool(sim_params.get("sim_enhanced_star_surface", True))


def build_system_simulation_ubox_bytes(
    system: Dict[str, Any],
    filename_stem: Optional[str] = None,
) -> Tuple[bytes, str]:
    """Build a valid multi-body (or single-body) Universe Sandbox 36.1 Simulation .ubox in memory."""
    sim_tdir = os.path.join(TEMPLATES_DIR, "simulation")
    with open(os.path.join(sim_tdir, "simulation-TEMPLATE.json"), encoding="utf-8") as f:
        sim = json.load(f)
    with open(os.path.join(sim_tdir, "simulation-TEMPLATE-info.json"), encoding="utf-8") as f:
        info = json.load(f)
    with open(os.path.join(sim_tdir, "simulation-TEMPLATE-ui-state.json"), encoding="utf-8") as f:
        ui_state = json.load(f)
    with open(os.path.join(sim_tdir, "simulation-TEMPLATE-surface.zip"), "rb") as f:
        surf_zip = f.read()
    with open(os.path.join(sim_tdir, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)

    bodies_in = system.get("bodies") or []
    if not bodies_in:
        raise ValueError("System has no bodies to export.")

    # Cache object templates
    tmpl_cache: Dict[str, Dict[str, Any]] = {}
    for b_spec in bodies_in:
        tkey = TYPE_TO_TEMPLATE.get(b_spec.get("object_type", "planet"), "planet")
        if tkey not in tmpl_cache:
            with open(os.path.join(TEMPLATES_DIR, "objects", tkey, "object-TEMPLATE.json"), encoding="utf-8") as f:
                tmpl_cache[tkey] = json.load(f)

    now_utc = utc_now_str()
    sim_name = str(system.get("name") or bodies_in[0].get("params", {}).get("name") or "Custom System").strip()
    safe_name = sanitize_filename(filename_stem or sim_name)
    desc = re.sub(r"Created with US Object Creator.*$", "", str(system.get("description") or ""), flags=re.I).strip()

    # Assign sequential entity IDs (1 = CameraDummy, 2..N+1 = bodies)
    id_map: Dict[str, int] = {}
    for idx, b_spec in enumerate(bodies_in, start=2):
        bid = str(b_spec.get("id") or f"body_{idx}")
        id_map[bid] = idx

    # Topological resolution of hierarchical Keplerian orbits -> world coords (supports circumbinary_of!)
    world_pos: Dict[str, Tuple[float, float, float]] = {}
    world_vel: Dict[str, Tuple[float, float, float]] = {}
    by_id = {str(b.get("id") or f"body_{i+2}"): b for i, b in enumerate(bodies_in)}

    def resolve_state(bid: str, seen: Optional[set] = None):
        if bid in world_pos:
            return world_pos[bid], world_vel[bid]
        seen = seen or set()
        if bid in seen:
            world_pos[bid], world_vel[bid] = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            return world_pos[bid], world_vel[bid]
        seen.add(bid)

        b_spec = by_id[bid]
        p = b_spec.get("params") or {}
        pid = b_spec.get("parent_id")
        cb_ids = b_spec.get("circumbinary_of")

        if cb_ids and len(cb_ids) >= 2 and all(cid in by_id for cid in cb_ids):
            tot_m = 0.0
            cx = cy = cz = 0.0
            cvx = cvy = cvz = 0.0
            for cid in cb_ids:
                cr, cv = resolve_state(cid, seen)
                cm = max(_get_float(by_id[cid].get("params") or {}, "mass_kg", SOLAR_MASS_KG_DFLT), 1.0)
                tot_m += cm
                cx += cm * cr[0]
                cy += cm * cr[1]
                cz += cm * cr[2]
                cvx += cm * cv[0]
                cvy += cm * cv[1]
                cvz += cm * cv[2]
            ppos = (cx / tot_m, cy / tot_m, cz / tot_m)
            pvel = (cvx / tot_m, cvy / tot_m, cvz / tot_m)
            pmass = tot_m
        elif pid and pid in by_id:
            ppos, pvel = resolve_state(pid, seen)
            pmass = max(_get_float(by_id[pid].get("params") or {}, "mass_kg", SOLAR_MASS_KG_DFLT), 1.0)
        else:
            ppos, pvel = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
            pmass = max(_get_float(p, "host_mass_kg", 0.0), 0.0)

        a_m = max(_get_float(p, "semi_major_axis_m", 0.0), 0.0)
        bmass = max(_get_float(p, "mass_kg", 1.0), 1.0)
        if a_m > 0.0 and pmass > 0.0:
            r_rel, v_rel, _ = kepler_to_cartesian_y_up(
                a_m,
                _get_float(p, "eccentricity", 0.0),
                _get_float(p, "inclination_deg", 0.0),
                _get_float(p, "arg_pericenter_deg", 0.0),
                _get_float(p, "long_asc_node_deg", 0.0),
                _get_float(p, "true_anomaly_deg", 0.0),
                G_CONST * (pmass + bmass),
            )
        else:
            r_rel = (_get_float(p, "pos_x_m", 0.0), _get_float(p, "pos_y_m", 0.0), _get_float(p, "pos_z_m", 0.0))
            v_rel = (_get_float(p, "vel_x_m_s", 0.0), _get_float(p, "vel_y_m_s", 0.0), _get_float(p, "vel_z_m_s", 0.0))

        world_pos[bid] = (ppos[0] + r_rel[0], ppos[1] + r_rel[1], ppos[2] + r_rel[2])
        world_vel[bid] = (pvel[0] + v_rel[0], pvel[1] + v_rel[1], pvel[2] + v_rel[2])
        return world_pos[bid], world_vel[bid]

    for bid in by_id:
        resolve_state(bid)

    # Shift to exact zero-momentum barycentric frame when multi-body
    if len(bodies_in) > 1:
        tot_m = 0.0
        com_r = [0.0, 0.0, 0.0]
        com_v = [0.0, 0.0, 0.0]
        for bid, b_spec in by_id.items():
            m = max(_get_float(b_spec.get("params") or {}, "mass_kg", 1.0), 1.0)
            tot_m += m
            for i in range(3):
                com_r[i] += m * world_pos[bid][i]
                com_v[i] += m * world_vel[bid][i]
        if tot_m > 0:
            for bid in by_id:
                rp = world_pos[bid]
                vp = world_vel[bid]
                world_pos[bid] = (rp[0] - com_r[0] / tot_m, rp[1] - com_r[1] / tot_m, rp[2] - com_r[2] / tot_m)
                world_vel[bid] = (vp[0] - com_v[0] / tot_m, vp[1] - com_v[1] / tot_m, vp[2] - com_v[2] / tot_m)

    sim_settings = system.get("sim_settings") or bodies_in[0].get("params") or {}
    show_orbits_global = bool(sim_settings.get("sim_show_orbits", True))

    cam_dummy = copy.deepcopy(sim["Entities"][0])
    cam_dummy["Id"] = 1
    entities = [cam_dummy]
    max_r = 0.0

    for idx, b_spec in enumerate(bodies_in, start=2):
        bid = str(b_spec.get("id") or f"body_{idx}")
        otype = b_spec.get("object_type", "planet")
        tkey = TYPE_TO_TEMPLATE.get(otype, "planet")
        b_params = dict(b_spec.get("params") or {})
        rp = world_pos[bid]
        vp = world_vel[bid]
        b_params["pos_x_m"], b_params["pos_y_m"], b_params["pos_z_m"] = rp
        b_params["vel_x_m_s"], b_params["vel_y_m_s"], b_params["vel_z_m_s"] = vp
        b_params["semi_major_axis_m"] = 0.0  # Use precomputed barycentric vectors directly
        if not show_orbits_global:
            b_params["show_trail"] = False

        body_json = apply_params_to_body(tmpl_cache[tkey], b_params, otype)
        body_json["Id"] = idx
        pid = b_spec.get("parent_id")
        parent_num = id_map.get(pid, -1) if pid else -1
        body_json["Parent"] = parent_num
        body_json["CustomOrbitParentId"] = parent_num
        body_json["RelativeTo"] = 1
        body_json["Header"]["LastModifiedUTC"] = now_utc
        entities.append(body_json)
        dist = math.sqrt(rp[0] * rp[0] + rp[1] * rp[1] + rp[2] * rp[2])
        max_r = max(max_r, dist, body_json["Radius"])

    sim["Entities"] = entities
    sim["Name"] = sim_name
    sim["Description"] = desc
    sim["Header"]["LastModifiedUTC"] = now_utc
    _apply_sim_settings(sim, sim_settings)

    cam_dist = max(max_r * 2.4, bodies_in[0].get("params", {}).get("radius_m", 6.957e8) * 5.0, 1e6)
    sim["Settings"]["CameraTargetId"] = 2
    sim["Settings"]["CameraTargetDistance"] = cam_dist
    sim["Settings"]["CameraPosition"] = f"{-cam_dist * 0.42:.8g};{cam_dist * 0.35:.8g};{-cam_dist * 0.84:.8g}"

    info["Name"] = sim_name
    info["Description"] = desc
    info["Header"]["LastModifiedUTC"] = now_utc

    sim_json_name = f"simulation-{safe_name}.json"
    thumb_name = f"simulation-{safe_name}-thumbnail.png"
    large_name = f"simulation-{safe_name}-large.jpg"
    surf_name = f"simulation-{safe_name}-surface.zip"
    ui_name = f"simulation-{safe_name}-ui-state.json"
    info_name = f"simulation-{safe_name}-info.json"

    id_main, id_thumb, id_large, id_surf, id_ui, id_info = (new_us_id() for _ in range(6))
    rev = manifest["Header"].get("BuildRevision", 47557)
    manifest["Header"]["LastModifiedUTC"] = now_utc
    manifest["Header"]["EntryPoint"] = id_main
    manifest["Header"]["EntryPoints"] = [id_main]
    manifest["Entries"] = [
        {"Name": sim_name, "AssetType": "JSON", "BaseType": "Simulation", "TypeName": "simulation.json", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": sim_json_name, "ID": id_main, "Dependencies": [{"$v": id_thumb}, {"$v": id_large}, {"$v": id_surf}, {"$v": id_ui}, {"$v": id_info}]},
        {"AssetType": "Thumbnail", "TypeName": "thumbnail.png", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": thumb_name, "ID": id_thumb, "Dependencies": []},
        {"AssetType": "Preview", "TypeName": "large.jpg", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": large_name, "ID": id_large, "Dependencies": []},
        {"AssetType": "Ubox", "BaseType": "SurfaceData", "TypeName": "surface.zip", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": surf_name, "ID": id_surf, "Dependencies": []},
        {"AssetType": "JSON", "BaseType": "UIState", "TypeName": "ui-state.json", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": ui_name, "ID": id_ui, "Dependencies": []},
        {"Name": f"simulation-{safe_name}-info", "AssetType": "JSON", "BaseType": "WorkshopItem", "TypeName": "info.json", "BuildRevision": rev, "LastModifiedUTC": now_utc, "Path": info_name, "ID": id_info, "Dependencies": []},
    ]

    p0 = bodies_in[0].get("params") or {}
    t0 = bodies_in[0].get("object_type", "planet")
    color_hex = str(p0.get("color_hex") or "#4A90E2")
    thumb_png = generate_thumbnail(color_hex, t0, (256, 256), "PNG")
    large_jpg = generate_thumbnail(color_hex, t0, (512, 512), "JPEG")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(sim_json_name, json.dumps(sim, separators=(",", ":")))
        zf.writestr(thumb_name, thumb_png)
        zf.writestr(large_name, large_jpg)
        zf.writestr(surf_name, surf_zip)
        zf.writestr(ui_name, json.dumps(ui_state, separators=(",", ":")))
        zf.writestr(info_name, json.dumps(info, separators=(",", ":")))
        zf.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
    return buf.getvalue(), f"{safe_name}.ubox"


SOLAR_MASS_KG_DFLT = 1.98847e30


def build_simulation_ubox_bytes(params: Dict[str, Any], object_type: str, filename_stem: Optional[str] = None) -> Tuple[bytes, str]:
    single_sys = {
        "name": params.get("name") or "Custom Simulation",
        "description": params.get("description") or "",
        "sim_settings": params,
        "bodies": [{"id": "primary", "parent_id": None, "object_type": object_type, "params": params}],
    }
    return build_system_simulation_ubox_bytes(single_sys, filename_stem=filename_stem)


def build_simulation_ubox(
    params: Dict[str, Any],
    object_type: str,
    output_dir: str = DEFAULT_SIMULATIONS_DIR,
    filename_stem: Optional[str] = None,
    overwrite: bool = False,
) -> str:
    if not os.path.isdir(output_dir):
        raise FileNotFoundError(f"Simulations folder does not exist: {output_dir}")
    raw, fname = build_simulation_ubox_bytes(params, object_type, filename_stem=filename_stem)
    out_path = _unique_ubox_path(output_dir, os.path.splitext(fname)[0], overwrite=overwrite)
    with open(out_path, "wb") as f:
        f.write(raw)
    return out_path


def build_system_simulation_ubox(
    system: Dict[str, Any],
    output_dir: str = DEFAULT_SIMULATIONS_DIR,
    filename_stem: Optional[str] = None,
    overwrite: bool = False,
) -> str:
    if not os.path.isdir(output_dir):
        raise FileNotFoundError(f"Simulations folder does not exist: {output_dir}")
    raw, fname = build_system_simulation_ubox_bytes(system, filename_stem=filename_stem)
    out_path = _unique_ubox_path(output_dir, os.path.splitext(fname)[0], overwrite=overwrite)
    with open(out_path, "wb") as f:
        f.write(raw)
    return out_path


# ---------------------------------------------------------------------------
# Loading Existing .ubox Objects & Simulations
# ---------------------------------------------------------------------------

def _infer_type_from_body(body: Dict[str, Any]) -> str:
    cat = (body.get("Category") or "planet").lower()
    comps = {c.get("$type"): c for c in body.get("Components", [])}
    cel = comps.get("Celestial", {})
    heat = comps.get("HeatComponent", {})
    cmp = comps.get("CompositionComponent", {})
    app = comps.get("AppearanceComponent", {})
    depots = cmp.get("depots") or {}
    mag = float(cel.get("MagneticField") or 0.0)
    rad = float(body.get("Radius") or 0.0)
    mass = float(body.get("Mass") or 0.0)
    temp = float(heat.get("SurfaceTemperature") or 0.0)

    if cat == "blackhole":
        return "blackhole"
    if cat == "star":
        if ("Degenerate Matter" in depots or mag >= 1e9) and rad < 50000:
            return "magnetar" if mag >= 1e14 else "pulsar"
        if "Degenerate Matter" in depots and rad < 3e7 and mass < 3e30:
            return "white_dwarf"
        if mass < 1.6e29 and mass > 1e28:
            return "brown_dwarf"
        if mass < 1.1e30 and temp <= 3900:
            return "red_dwarf"
        return "star"
    if cat == "planet":
        h_mass = float((depots.get("Hydrogen") or {}).get("Mass") or 0.0)
        tot_m = max(mass, 1.0)
        if h_mass / tot_m > 0.15 or len(((app.get("GasGiant") or {}).get("Colors") or [])) > 5:
            return "ice_giant" if (rad < 3.5e7 and float((depots.get("Water") or {}).get("Mass") or 0.0) / tot_m > 0.25) else "gas_giant"
        if temp >= 1100.0:
            return "lava_planet"
        if float((depots.get("Water") or {}).get("Mass") or 0.0) / tot_m >= 0.15:
            return "ocean_planet"
        return "planet"
    if cat == "sso":
        w_mass = float((depots.get("Water") or {}).get("Mass") or 0.0)
        tot_m = max(mass, 1.0)
        if rad < 50000 and w_mass / tot_m > 0.2:
            return "comet"
        if rad >= 400000:
            return "dwarf_planet"
        return "sso"
    return {"moon": "moon", "hso": "hso"}.get(cat, "planet")


def _body_to_state(body: Dict[str, Any], sim_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    from researcher import fill_and_estimate

    obj_type = _infer_type_from_body(body)
    partial: Dict[str, Any] = {
        "name": body.get("Name") or "Loaded Object",
        "description": body.get("Description") or "",
        "mass_kg": float(body.get("Mass") or 5.972e24),
        "radius_m": float(body.get("Radius") or 6.371e6),
        "density_kg_m3": float(body.get("Density") or 5514.0),
        "age_years": float(body.get("Age") or 0.0) / YEAR_S,
        "lock_rotation": bool(body.get("LockRotation", False)),
        "use_custom_color": bool(body.get("UserChangedColor", False)),
    }

    # Parse AngularVelocity
    av = str(body.get("AngularVelocity") or "0;0;0").split(";")
    if len(av) == 3:
        try:
            vy = float(av[1])
            if abs(vy) > 1e-18:
                period_h = (2.0 * math.pi) / (abs(vy) * 3600.0)
                partial["rotation_period_hours"] = period_h if vy < 0 else -period_h
        except ValueError:
            pass

    # Parse Position / Velocity
    pos_p = str(body.get("Position") or "0;0;0").split(";")
    vel_p = str(body.get("Velocity") or "0;0;0").split(";")
    if len(pos_p) == 3 and len(vel_p) == 3:
        try:
            partial["pos_x_m"], partial["pos_y_m"], partial["pos_z_m"] = map(float, pos_p)
            partial["vel_x_m_s"], partial["vel_y_m_s"], partial["vel_z_m_s"] = map(float, vel_p)
        except ValueError:
            pass

    for comp in body.get("Components", []):
        ct = comp.get("$type")
        if ct == "Celestial":
            partial["atmosphere_mass_kg"] = float(comp.get("AtmosphereMass") or 0.0)
            partial["atmosphere_layers"] = int(comp.get("AtmosphereLayers") or 0)
            partial["mean_molecular_weight"] = float(comp.get("MeanMolecularWeightDryAir") or 28.97)
            partial["degrees_of_freedom"] = int(comp.get("DegreesOfFreedom") or 5)
            partial["atm_height_multiplier"] = float(comp.get("AtmosphereHeightMultiplier") or 1.0)
            partial["emissivity_ir"] = float(comp.get("EmissivityIR") or 0.8)
            partial["luminosity_w"] = float(comp.get("Luminosity") or 0.0)
            partial["magnetic_field_gauss"] = float(comp.get("MagneticField") or 0.0)
            partial["mag_pole_angle_deg"] = float(comp.get("MagPoleAngle") or 0.0)
            partial["stabilize_temp"] = bool(comp.get("NeedsStabilization", False))
        elif ct == "HeatComponent":
            partial["surface_temp_k"] = float(comp.get("SurfaceTemperature") or 0.0)
            partial["albedo"] = float(comp.get("Albedo") or 0.0)
            partial["heat_glow"] = bool(comp.get("EmitsLight", True))
            if comp.get("SpecificHeatCapacity"):
                partial["specific_heat_cp"] = float(comp["SpecificHeatCapacity"])
        elif ct == "SurfaceGridComponent":
            partial["elevation_span_ratio"] = float(comp.get("ElevationToRadiusRatio") or 0.0)
        elif ct == "AppearanceComponent":
            if "UseHeightMap0" in comp:
                partial["show_elevation_map"] = bool(comp["UseHeightMap0"])
            pl = comp.get("Planet")
            if isinstance(pl, dict):
                partial["show_atmosphere"] = bool(pl.get("ShowAtmosphere", False))
                partial["show_clouds"] = bool(pl.get("ShowAtmosphereClouds", False))
                partial["use_water"] = bool(pl.get("UseWater", False))
                partial["use_ice"] = bool(pl.get("UseIce", False))
                partial["use_snow"] = bool(pl.get("UseSnow", False))
                partial["use_vegetation"] = bool(pl.get("UseVegetation", False))
                partial["use_city_lights"] = bool(pl.get("UseDynamicEmissive", False))
                partial["cloud_coverage"] = float(pl.get("CloudCoverage") or 0.0) * 100.0
                partial["cloud_opacity"] = float(pl.get("CloudOpacity") or 0.0) * 100.0
                partial["atm_opacity_pct"] = float(pl.get("customAtmosphereOpacity") or 0.0) * 100.0
        elif ct == "TrailComponent":
            partial["show_trail"] = float(comp.get("Opacity", 1.0)) > 0.0
        elif ct == "CompositionComponent":
            partial["simulate_radius"] = bool(comp.get("SimulateRadius", False))
            depots = comp.get("depots") or {}
            tot = sum(float(v.get("Mass") or 0.0) for v in depots.values())
            if tot > 0:
                mat_keys = {
                    "Iron": "comp_iron_pct", "Silicate": "comp_silicate_pct", "Water": "comp_water_pct",
                    "Hydrogen": "comp_gas_pct", "Helium": "comp_helium_pct", "Carbon Dioxide": "comp_co2_pct",
                    "Nitrogen": "comp_nitrogen_pct", "Oxygen": "comp_oxygen_pct", "Methane": "comp_methane_pct",
                    "Sulfur Dioxide": "comp_so2_pct", "Argon": "comp_argon_pct", "Ammonia": "comp_ammonia_pct",
                    "Degenerate Matter": "comp_degenerate_pct",
                }
                for mname, pkey in mat_keys.items():
                    partial[pkey] = round((float((depots.get(mname) or {}).get("Mass") or 0.0) / tot) * 100.0, 3)

    if sim_data:
        partial["sim_target_speed"] = float(sim_data.get("TargetTimeStepPerRealSec") or 4800.0)
        partial["sim_gravity_const"] = float(sim_data.get("Gravity") or 6.6740831e-11)
        partial["sim_gravity"] = partial["sim_gravity_const"] > 0
        partial["sim_constant_com"] = bool(sim_data.get("ConstantCenterOfMass", False))
        partial["sim_auto_limit_speed"] = bool(sim_data.get("AdaptiveIntegration", True))
        partial["sim_accuracy_mult"] = round(float(sim_data.get("Accuracy") or 2.33333333333333) / 2.33333333333333, 3)
        s = sim_data.get("Settings") or {}
        if isinstance(s, dict):
            partial["sim_tidal_heating"] = float(s.get("TidalHeatingMultiplier") or 1.0)
            partial["sim_cooling_mult"] = float(s.get("CoolingMultiplier") or 1.0)
            partial["sim_heating_cooling"] = partial["sim_cooling_mult"] > 0.0
            partial["sim_volatile_accel"] = float(s.get("VolatileAccelerationMultiplier") or 1.0)
            partial["sim_mass_loss_mult"] = float(s.get("VolatilityMassMultiplier") or 1.0)
            partial["sim_volatiles_mult"] = float(s.get("VolatileSpeedMultiplier") or 1.0)
            partial["sim_volatiles"] = partial["sim_volatiles_mult"] > 0.0
            partial["sim_prominence_freq"] = float(s.get("ProminenceFrequencyMultiplier") or 1.0)
            partial["sim_prominence_dur"] = float(s.get("ProminenceDurationMultiplier") or 1.0)
            partial["sim_stellar_prominences"] = partial["sim_prominence_freq"] > 0.0
            partial["sim_light_intensity"] = float(s.get("LightIntensity") or 1.0)
            if isinstance(s.get("View"), dict):
                partial["sim_enhance_detail"] = bool(s["View"].get("EnhanceSurfaceDetail", True))
                partial["sim_enhanced_star_surface"] = bool(s["View"].get("EnhancedStarSurface", True))

    sources = {k: "Loaded .ubox" for k in partial}
    trusts = {k: "user" for k in partial}
    return fill_and_estimate(partial, sources, obj_type, trust_overrides=trusts, fetch_mode="user")


def list_userdata_ubox(userdata_dir: str = DEFAULT_USERDATA_DIR) -> Dict[str, Any]:
    result = {"objects": [], "simulations": []}
    obj_dir = os.path.join(userdata_dir, "Objects")
    sim_dir = os.path.join(userdata_dir, "Simulations")
    if os.path.isdir(obj_dir):
        result["objects"] = sorted(f for f in os.listdir(obj_dir) if f.lower().endswith(".ubox"))
    if os.path.isdir(sim_dir):
        result["simulations"] = sorted(f for f in os.listdir(sim_dir) if f.lower().endswith(".ubox"))
    return result


def load_ubox_to_state(ubox_path: str) -> Dict[str, Any]:
    """Read an existing Object or Simulation .ubox into tool state (plus multi-body system if applicable)."""
    if not os.path.isfile(ubox_path):
        raise FileNotFoundError(f"File not found: {ubox_path}")

    with zipfile.ZipFile(ubox_path, "r") as zf:
        names = zf.namelist()
        body = None
        sim_data = None
        obj_files = [n for n in names if n.startswith("object-") and n.endswith(".json") and not n.endswith("-surface.json")]
        sim_files = [n for n in names if n.startswith("simulation-") and n.endswith(".json") and not n.endswith("-info.json") and not n.endswith("-ui-state.json")]
        if obj_files:
            body = json.loads(zf.read(obj_files[0]).decode("utf-8"))
        elif sim_files:
            sim_data = json.loads(zf.read(sim_files[0]).decode("utf-8"))
            entities = [e for e in sim_data.get("Entities", []) if e.get("Name") != "CameraDummy"]
            if entities:
                body = entities[0]

    if not body:
        raise ValueError("No Body entity found in .ubox file.")

    res = _body_to_state(body, sim_data=sim_data)
    res["summary"] = res["params"].get("description") or f"Loaded from {os.path.basename(ubox_path)}"
    if sim_data:
        entities = [e for e in sim_data.get("Entities", []) if e.get("Name") != "CameraDummy"]
        if len(entities) >= 1:
            sys_bodies = []
            for e in entities:
                st = _body_to_state(e, sim_data=sim_data)
                eid = str(e.get("Id"))
                pid = str(e.get("Parent")) if (e.get("Parent") is not None and e.get("Parent") > 0) else None
                sys_bodies.append({
                    "id": f"body_{eid}",
                    "parent_id": f"body_{pid}" if pid else None,
                    "object_type": st["object_type"],
                    "params": st["params"],
                    "meta": st["meta"],
                })
            res["system"] = {
                "name": sim_data.get("Name") or res["params"]["name"],
                "description": sim_data.get("Description") or "",
                "sim_settings": {k: res["params"][k] for k in res["params"] if k.startswith("sim_")},
                "bodies": sys_bodies,
                "stability_notes": [],
            }
    return res
