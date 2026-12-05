"""Universe Sandbox (.ubox) Object and Simulation package builder."""

import base64
import copy
import datetime
import json
import math
import os
import re
import uuid
import zipfile
from typing import Any, Dict, Optional, Tuple

from PIL import Image, ImageDraw

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

DEFAULT_USERDATA_DIR = r"E:\Universe Sandbox\UserData"
DEFAULT_OBJECTS_DIR = os.path.join(DEFAULT_USERDATA_DIR, "Objects")
DEFAULT_SIMULATIONS_DIR = os.path.join(DEFAULT_USERDATA_DIR, "Simulations")

TYPE_TO_TEMPLATE = {
    "planet": "planet",
    "gas_giant": "gas_giant",
    "star": "star",
    "pulsar": "star",
    "magnetar": "star",
    "moon": "moon",
    "sso": "sso",
    "comet": "comet",
    "blackhole": "blackhole",
    "hso": "hso",
}

TYPE_TO_BODY_CATEGORY = {
    "planet": "planet",
    "gas_giant": "planet",
    "star": "star",
    "pulsar": "star",
    "magnetar": "star",
    "moon": "moon",
    "sso": "sso",
    "comet": "sso",
    "blackhole": "blackhole",
    "hso": "hso",
}

TYPE_TO_CELESTIAL_CATEGORY = {
    "blackhole": 1,
    "star": 2,
    "pulsar": 2,
    "magnetar": 2,
    "planet": 3,
    "gas_giant": 3,
    "moon": 3,
    "sso": 3,
    "comet": 3,
    "hso": 4,
}


def new_us_id() -> str:
    """Generate a 22-character URL-safe base64 ID matching Universe Sandbox format."""
    return base64.urlsafe_b64encode(uuid.uuid4().bytes).decode("ascii").rstrip("=")


def sanitize_filename(name: str) -> str:
    """Sanitize an object name for safe Windows filenames."""
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "").strip())
    cleaned = cleaned.strip(". ")
    return cleaned or "Custom_Object"


def utc_now_str() -> str:
    """Return UTC timestamp in Universe Sandbox manifest format."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def check_userdata_paths(userdata_dir: str = DEFAULT_USERDATA_DIR) -> Dict[str, Any]:
    """Verify UserData, Objects, and Simulations folders exist on disk."""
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


def _rgb_to_us_rgba(r: int, g: int, b: int, a: float = 1.0) -> str:
    return f"RGBA({r/255.0:.3f}, {g/255.0:.3f}, {b/255.0:.3f}, {a:.3f})"


def generate_thumbnail(
    color_hex: str,
    object_type: str,
    size: Tuple[int, int] = (256, 256),
    fmt: str = "PNG",
) -> bytes:
    """Render a clean space-themed thumbnail image in memory."""
    import io

    w, h = size
    img = Image.new("RGB", (w, h), (8, 10, 18))
    draw = ImageDraw.Draw(img)
    r, g, b = _hex_to_rgb(color_hex)

    cx, cy = w // 2, h // 2
    rad = int(min(w, h) * 0.34)

    if object_type == "blackhole":
        # Glowing accretion ring around black core
        for step in range(18, 0, -1):
            frac = step / 18.0
            rr = int(rad * (1.0 + frac * 0.45))
            c = (int(r * (1 - frac * 0.5)), int(g * (1 - frac * 0.5)), int(b * (1 - frac * 0.5)))
            draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=c)
        draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(0, 0, 0))
    else:
        for step in range(20, 0, -1):
            frac = step / 20.0
            rr = int(rad * frac)
            shade = 0.35 + 0.65 * (1.0 - frac * 0.5)
            c = (min(255, int(r * shade)), min(255, int(g * shade)), min(255, int(b * shade)))
            draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=c)

    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _get_float(params: Dict[str, Any], key: str, default: float) -> float:
    try:
        val = params.get(key)
        if val is None or val == "":
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def apply_params_to_body(body: Dict[str, Any], params: Dict[str, Any], object_type: str) -> Dict[str, Any]:
    """Apply user-edited parameters onto a Universe Sandbox Body JSON dictionary."""
    b = copy.deepcopy(body)
    name = str(params.get("name") or b.get("Name") or "Custom Object").strip()
    mass = max(_get_float(params, "mass_kg", b.get("Mass", 5.972e24)), 1.0)
    radius = max(_get_float(params, "radius_m", b.get("Radius", 6.371e6)), 1.0)

    volume = (4.0 / 3.0) * math.pi * (radius ** 3)
    density = _get_float(params, "density_kg_m3", mass / volume if volume > 0 else 5514.0)
    age_s = _get_float(params, "age_years", 4.5e9) * 31557600.0

    b["Name"] = name
    b["Mass"] = mass
    b["PhysicsMass"] = mass
    b["Radius"] = radius
    b["Density"] = density
    b["Age"] = age_s
    b["DatabaseID"] = str(uuid.uuid4())
    b["LockRotation"] = bool(params.get("lock_rotation", False))
    b["Category"] = TYPE_TO_BODY_CATEGORY.get(object_type, "planet")
    if params.get("description"):
        b["Description"] = str(params["description"])

    # Obliquity (Axial Tilt) -> Orientation quaternion around X axis
    obliq_rad = math.radians(_get_float(params, "obliquity_deg", 0.0))
    qx = math.sin(obliq_rad / 2.0)
    qw = math.cos(obliq_rad / 2.0)
    b["Orientation"] = f"{qx:.7g};0;0;{qw:.7g}"

    # Rotation period -> AngularVelocity (rad/s around Y axis)
    rot_hours = _get_float(params, "rotation_period_hours", 24.0)
    if params.get("tidally_locked") and _get_float(params, "orbital_period_days", 0.0) > 0:
        rot_hours = _get_float(params, "orbital_period_days", 1.0) * 24.0
    if rot_hours != 0:
        omega = (2.0 * math.pi) / (rot_hours * 3600.0)
        b["AngularVelocity"] = f"0;{omega:.10g};0"

    # Color
    color_hex = str(params.get("color_hex") or "#4A90E2")
    cr, cg, cb = _hex_to_rgb(color_hex)
    rgba = _rgb_to_us_rgba(cr, cg, cb, 1.0)
    b["Color"] = rgba
    b["DefaultGUIColor"] = rgba

    # Orbital Elements -> 3D Position & Velocity
    a_m = _get_float(params, "semi_major_axis_m", 0.0)
    ecc = min(max(_get_float(params, "eccentricity", 0.0), 0.0), 0.99)
    inc = math.radians(_get_float(params, "inclination_deg", 0.0))
    argp = math.radians(_get_float(params, "arg_pericenter_deg", 0.0))
    lan = math.radians(_get_float(params, "long_asc_node_deg", 0.0))
    nu = math.radians(_get_float(params, "true_anomaly_deg", 0.0))
    v_orb = _get_float(params, "orbital_velocity_m_s", 0.0)

    if a_m > 0:
        r_dist = a_m * (1.0 - ecc * ecc) / (1.0 + ecc * math.cos(nu))
        x_orb = r_dist * math.cos(nu)
        z_orb = r_dist * math.sin(nu)
        # Rotate by argp, inc, lan (Y-up coordinate system)
        cos_l, sin_l = math.cos(lan), math.sin(lan)
        cos_i, sin_i = math.cos(inc), math.sin(inc)
        cos_w, sin_w = math.cos(argp), math.sin(argp)
        px = (cos_l * cos_w - sin_l * sin_w * cos_i) * x_orb + (-cos_l * sin_w - sin_l * cos_w * cos_i) * z_orb
        py = (sin_w * sin_i) * x_orb + (cos_w * sin_i) * z_orb
        pz = (sin_l * cos_w + cos_l * sin_w * cos_i) * x_orb + (-sin_l * sin_w + cos_l * cos_w * cos_i) * z_orb
        b["Position"] = f"{px:.8g};{py:.8g};{pz:.8g}"
        vx = -v_orb * math.sin(nu + argp) * cos_l
        vy = v_orb * math.sin(inc) * math.cos(nu + argp)
        vz = v_orb * math.cos(nu + argp) * cos_l
        b["Velocity"] = f"{vx:.8g};{vy:.8g};{vz:.8g}"
    else:
        b["Position"] = "0;0;0"
        b["Velocity"] = f"0;0;{v_orb}"

    # Components
    temp_k = max(_get_float(params, "surface_temp_k", 288.0), 2.7)
    albedo = min(max(_get_float(params, "albedo", 0.3), 0.0), 1.0)
    atm_mass = max(_get_float(params, "atmosphere_mass_kg", 0.0), 0.0)
    atm_layers = int(max(_get_float(params, "atmosphere_layers", 215), 0))
    mag_field = max(_get_float(params, "magnetic_field_gauss", 0.0), 0.0)
    mag_angle = _get_float(params, "mag_pole_angle_deg", 0.0)
    luminosity = max(_get_float(params, "luminosity_w", 0.0), 0.0)
    emissivity = min(max(_get_float(params, "emissivity_ir", 0.8), 0.0), 1.0)
    elev_ratio = max(_get_float(params, "elevation_span_ratio", 0.0025), 0.0)
    cloud_cov = min(max(_get_float(params, "cloud_coverage", 35.0) / 100.0, 0.0), 1.0)
    cloud_op = min(max(_get_float(params, "cloud_opacity", 80.0) / 100.0, 0.0), 1.0)

    comp_map = [
        ("Iron", "comp_iron_pct", 30.0),
        ("Silicate", "comp_silicate_pct", 60.0),
        ("Water", "comp_water_pct", 5.0),
        ("Hydrogen", "comp_gas_pct", 5.0),
        ("Helium", "comp_helium_pct", 0.0),
        ("Carbon Dioxide", "comp_co2_pct", 0.0),
        ("Nitrogen", "comp_nitrogen_pct", 0.0),
        ("Oxygen", "comp_oxygen_pct", 0.0),
        ("Methane", "comp_methane_pct", 0.0),
        ("Sulfur Dioxide", "comp_so2_pct", 0.0),
        ("Argon", "comp_argon_pct", 0.0),
        ("Ammonia", "comp_ammonia_pct", 0.0),
    ]
    comp_vals = {name: max(_get_float(params, key, dflt), 0.0) for name, key, dflt in comp_map}
    water_pct = comp_vals["Water"]
    total_pct = sum(comp_vals.values())
    if total_pct <= 0:
        comp_vals["Iron"], comp_vals["Silicate"], comp_vals["Water"], comp_vals["Hydrogen"] = 30.0, 60.0, 5.0, 5.0
        total_pct = 100.0

    for comp in b.get("Components", []):
        ctype = comp.get("$type")
        if ctype == "Celestial":
            comp["AtmosphereMass"] = atm_mass
            comp["AtmosphereLayers"] = atm_layers
            comp["MeanMolecularWeightDryAir"] = max(_get_float(params, "mean_molecular_weight", 28.97), 1.0)
            comp["DegreesOfFreedom"] = int(max(_get_float(params, "degrees_of_freedom", 5), 3))
            comp["AtmosphereHeightMultiplier"] = max(_get_float(params, "atm_height_multiplier", 1.0), 0.0)
            comp["MagneticField"] = mag_field
            comp["MagPoleAngle"] = mag_angle
            comp["Luminosity"] = luminosity
            comp["EmissivityIR"] = emissivity
            comp["Category"] = TYPE_TO_CELESTIAL_CATEGORY.get(object_type, 3)
            if object_type in ("star", "pulsar", "magnetar"):
                comp["StarType"] = 1
            else:
                comp["StarType"] = 0
        elif ctype == "HeatComponent":
            comp["SurfaceTemperature"] = temp_k
            comp["StartingTemperature"] = temp_k
            comp["Albedo"] = albedo
            comp["EmitsLight"] = bool(params.get("heat_glow", True))
            if object_type in ("star", "pulsar", "magnetar"):
                comp["CustomLuminosity"] = luminosity
        elif ctype == "SurfaceGridComponent":
            comp["ElevationToRadiusRatio"] = elev_ratio
        elif ctype == "CompositionComponent":
            comp["targetRadius"] = radius
            comp["depots"] = {
                mat: {"Mass": mass * (pct / total_pct), "LockSurfaceTracking": False}
                for mat, pct in comp_vals.items()
                if pct > 0
            }
        elif ctype == "AppearanceComponent":
            # Drive surface & atmosphere visuals from actual physical parameters
            if object_type in ("planet", "moon", "sso", "comet"):
                # Clear hardcoded Earth photo texture so procedural terrain, temp & atmosphere show
                if name.lower() not in ("earth", "mars", "venus", "mercury", "moon", "pluto"):
                    comp["ColorMapSource"] = ""
                    comp["UseDiffuse"] = False
                if "Planet" in comp and isinstance(comp["Planet"], dict):
                    pl = comp["Planet"]
                    pl["ShowAtmosphere"] = bool(params.get("show_atmosphere", atm_mass > 1e12))
                    pl["ShowAtmosphereClouds"] = bool(params.get("show_clouds", atm_mass > 1e16))
                    pl["CloudCoverage"] = cloud_cov
                    pl["CloudOpacity"] = cloud_op
                    pl["UseWater"] = bool(params.get("use_water", False))
                    pl["UseIce"] = bool(params.get("use_ice", water_pct > 0.1 and temp_k < 295.0))
                    pl["UseSnow"] = bool(params.get("use_snow", temp_k < 295.0))
                    pl["UseVegetation"] = bool(params.get("use_vegetation", False))
                    pl["UseDynamicEmissive"] = bool(params.get("use_city_lights", False))
                    # Terrain colors driven by temperature & composition
                    if temp_k >= 1100.0:
                        t_cols = [
                            "RGBA(0.950, 0.350, 0.080, 1.000)",
                            "RGBA(0.320, 0.160, 0.120, 1.000)",
                            "RGBA(0.140, 0.100, 0.100, 1.000)",
                        ]
                    elif temp_k <= 180.0:
                        t_cols = [
                            "RGBA(0.840, 0.900, 0.960, 1.000)",
                            "RGBA(0.580, 0.650, 0.740, 1.000)",
                            "RGBA(0.360, 0.410, 0.480, 1.000)",
                        ]
                    elif water_pct >= 20.0:
                        t_cols = [
                            "RGBA(0.180, 0.440, 0.680, 1.000)",
                            "RGBA(0.360, 0.520, 0.340, 1.000)",
                            "RGBA(0.580, 0.540, 0.460, 1.000)",
                        ]
                    else:
                        t_cols = [
                            "RGBA(0.620, 0.500, 0.380, 1.000)",
                            "RGBA(0.450, 0.360, 0.290, 1.000)",
                            "RGBA(0.280, 0.240, 0.210, 1.000)",
                        ]
                    pl["Colors"] = t_cols
                    pl["originalColors"] = list(t_cols)
                    pl["customColors"] = list(t_cols)
                    if atm_mass > 1e12:
                        pl["AtmosphereColor"] = "RGBA(0.320, 0.620, 0.980, 1.000)"
                        pl["originalAtmosphereColor"] = "RGBA(0.320, 0.620, 0.980, 1.000)"
            if params.get("use_custom_color"):
                comp["Tint"] = rgba
                if object_type == "blackhole" and "BlackHole" in comp:
                    comp["BlackHole"]["Color"] = rgba
                    comp["BlackHole"]["customColor"] = rgba
                    comp["BlackHole"]["ColorMode"] = 1
        elif ctype == "TrailComponent":
            # Reset trail positions to current body position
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


def build_object_ubox(
    params: Dict[str, Any],
    object_type: str,
    output_dir: str = DEFAULT_OBJECTS_DIR,
    filename_stem: Optional[str] = None,
    overwrite: bool = False,
) -> str:
    """Create a valid Universe Sandbox Object .ubox in output_dir and return its path."""
    if not os.path.isdir(output_dir):
        raise FileNotFoundError(f"Objects folder does not exist: {output_dir}")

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

    json_name = f"object-{safe_name}.json"
    png_name = f"object-{safe_name}.png"
    sjson_name = f"object-{safe_name}-surface.json"
    sdata_name = f"object-{safe_name}-data.surface"

    id_main = new_us_id()
    id_png = new_us_id()
    id_sjson = new_us_id()
    id_sdata = new_us_id()

    manifest["Header"]["LastModifiedUTC"] = now_utc
    manifest["Header"]["EntryPoint"] = id_main
    manifest["Header"]["EntryPoints"] = [id_main]
    manifest["Entries"] = [
        {
            "Name": body["Name"],
            "AssetType": "JSON",
            "BaseType": "Object",
            "TypeName": "body.json",
            "BuildRevision": manifest["Header"].get("BuildRevision", 47557),
            "LastModifiedUTC": now_utc,
            "Path": json_name,
            "ID": id_main,
            "Dependencies": [{"$v": id_png}, {"$v": id_sjson}, {"$v": id_sdata}],
        },
        {
            "AssetType": "Thumbnail",
            "TypeName": "thumbnail.png",
            "BuildRevision": manifest["Header"].get("BuildRevision", 47557),
            "LastModifiedUTC": now_utc,
            "Path": png_name,
            "ID": id_png,
            "Dependencies": [],
        },
        {
            "Name": f"object-{safe_name}-surface",
            "AssetType": "JSON",
            "BaseType": "SurfaceData",
            "TypeName": "surface.json",
            "BuildRevision": manifest["Header"].get("BuildRevision", 47557),
            "LastModifiedUTC": now_utc,
            "Path": sjson_name,
            "ID": id_sjson,
            "Dependencies": [],
        },
        {
            "Name": f"object-{safe_name}-data",
            "AssetType": "Texture",
            "BaseType": "SurfaceData",
            "TypeName": "data.surface",
            "BuildRevision": manifest["Header"].get("BuildRevision", 47557),
            "LastModifiedUTC": now_utc,
            "Path": sdata_name,
            "ID": id_sdata,
            "Dependencies": [],
        },
    ]

    thumb_bytes = generate_thumbnail(str(params.get("color_hex") or "#4A90E2"), object_type, (256, 256), "PNG")
    out_path = _unique_ubox_path(output_dir, safe_name, overwrite=overwrite)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(json_name, json.dumps(body, separators=(",", ":")))
        zf.writestr(png_name, thumb_bytes)
        zf.writestr(sjson_name, json.dumps(surf_json, separators=(",", ":")))
        zf.writestr(sdata_name, surf_data)
        zf.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
    return out_path


def build_simulation_ubox(
    params: Dict[str, Any],
    object_type: str,
    output_dir: str = DEFAULT_SIMULATIONS_DIR,
    filename_stem: Optional[str] = None,
    overwrite: bool = False,
) -> str:
    """Create a valid Universe Sandbox Simulation .ubox containing the custom object."""
    if not os.path.isdir(output_dir):
        raise FileNotFoundError(f"Simulations folder does not exist: {output_dir}")

    tkey = TYPE_TO_TEMPLATE.get(object_type, "planet")
    obj_tdir = os.path.join(TEMPLATES_DIR, "objects", tkey)
    sim_tdir = os.path.join(TEMPLATES_DIR, "simulation")

    with open(os.path.join(obj_tdir, "object-TEMPLATE.json"), encoding="utf-8") as f:
        body_tmpl = json.load(f)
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

    body = apply_params_to_body(body_tmpl, params, object_type)
    safe_name = sanitize_filename(filename_stem or body["Name"])
    now_utc = utc_now_str()

    # Place object at origin in simulation with Id=2, CameraDummy at Id=1
    body["Id"] = 2
    body["Parent"] = -1
    body["RelativeTo"] = 1
    body["Position"] = "0;0;0"
    body["Velocity"] = "0;0;0"
    body["Header"]["LastModifiedUTC"] = now_utc

    cam_dummy = copy.deepcopy(sim["Entities"][0])
    cam_dummy["Id"] = 1
    sim["Entities"] = [cam_dummy, body]
    sim["Name"] = body["Name"]
    sim["Description"] = str(params.get("description") or f"Created with US Object Creator: {body['Name']}")
    sim["Header"]["LastModifiedUTC"] = now_utc
    sim["Gravity"] = _get_float(params, "sim_gravity_const", 6.6740831e-11) if params.get("sim_gravity", True) else 0.0
    sim["TargetTimeStepPerRealSec"] = _get_float(params, "sim_target_speed", 4800.0)
    if "Settings" in sim and isinstance(sim["Settings"], dict):
        sim["Settings"]["TidalHeatingMultiplier"] = _get_float(params, "sim_tidal_heating", 1.0)
        sim["Settings"]["ProminenceFrequencyMultiplier"] = _get_float(params, "sim_prominence_freq", 1.0)
        sim["Settings"]["ProminenceDurationMultiplier"] = _get_float(params, "sim_prominence_dur", 1.0)
        sim["Settings"]["VolatileSpeedMultiplier"] = _get_float(params, "sim_volatiles_mult", 1.0)
        if "View" in sim["Settings"] and isinstance(sim["Settings"]["View"], dict):
            sim["Settings"]["View"]["EnhanceSurfaceDetail"] = bool(params.get("sim_enhance_detail", True))
    cam_dist = max(body["Radius"] * 4.5, 1e6)
    sim["Settings"]["CameraTargetId"] = 2
    sim["Settings"]["CameraTargetDistance"] = cam_dist
    sim["Settings"]["CameraPosition"] = f"{-cam_dist * 0.4};{cam_dist * 0.3};{-cam_dist * 0.85}"

    info["Name"] = body["Name"]
    info["Description"] = sim["Description"]
    info["Header"]["LastModifiedUTC"] = now_utc

    sim_json_name = f"simulation-{safe_name}.json"
    thumb_name = f"simulation-{safe_name}-thumbnail.png"
    large_name = f"simulation-{safe_name}-large.jpg"
    surf_name = f"simulation-{safe_name}-surface.zip"
    ui_name = f"simulation-{safe_name}-ui-state.json"
    info_name = f"simulation-{safe_name}-info.json"

    id_main = new_us_id()
    id_thumb = new_us_id()
    id_large = new_us_id()
    id_surf = new_us_id()
    id_ui = new_us_id()
    id_info = new_us_id()
    rev = manifest["Header"].get("BuildRevision", 47557)

    manifest["Header"]["LastModifiedUTC"] = now_utc
    manifest["Header"]["EntryPoint"] = id_main
    manifest["Header"]["EntryPoints"] = [id_main]
    manifest["Entries"] = [
        {
            "Name": body["Name"],
            "AssetType": "JSON",
            "BaseType": "Simulation",
            "TypeName": "simulation.json",
            "BuildRevision": rev,
            "LastModifiedUTC": now_utc,
            "Path": sim_json_name,
            "ID": id_main,
            "Dependencies": [
                {"$v": id_thumb},
                {"$v": id_large},
                {"$v": id_surf},
                {"$v": id_ui},
                {"$v": id_info},
            ],
        },
        {
            "AssetType": "Thumbnail",
            "TypeName": "thumbnail.png",
            "BuildRevision": rev,
            "LastModifiedUTC": now_utc,
            "Path": thumb_name,
            "ID": id_thumb,
            "Dependencies": [],
        },
        {
            "AssetType": "Preview",
            "TypeName": "large.jpg",
            "BuildRevision": rev,
            "LastModifiedUTC": now_utc,
            "Path": large_name,
            "ID": id_large,
            "Dependencies": [],
        },
        {
            "AssetType": "Ubox",
            "BaseType": "SurfaceData",
            "TypeName": "surface.zip",
            "BuildRevision": rev,
            "LastModifiedUTC": now_utc,
            "Path": surf_name,
            "ID": id_surf,
            "Dependencies": [],
        },
        {
            "AssetType": "JSON",
            "BaseType": "UIState",
            "TypeName": "ui-state.json",
            "BuildRevision": rev,
            "LastModifiedUTC": now_utc,
            "Path": ui_name,
            "ID": id_ui,
            "Dependencies": [],
        },
        {
            "Name": f"simulation-{safe_name}-info",
            "AssetType": "JSON",
            "BaseType": "WorkshopItem",
            "TypeName": "info.json",
            "BuildRevision": rev,
            "LastModifiedUTC": now_utc,
            "Path": info_name,
            "ID": id_info,
            "Dependencies": [],
        },
    ]

    color_hex = str(params.get("color_hex") or "#4A90E2")
    thumb_png = generate_thumbnail(color_hex, object_type, (256, 256), "PNG")
    large_jpg = generate_thumbnail(color_hex, object_type, (512, 512), "JPEG")

    out_path = _unique_ubox_path(output_dir, safe_name, overwrite=overwrite)
    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(sim_json_name, json.dumps(sim, separators=(",", ":")))
        zf.writestr(thumb_name, thumb_png)
        zf.writestr(large_name, large_jpg)
        zf.writestr(surf_name, surf_zip)
        zf.writestr(ui_name, json.dumps(ui_state, separators=(",", ":")))
        zf.writestr(info_name, json.dumps(info, separators=(",", ":")))
        zf.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
    return out_path


def list_userdata_ubox(userdata_dir: str = DEFAULT_USERDATA_DIR) -> Dict[str, Any]:
    """List available .ubox files in Objects\\ and Simulations\\ (read-only)."""
    result = {"objects": [], "simulations": []}
    obj_dir = os.path.join(userdata_dir, "Objects")
    sim_dir = os.path.join(userdata_dir, "Simulations")
    if os.path.isdir(obj_dir):
        result["objects"] = sorted(
            f for f in os.listdir(obj_dir) if f.lower().endswith(".ubox")
        )
    if os.path.isdir(sim_dir):
        result["simulations"] = sorted(
            f for f in os.listdir(sim_dir) if f.lower().endswith(".ubox")
        )
    return result


def load_ubox_to_state(ubox_path: str) -> Dict[str, Any]:
    """Read an existing Object or Simulation .ubox (read-only) into tool state."""
    from researcher import fill_and_estimate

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

    cat = (body.get("Category") or "planet").lower()
    cat_map = {"star": "star", "blackhole": "blackhole", "moon": "moon", "sso": "sso", "hso": "hso", "planet": "planet"}
    obj_type = cat_map.get(cat, "planet")

    partial: Dict[str, Any] = {
        "name": body.get("Name") or "Loaded Object",
        "description": body.get("Description") or "",
        "mass_kg": float(body.get("Mass") or 5.972e24),
        "radius_m": float(body.get("Radius") or 6.371e6),
        "density_kg_m3": float(body.get("Density") or 5514.0),
        "age_years": float(body.get("Age") or 0.0) / 31557600.0,
        "lock_rotation": bool(body.get("LockRotation", False)),
    }
    sources = {k: "Loaded .ubox" for k in partial}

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
        elif ct == "HeatComponent":
            partial["surface_temp_k"] = float(comp.get("SurfaceTemperature") or 288.0)
            partial["albedo"] = float(comp.get("Albedo") or 0.3)
            partial["heat_glow"] = bool(comp.get("EmitsLight", True))
        elif ct == "SurfaceGridComponent":
            partial["elevation_span_ratio"] = float(comp.get("ElevationToRadiusRatio") or 0.0025)
        elif ct == "CompositionComponent":
            depots = comp.get("depots") or {}
            tot = sum(float(v.get("Mass") or 0.0) for v in depots.values())
            if tot > 0:
                mat_keys = {
                    "Iron": "comp_iron_pct", "Silicate": "comp_silicate_pct", "Water": "comp_water_pct",
                    "Hydrogen": "comp_gas_pct", "Helium": "comp_helium_pct", "Carbon Dioxide": "comp_co2_pct",
                    "Nitrogen": "comp_nitrogen_pct", "Oxygen": "comp_oxygen_pct", "Methane": "comp_methane_pct",
                    "Sulfur Dioxide": "comp_so2_pct", "Argon": "comp_argon_pct", "Ammonia": "comp_ammonia_pct",
                }
                for mname, pkey in mat_keys.items():
                    if mname in depots:
                        partial[pkey] = round((float(depots[mname].get("Mass") or 0.0) / tot) * 100.0, 2)
                        sources[pkey] = "Loaded .ubox"

    for k in list(partial.keys()):
        sources.setdefault(k, "Loaded .ubox")

    if sim_data:
        partial["sim_target_speed"] = float(sim_data.get("TargetTimeStepPerRealSec") or 4800.0)
        partial["sim_gravity_const"] = float(sim_data.get("Gravity") or 6.6740831e-11)
        partial["sim_gravity"] = partial["sim_gravity_const"] > 0
        sources["sim_target_speed"] = "Loaded .ubox"
        sources["sim_gravity_const"] = "Loaded .ubox"

    res = fill_and_estimate(partial, sources, obj_type)
    res["summary"] = f"Loaded from file: {os.path.basename(ubox_path)}"
    return res
