"""Free, live-first astronomical researcher, plausibility engine, and system physics generator for Universe Sandbox 36.1."""

import gzip
import json
import math
import random
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote

try:
    import requests as _requests
except ImportError:
    _requests = None

from text_parser import (
    AU_M,
    EARTH_MASS_KG,
    EARTH_RADIUS_M,
    JUPITER_MASS_KG,
    JUPITER_RADIUS_M,
    MOON_MASS_KG,
    SOLAR_LUM_W,
    SOLAR_MASS_KG,
    SOLAR_RADIUS_M,
    _convert_age_years,
    _convert_density_kg_m3,
    _convert_luminosity_w,
    _convert_magnetic_gauss,
    _convert_mass,
    _convert_radius,
    _convert_temp,
    _convert_time_days,
    _convert_time_hours,
    _parse_number,
    parse_raw_text,
    strip_markup,
)

G_CONST = 6.67430e-11
C_CONST = 2.99792458e8
SIGMA_SB = 5.670374419e-8
YEAR_S = 31557600.0
DAY_S = 86400.0

USER_AGENT = "USObjectCreator/2.0 (local astronomical tool)"
HEADERS = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}


# ---------------------------------------------------------------------------
# HTTP Helper (works with requests OR pure-stdlib urllib)
# ---------------------------------------------------------------------------

def _http_get(url: str, params: Optional[Dict[str, Any]] = None, timeout: int = 8) -> Tuple[int, str, str]:
    """Return (status_code, final_url, body_text). Raises on transport error."""
    full_url = url
    if params:
        qs = urllib.parse.urlencode(params)
        sep = "&" if "?" in url else "?"
        full_url = f"{url}{sep}{qs}"

    if _requests is not None:
        resp = _requests.get(full_url, headers=HEADERS, timeout=timeout)
        return resp.status_code, resp.url, resp.text

    req = urllib.request.Request(full_url, headers=HEADERS)
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding", "").lower() == "gzip":
            raw = gzip.decompress(raw)
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.status, resp.geturl(), raw.decode(charset, errors="replace")


def _http_get_json(url: str, params: Optional[Dict[str, Any]] = None, timeout: int = 8) -> Tuple[Optional[Any], str]:
    try:
        code, final_url, text = _http_get(url, params=params, timeout=timeout)
        if 200 <= code < 300 and text:
            return json.loads(text), final_url
        return None, final_url
    except Exception:
        return None, url


# ---------------------------------------------------------------------------
# Parameter Schema & Type-Specific Visibility (Matches US 36.1 Build 47557)
# ---------------------------------------------------------------------------

ALL_OBJECT_TYPES: Tuple[str, ...] = (
    "planet", "ocean_planet", "lava_planet", "gas_giant", "ice_giant", "dwarf_planet",
    "star", "red_dwarf", "white_dwarf", "brown_dwarf", "pulsar", "magnetar",
    "moon", "sso", "comet", "blackhole", "nebula", "galaxy", "hso",
)

PARAM_DEFINITIONS: List[Dict[str, Any]] = [
    # 1. General
    {"key": "name", "label": "Name", "group": "General", "type": "text", "unit": "text", "desc": "Object display name in Universe Sandbox"},
    {"key": "description", "label": "Description", "group": "General", "type": "text", "unit": "text", "desc": "Clean astronomical description saved in .ubox"},
    {"key": "mass_kg", "label": "Mass", "group": "General", "type": "number", "unit": "kg", "alts": ["Moons", "Earths", "Jupiters", "Suns"], "desc": "Total object mass"},
    {"key": "radius_m", "label": "Radius", "group": "General", "type": "number", "unit": "m", "alts": ["km", "Earths", "Jupiters", "Suns", "AU"], "desc": "Mean radius (Schwarzschild radius for Black Holes)"},
    {"key": "calc_radius_m", "label": "Calculated Radius [Calc]", "group": "General", "type": "number", "unit": "m", "alts": ["km", "Earths", "Jupiters", "Suns", "AU"], "calculated": True, "desc": "Physics-estimated radius from mass, composition, or Schwarzschild limit"},
    {"key": "simulate_radius", "label": "Simulate Radius from Comp.", "group": "General", "type": "toggle", "unit": "bool", "desc": "OFF locks exact Radius; ON lets Universe Sandbox recompute radius from material depots"},
    {"key": "density_kg_m3", "label": "Density", "group": "General", "type": "number", "unit": "kg/m³", "alts": ["g/cm³"], "desc": "Bulk density (M / V)"},
    {"key": "age_years", "label": "Age", "group": "General", "type": "number", "unit": "years", "alts": ["kyr", "Myr", "Gyr"], "desc": "Object age"},
    {"key": "avg_temp_k", "label": "Average Temperature", "group": "General", "type": "number", "unit": "K", "alts": ["°C", "°F"], "desc": "Global mean equilibrium/surface temperature"},
    {"key": "surface_temp_k", "label": "Surface Temperature", "group": "General", "type": "number", "unit": "K", "alts": ["°C", "°F"], "desc": "Effective or surface temperature written to HeatComponent.SurfaceTemperature"},
    {"key": "min_temp_k", "label": "Min Temperature", "group": "General", "type": "number", "unit": "K", "alts": ["°C", "°F"], "desc": "Estimated minimum diurnal/polar surface temperature"},
    {"key": "max_temp_k", "label": "Max Temperature", "group": "General", "type": "number", "unit": "K", "alts": ["°C", "°F"], "desc": "Estimated maximum subsolar/equatorial surface temperature"},
    {"key": "luminosity_w", "label": "Luminosity", "group": "General", "type": "number", "unit": "W", "alts": ["L☉"], "desc": "Radiated bolometric power"},
    {"key": "surface_gravity_m_s2", "label": "Surface Gravity [Calc]", "group": "General", "type": "number", "unit": "m/s²", "alts": ["g"], "calculated": True, "desc": "Calculated GM / R²"},
    {"key": "escape_velocity_m_s", "label": "Escape Velocity [Calc]", "group": "General", "type": "number", "unit": "m/s", "alts": ["km/s"], "calculated": True, "desc": "Calculated sqrt(2GM / R)"},
    {"key": "volume_m3", "label": "Volume [Calc]", "group": "General", "type": "number", "unit": "m³", "alts": ["km³"], "calculated": True, "desc": "Calculated spherical volume (4/3)πR³"},
    {"key": "earth_similarity", "label": "Earth Similarity (ESI) [Calc]", "group": "General", "type": "number", "unit": "0-1", "calculated": True, "desc": "Earth Similarity Index (0 to 1)"},

    # 2. Orbit & Rotation
    {"key": "pos_x_m", "label": "Position Vector X", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "desc": "Cartesian X position (Y-up Unity frame)"},
    {"key": "pos_y_m", "label": "Position Vector Y", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "desc": "Cartesian Y position (Y-up Unity frame)"},
    {"key": "pos_z_m", "label": "Position Vector Z", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "desc": "Cartesian Z position (Y-up Unity frame)"},
    {"key": "vel_x_m_s", "label": "Velocity Vector X", "group": "Orbit & Rotation", "type": "number", "unit": "m/s", "alts": ["km/s"], "desc": "Cartesian X velocity"},
    {"key": "vel_y_m_s", "label": "Velocity Vector Y", "group": "Orbit & Rotation", "type": "number", "unit": "m/s", "alts": ["km/s"], "desc": "Cartesian Y velocity"},
    {"key": "vel_z_m_s", "label": "Velocity Vector Z", "group": "Orbit & Rotation", "type": "number", "unit": "m/s", "alts": ["km/s"], "desc": "Cartesian Z velocity"},
    {"key": "host_mass_kg", "label": "Central / Parent Mass", "group": "Orbit & Rotation", "type": "number", "unit": "kg", "alts": ["Earths", "Jupiters", "Suns"], "desc": "Mass of central body used to compute orbital period & Keplerian velocity (0 if unbound)"},
    {"key": "semi_major_axis_m", "label": "Semi-Major Axis", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "desc": "Orbital semi-major axis (0 = stationary / unbound)"},
    {"key": "pericenter_m", "label": "Pericenter Distance [Calc]", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "calculated": True, "desc": "Closest distance a*(1-e)"},
    {"key": "apocenter_m", "label": "Apocenter Distance [Calc]", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "calculated": True, "desc": "Farthest distance a*(1+e)"},
    {"key": "eccentricity", "label": "Eccentricity", "group": "Orbit & Rotation", "type": "number", "unit": "0-1+", "desc": "0 = circular, 0-1 = elliptical, >=1 = open"},
    {"key": "inclination_deg", "label": "Inclination", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Orbital inclination (0° to 180°)"},
    {"key": "arg_pericenter_deg", "label": "Argument of Pericenter", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Angle of closest approach ω"},
    {"key": "long_asc_node_deg", "label": "Longitude of Asc. Node", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Longitude of ascending node Ω"},
    {"key": "true_anomaly_deg", "label": "True Anomaly", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Initial orbital angle ν"},
    {"key": "mean_anomaly_deg", "label": "Mean Anomaly", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Mean anomaly M (used to solve Kepler equation for ν if edited)"},
    {"key": "orbital_period_days", "label": "Orbital Period", "group": "Orbit & Rotation", "type": "number", "unit": "days", "alts": ["hours", "years"], "desc": "Time for one full orbit"},
    {"key": "orbital_velocity_m_s", "label": "Orbital Speed", "group": "Orbit & Rotation", "type": "number", "unit": "m/s", "alts": ["km/s"], "desc": "Orbital speed from vis-viva equation or velocity vector magnitude"},
    {"key": "rotation_period_hours", "label": "Rotational Period", "group": "Orbit & Rotation", "type": "number", "unit": "hours", "alts": ["ms", "seconds", "days"], "desc": "Sidereal rotation period (negative = retrograde)"},
    {"key": "obliquity_deg", "label": "Obliquity (Axial Tilt)", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Axial tilt relative to reference plane"},
    {"key": "arg_obliquity_deg", "label": "Argument of Obliquity", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Azimuth of axial tilt (-180° to 180°)"},
    {"key": "yaw_deg", "label": "Yaw", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Prime meridian phase angle"},
    {"key": "tidally_locked", "label": "Tidally Lock", "group": "Orbit & Rotation", "type": "toggle", "unit": "bool", "desc": "Match rotation period to orbital period"},
    {"key": "lock_rotation", "label": "Lock Rotation", "group": "Orbit & Rotation", "type": "toggle", "unit": "bool", "desc": "Freeze axial spin in simulation"},

    # 3. Composition (US 36.1 materials -> Mass in kg in depots)
    {"key": "comp_iron_pct", "label": "Iron", "group": "Composition", "type": "number", "unit": "%", "desc": "Iron core mass fraction"},
    {"key": "comp_silicate_pct", "label": "Silicate", "group": "Composition", "type": "number", "unit": "%", "desc": "Silicate rock mass fraction"},
    {"key": "comp_water_pct", "label": "Water (H₂O)", "group": "Composition", "type": "number", "unit": "%", "desc": "Water/ice/vapor mass fraction"},
    {"key": "comp_gas_pct", "label": "Hydrogen (H₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Hydrogen mass fraction"},
    {"key": "comp_helium_pct", "label": "Helium (He)", "group": "Composition", "type": "number", "unit": "%", "desc": "Helium mass fraction"},
    {"key": "comp_co2_pct", "label": "Carbon Dioxide (CO₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Carbon dioxide mass fraction"},
    {"key": "comp_nitrogen_pct", "label": "Nitrogen (N₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Nitrogen mass fraction"},
    {"key": "comp_oxygen_pct", "label": "Oxygen (O₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Oxygen mass fraction"},
    {"key": "comp_methane_pct", "label": "Methane (CH₄)", "group": "Composition", "type": "number", "unit": "%", "desc": "Methane mass fraction"},
    {"key": "comp_so2_pct", "label": "Sulfur Dioxide (SO₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Sulfur dioxide mass fraction"},
    {"key": "comp_argon_pct", "label": "Argon (Ar)", "group": "Composition", "type": "number", "unit": "%", "desc": "Argon mass fraction"},
    {"key": "comp_ammonia_pct", "label": "Ammonia (NH₃)", "group": "Composition", "type": "number", "unit": "%", "desc": "Ammonia mass fraction"},
    {"key": "comp_degenerate_pct", "label": "Degenerate Matter", "group": "Composition", "type": "number", "unit": "%", "desc": "Internal Degenerate Matter mass fraction used by .ubox remnants"},

    # 4. Atmosphere & Magnetic
    {"key": "atmosphere_mass_kg", "label": "Atmosphere Mass", "group": "Atmosphere & Magnetic", "type": "number", "unit": "kg", "alts": ["Mars Atm", "Earth Atm", "Earths"], "desc": "Total mass of atmosphere"},
    {"key": "surface_pressure_pa", "label": "Surface Pressure [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "Pa", "alts": ["kPa", "mbar", "bar", "atm"], "calculated": True, "desc": "Estimated surface pressure (AtmMass * g) / (4πR²)"},
    {"key": "atm_density_kg_m3", "label": "Atmosphere Density [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "kg/m³", "calculated": True, "desc": "Surface atmospheric density"},
    {"key": "mass_air_column_kg_m2", "label": "Mass Air Column [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "kg/m²", "calculated": True, "desc": "Column atmospheric mass per unit area AtmMass / (4πR²)"},
    {"key": "atmosphere_scale_height_m", "label": "Scale Height [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "m", "alts": ["km"], "calculated": True, "desc": "Atmospheric scale height RT / (Mg)"},
    {"key": "speed_of_sound_m_s", "label": "Speed of Sound [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "m/s", "calculated": True, "desc": "Estimated atmospheric speed of sound sqrt(γRT/M)"},
    {"key": "greenhouse_effect_k", "label": "Greenhouse Effect [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "K", "calculated": True, "desc": "Estimated greenhouse warming contribution ΔT"},
    {"key": "mean_molecular_weight", "label": "Mean Molecular Weight", "group": "Atmosphere & Magnetic", "type": "number", "unit": "g/mol", "desc": "Dry air molar mass (28.97 Earth, 43.5 CO₂, 2.3 H₂/He)"},
    {"key": "degrees_of_freedom", "label": "Degrees of Freedom", "group": "Atmosphere & Magnetic", "type": "number", "unit": "int", "desc": "3 = monatomic, 5 = diatomic (N₂/O₂), 7 = polyatomic (CO₂)"},
    {"key": "specific_heat_cp", "label": "Specific Heat (Const Press)", "group": "Atmosphere & Magnetic", "type": "number", "unit": "J/(kg·K)", "desc": "Specific heat capacity written to HeatComponent.SpecificHeatCapacity"},
    {"key": "lapse_rate_k_m", "label": "Lapse Rate (Dry Adiabatic)", "group": "Atmosphere & Magnetic", "type": "number", "unit": "K/m", "desc": "Dry adiabatic lapse rate g / cp"},
    {"key": "atm_height_multiplier", "label": "Atm. Height Multiplier", "group": "Atmosphere & Magnetic", "type": "number", "unit": "x", "desc": "Visual atmosphere scale multiplier"},
    {"key": "emissivity_ir", "label": "Infrared Emissivity", "group": "Atmosphere & Magnetic", "type": "number", "unit": "0-1", "desc": "Infrared emissivity (0 to 1)"},
    {"key": "atmosphere_layers", "label": "Atmosphere Layers", "group": "Atmosphere & Magnetic", "type": "number", "unit": "layers", "desc": "Number of atmospheric radiative layers"},
    {"key": "show_magnetosphere", "label": "Show Magnetosphere", "group": "Atmosphere & Magnetic", "type": "toggle", "unit": "bool", "desc": "UI intent to display magnetosphere bubble (in-game visual flag not separately named in .ubox JSON)"},
    {"key": "magnetosphere_size_m", "label": "Magnetosphere Size [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "m", "alts": ["km", "Earths"], "calculated": True, "desc": "Estimated dipole magnetosphere standoff radius"},
    {"key": "show_magnetic_axis", "label": "Show Magnetic Axis", "group": "Atmosphere & Magnetic", "type": "toggle", "unit": "bool", "desc": "UI intent to show magnetic dipole axis (maps toward AppearanceComponent.VisualAxes)"},
    {"key": "magnetic_field_gauss", "label": "Magnetic Field", "group": "Atmosphere & Magnetic", "type": "number", "unit": "Gauss", "alts": ["Tesla"], "desc": "Surface magnetic field strength"},
    {"key": "mag_pole_angle_deg", "label": "Magnetic Pole Angle", "group": "Atmosphere & Magnetic", "type": "number", "unit": "°", "desc": "Tilt of magnetic poles relative to spin axis"},
    {"key": "particle_jets", "label": "Particle Jets (Pulsar)", "group": "Atmosphere & Magnetic", "type": "toggle", "unit": "bool", "desc": "Configures dipole field + tilted pole axis; note US 36.1 volumetric pulsar jet beam toggle requires a real-game Neutron Star .ubox template"},

    # 5. Visuals & Surface
    {"key": "color_hex", "label": "Primary Color", "group": "Visuals & Surface", "type": "color", "unit": "hex", "desc": "Primary body color & blackbody/base tint"},
    {"key": "use_custom_color", "label": "Apply Custom Tint", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Sets Body.UserChangedColor and ColorMode in .ubox"},
    {"key": "albedo", "label": "Average Albedo", "group": "Visuals & Surface", "type": "number", "unit": "0-1", "desc": "Bond albedo (reflectivity, 0 to 1)"},
    {"key": "elevation_span_ratio", "label": "Elevation Span Ratio", "group": "Visuals & Surface", "type": "number", "unit": "ratio", "desc": "Terrain relief ratio relative to radius"},
    {"key": "show_elevation_map", "label": "Show Elevation Map", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Controls AppearanceComponent.UseHeightMap0"},
    {"key": "exaggerated_terrain", "label": "Exaggerated Terrain", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Amplifies relief visual ratio when ON"},
    {"key": "sea_level_m", "label": "Sea Level", "group": "Visuals & Surface", "type": "number", "unit": "m", "alts": ["km"], "desc": "Reference ocean sea level elevation (runtime UI derived in US)"},
    {"key": "stabilize_temp", "label": "Stabilize Temperature", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Writes Celestial.NeedsStabilization in .ubox"},
    {"key": "atm_opacity_pct", "label": "Atmosphere Opacity", "group": "Visuals & Surface", "type": "number", "unit": "%", "desc": "Visual atmosphere opacity (0-100%)"},
    {"key": "hide_atm_surface_lock", "label": "Hide Atm. on Surface Lock", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "In-game surface-lock camera option (no separate key in .ubox JSON)"},
    {"key": "cloud_coverage", "label": "Cloud Coverage", "group": "Visuals & Surface", "type": "number", "unit": "%", "desc": "Cloud coverage percentage (0-100)"},
    {"key": "cloud_opacity", "label": "Cloud Opacity", "group": "Visuals & Surface", "type": "number", "unit": "%", "desc": "Cloud opacity percentage (0-100)"},
    {"key": "hide_clouds_surface_lock", "label": "Hide Clouds on Surface Lock", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "In-game surface-lock camera option (no separate key in .ubox JSON)"},
    {"key": "grav_lensing", "label": "Gravitational Lens (BH)", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Black Hole gravitational lensing effect (automatic on BlackHole category)"},
    {"key": "show_atmosphere", "label": "Show Atmosphere", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render atmospheric scattering"},
    {"key": "show_clouds", "label": "Show Clouds", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render cloud layer"},
    {"key": "use_water", "label": "Liquid Water Layer", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render surface oceans"},
    {"key": "use_ice", "label": "Ice Layer", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render polar/surface ice"},
    {"key": "use_snow", "label": "Snow Layer", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render snow on high elevation"},
    {"key": "use_vegetation", "label": "Vegetation Layer", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render procedural vegetation"},
    {"key": "use_city_lights", "label": "City Lights", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render night-side city lights"},
    {"key": "heat_glow", "label": "Heat Glow (Blackbody)", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Emit thermal blackbody glow"},
    {"key": "show_trail", "label": "Show Trail / Orbit", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Display orbital trail (TrailComponent)"},

    # 6. Simulation Settings (All 39 attached settings + helper keys)
    {"key": "sim_target_speed", "label": "Target Sim Speed", "group": "Simulation Settings", "type": "number", "unit": "sec/s", "desc": "Simulation seconds per real-time second"},
    {"key": "sim_gravity_const", "label": "Gravitational Constant (G)", "group": "Simulation Settings", "type": "number", "unit": "N·m²/kg²", "desc": "Default 6.6740831e-11"},
    {"key": "sim_gravity", "label": "Enable Gravity", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Sets Gravity to G or 0"},
    {"key": "sim_gravity_between", "label": "Gravity Between Objects", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Runtime mutual N-body gravity option"},
    {"key": "sim_self_gravity", "label": "Self-Gravity", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Runtime self-gravitational binding option"},
    {"key": "sim_auto_limit_speed", "label": "Auto Limit Sim Speed", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Maps to AdaptiveIntegration in simulation.json"},
    {"key": "sim_accuracy_mult", "label": "Accuracy Limit Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Scales Accuracy, Tolerance, and NBodySystemTolerance in simulation.json"},
    {"key": "sim_detect_collisions", "label": "Detect Collisions", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Runtime collision detection toggle"},
    {"key": "sim_collision_elasticity", "label": "Collision Elasticity", "group": "Simulation Settings", "type": "number", "unit": "0-1", "desc": "Restitution coefficient during collisions"},
    {"key": "sim_pause_on_collision", "label": "Pause on Collision", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Auto-pause when impacts occur"},
    {"key": "sim_collision_heating", "label": "Collision Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Deposit impact kinetic energy as surface heat"},
    {"key": "sim_create_fragments", "label": "Create Fragments", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Spawn debris fragments on impacts"},
    {"key": "sim_collision_frag", "label": "Collision Fragmentation", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable collisional disruption fragmentation"},
    {"key": "sim_roche_frag", "label": "Roche Fragmentation", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable tidal Roche-limit fragmentation"},
    {"key": "sim_friction_frag", "label": "Friction Fragmentation", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable atmospheric/drag fragmentation"},
    {"key": "sim_volatiles", "label": "Volatiles", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable volatile outgassing (zeroes volatile multipliers in simulation.json when OFF)"},
    {"key": "sim_solar_wind_loss", "label": "Solar Wind Loss", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Atmospheric stripping from stellar wind"},
    {"key": "sim_volatile_accel", "label": "Volatile Acceleration", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Settings.VolatileAccelerationMultiplier in simulation.json"},
    {"key": "sim_mass_loss_mult", "label": "Mass Loss Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Settings.VolatilityMassMultiplier in simulation.json"},
    {"key": "sim_temp_sim", "label": "Temperature Simulation", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Runtime thermodynamics solver toggle"},
    {"key": "sim_heating_cooling", "label": "Heating and Cooling", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Zeroes Settings.CoolingMultiplier in simulation.json when OFF"},
    {"key": "sim_stellar_heating", "label": "Stellar Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Radiative heating from stars"},
    {"key": "sim_supernova_heating", "label": "Supernova Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Radiative heating from supernovae"},
    {"key": "sim_atm_heating", "label": "Atmosphere Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Atmospheric thermal trapping"},
    {"key": "sim_gas_drag_heating", "label": "Gas Drag Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Aerodynamic drag heating"},
    {"key": "sim_laser_heating", "label": "Laser Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable laser heating tool effect"},
    {"key": "sim_surface_heat_flow", "label": "Surface Heat Flow", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Lateral heat diffusion across surface grid"},
    {"key": "sim_tidal_heating", "label": "Tidal Heating Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Settings.TidalHeatingMultiplier in simulation.json"},
    {"key": "sim_phase_changes", "label": "Phase Changes", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Vaporization/condensation/freezing transitions"},
    {"key": "sim_liquid_flow", "label": "Liquid Flow", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Ocean/liquid flow across elevation cells"},
    {"key": "sim_gas_flow", "label": "Gas Flow", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Atmospheric gas flow across cells"},
    {"key": "sim_gas_loss", "label": "Gas Loss", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Thermal Jeans escape of gases"},
    {"key": "sim_water_transfer", "label": "Water Transfer", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Surface-atmosphere water exchange"},
    {"key": "sim_volatiles_mult", "label": "Volatile Speed Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Settings.VolatileSpeedMultiplier in simulation.json"},
    {"key": "sim_stellar_prominences", "label": "Stellar Prominences", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Zeroes Settings.ProminenceFrequencyMultiplier in simulation.json when OFF"},
    {"key": "sim_prominence_freq", "label": "Prominence Frequency", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Settings.ProminenceFrequencyMultiplier in simulation.json"},
    {"key": "sim_prominence_dur", "label": "Prominence Duration", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Settings.ProminenceDurationMultiplier in simulation.json"},
    {"key": "sim_show_orbits", "label": "Show Orbits", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Show orbital trails on bodies in simulation"},
    {"key": "sim_enhance_detail", "label": "Enhance Surface Detail", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Settings.View.EnhanceSurfaceDetail in simulation.json"},
    {"key": "sim_cooling_mult", "label": "Cooling Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Settings.CoolingMultiplier in simulation.json"},
    {"key": "sim_constant_com", "label": "Constant Center of Mass", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Pin system center of mass"},
    {"key": "sim_light_intensity", "label": "Light Intensity", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Settings.LightIntensity multiplier"},
    {"key": "sim_enhanced_star_surface", "label": "Enhanced Star Surface", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Settings.View.EnhancedStarSurface in simulation.json"},
]

PARAM_BY_KEY: Dict[str, Dict[str, Any]] = {p["key"]: p for p in PARAM_DEFINITIONS}

# Exact per-type visibility derived from the attached parameter specification (all 19 types)
_ATM_ONLY_TYPES = {"planet", "ocean_planet", "lava_planet", "gas_giant", "ice_giant", "dwarf_planet", "brown_dwarf", "sso"}
_LUM_TYPES = {"star", "red_dwarf", "white_dwarf", "brown_dwarf", "pulsar", "magnetar", "nebula", "galaxy"}
_JETS_TYPES = {"pulsar", "magnetar", "nebula", "galaxy"}
_ALBEDO_CLOUD_TYPES = {"planet", "ocean_planet", "lava_planet", "gas_giant", "ice_giant", "dwarf_planet", "brown_dwarf", "moon", "sso", "comet", "hso"}
_WATER_TYPES = {"planet", "ocean_planet", "dwarf_planet", "moon", "sso", "comet", "hso"}
_ICE_SNOW_TYPES = {"planet", "ocean_planet", "ice_giant", "dwarf_planet", "moon", "sso", "comet", "hso"}
_VEG_TYPES = {"planet", "ocean_planet", "dwarf_planet", "moon", "sso", "comet", "hso"}
_CITY_TYPES = {"planet", "ocean_planet", "lava_planet", "dwarf_planet", "moon", "sso", "comet", "hso"}


def _build_hidden_by_type() -> Dict[str, List[str]]:
    res: Dict[str, List[str]] = {}
    for t in ALL_OBJECT_TYPES:
        hidden: List[str] = ["comp_degenerate_pct"]
        if t not in _LUM_TYPES:
            hidden.append("luminosity_w")
        if t in ("blackhole", "nebula", "galaxy"):
            hidden.append("simulate_radius")
        if t == "blackhole":
            hidden.extend([
                "comp_iron_pct", "comp_silicate_pct", "comp_water_pct", "comp_gas_pct",
                "comp_helium_pct", "comp_co2_pct", "comp_nitrogen_pct", "comp_oxygen_pct",
                "comp_methane_pct", "comp_so2_pct", "comp_argon_pct", "comp_ammonia_pct",
                "atm_density_kg_m3", "mass_air_column_kg_m2", "atmosphere_scale_height_m",
                "speed_of_sound_m_s", "greenhouse_effect_k", "mean_molecular_weight",
                "degrees_of_freedom", "specific_heat_cp", "lapse_rate_k_m",
                "atm_height_multiplier", "emissivity_ir",
                "atm_opacity_pct", "hide_atm_surface_lock", "hide_clouds_surface_lock",
            ])
        elif t == "hso":
            hidden.extend(["comp_iron_pct", "comp_silicate_pct", "comp_water_pct", "comp_gas_pct"])
        if t not in _ATM_ONLY_TYPES:
            hidden.extend(["atmosphere_mass_kg", "surface_pressure_pa", "atmosphere_layers"])
        if t in ("comet", "hso"):
            hidden.append("magnetic_field_gauss")
        if t not in _JETS_TYPES:
            hidden.append("particle_jets")
        if t not in _ALBEDO_CLOUD_TYPES:
            hidden.extend(["albedo", "cloud_coverage", "cloud_opacity", "show_atmosphere", "show_clouds"])
        if t in ("nebula", "galaxy"):
            hidden.extend(["elevation_span_ratio", "show_elevation_map", "sea_level_m"])
        if t not in _WATER_TYPES:
            hidden.append("use_water")
        if t not in _ICE_SNOW_TYPES:
            hidden.extend(["use_ice", "use_snow"])
        if t not in _VEG_TYPES:
            hidden.append("use_vegetation")
        if t not in _CITY_TYPES:
            hidden.append("use_city_lights")
        # preserve unique order
        seen = set()
        res[t] = [x for x in hidden if not (x in seen or seen.add(x))]
    return res


HIDDEN_BY_TYPE: Dict[str, List[str]] = _build_hidden_by_type()

COMMON_SIM_SETTINGS: Dict[str, Any] = {
    "sim_target_speed": 4800.0,
    "sim_gravity_const": 6.6740831e-11,
    "sim_gravity": True,
    "sim_gravity_between": True,
    "sim_self_gravity": True,
    "sim_auto_limit_speed": True,
    "sim_accuracy_mult": 1.0,
    "sim_detect_collisions": True,
    "sim_collision_elasticity": 0.5,
    "sim_pause_on_collision": False,
    "sim_collision_heating": True,
    "sim_create_fragments": True,
    "sim_collision_frag": True,
    "sim_roche_frag": True,
    "sim_friction_frag": True,
    "sim_volatiles": True,
    "sim_solar_wind_loss": True,
    "sim_volatile_accel": 1.0,
    "sim_mass_loss_mult": 1.0,
    "sim_temp_sim": True,
    "sim_heating_cooling": True,
    "sim_stellar_heating": True,
    "sim_supernova_heating": True,
    "sim_atm_heating": True,
    "sim_gas_drag_heating": True,
    "sim_laser_heating": True,
    "sim_surface_heat_flow": True,
    "sim_tidal_heating": 1.0,
    "sim_phase_changes": True,
    "sim_liquid_flow": True,
    "sim_gas_flow": True,
    "sim_gas_loss": True,
    "sim_water_transfer": True,
    "sim_volatiles_mult": 1.0,
    "sim_stellar_prominences": True,
    "sim_prominence_freq": 1.0,
    "sim_prominence_dur": 1.0,
    "sim_show_orbits": True,
    "sim_enhance_detail": True,
    "sim_cooling_mult": 1.0,
    "sim_constant_com": False,
    "sim_light_intensity": 1.0,
    "sim_enhanced_star_surface": True,
}

BASE_COMP_ZERO = {
    "comp_iron_pct": 0.0,
    "comp_silicate_pct": 0.0,
    "comp_water_pct": 0.0,
    "comp_gas_pct": 0.0,
    "comp_helium_pct": 0.0,
    "comp_co2_pct": 0.0,
    "comp_nitrogen_pct": 0.0,
    "comp_oxygen_pct": 0.0,
    "comp_methane_pct": 0.0,
    "comp_so2_pct": 0.0,
    "comp_argon_pct": 0.0,
    "comp_ammonia_pct": 0.0,
    "comp_degenerate_pct": 0.0,
}

BASE_ORBIT_ZERO = {
    "host_mass_kg": 0.0,
    "semi_major_axis_m": 0.0,
    "eccentricity": 0.0,
    "inclination_deg": 0.0,
    "arg_pericenter_deg": 0.0,
    "long_asc_node_deg": 0.0,
    "true_anomaly_deg": 0.0,
    "mean_anomaly_deg": 0.0,
    "orbital_period_days": 0.0,
    "orbital_velocity_m_s": 0.0,
    "pos_x_m": 0.0,
    "pos_y_m": 0.0,
    "pos_z_m": 0.0,
    "vel_x_m_s": 0.0,
    "vel_y_m_s": 0.0,
    "vel_z_m_s": 0.0,
    "obliquity_deg": 0.0,
    "arg_obliquity_deg": 0.0,
    "yaw_deg": 0.0,
    "tidally_locked": False,
    "lock_rotation": False,
}

BASE_VISUAL_ZERO = {
    "use_custom_color": False,
    "show_elevation_map": False,
    "exaggerated_terrain": False,
    "sea_level_m": 0.0,
    "stabilize_temp": False,
    "hide_atm_surface_lock": False,
    "hide_clouds_surface_lock": False,
    "grav_lensing": False,
    "show_magnetosphere": False,
    "show_magnetic_axis": False,
}

TYPE_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "planet": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": EARTH_MASS_KG, "radius_m": EARTH_RADIUS_M, "simulate_radius": False,
        "surface_temp_k": 288.0, "avg_temp_k": 288.0, "min_temp_k": 210.0, "max_temp_k": 325.0,
        "albedo": 0.30, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 5.15e18, "emissivity_ir": 0.65, "atmosphere_layers": 1,
        "mean_molecular_weight": 28.97, "degrees_of_freedom": 5, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 0.31, "mag_pole_angle_deg": 11.5, "particle_jets": False,
        "rotation_period_hours": 24.0, "obliquity_deg": 23.4, "age_years": 4.5e9,
        "elevation_span_ratio": 0.0025, "atm_opacity_pct": 20.0, "cloud_coverage": 35.0, "cloud_opacity": 80.0,
        "show_atmosphere": True, "show_clouds": True, "use_water": False, "use_ice": True, "use_snow": True,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 32.0, "comp_silicate_pct": 67.5, "comp_water_pct": 0.5,
    },
    "ocean_planet": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 2.2 * EARTH_MASS_KG, "radius_m": 1.38 * EARTH_RADIUS_M, "simulate_radius": False,
        "surface_temp_k": 292.0, "avg_temp_k": 292.0, "min_temp_k": 265.0, "max_temp_k": 312.0,
        "albedo": 0.25, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 1.2e19, "emissivity_ir": 0.62, "atmosphere_layers": 2,
        "mean_molecular_weight": 28.5, "degrees_of_freedom": 5, "atm_height_multiplier": 1.1,
        "magnetic_field_gauss": 0.45, "mag_pole_angle_deg": 8.0, "particle_jets": False,
        "rotation_period_hours": 28.0, "obliquity_deg": 12.0, "age_years": 4.5e9,
        "elevation_span_ratio": 0.001, "sea_level_m": 15000.0,
        "atm_opacity_pct": 25.0, "cloud_coverage": 55.0, "cloud_opacity": 85.0,
        "show_atmosphere": True, "show_clouds": True, "use_water": True, "use_ice": True, "use_snow": True,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 20.0, "comp_silicate_pct": 44.0, "comp_water_pct": 35.0, "comp_nitrogen_pct": 0.8, "comp_oxygen_pct": 0.2,
    },
    "lava_planet": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 1.8 * EARTH_MASS_KG, "radius_m": 1.18 * EARTH_RADIUS_M, "simulate_radius": False,
        "surface_temp_k": 1850.0, "avg_temp_k": 1850.0, "min_temp_k": 450.0, "max_temp_k": 2600.0,
        "albedo": 0.12, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 2.0e17, "emissivity_ir": 0.90, "atmosphere_layers": 1,
        "mean_molecular_weight": 44.0, "degrees_of_freedom": 6, "atm_height_multiplier": 0.8,
        "magnetic_field_gauss": 0.15, "mag_pole_angle_deg": 5.0, "particle_jets": False,
        "rotation_period_hours": 36.0, "obliquity_deg": 1.0, "tidally_locked": True, "age_years": 3.0e9,
        "elevation_span_ratio": 0.004, "atm_opacity_pct": 18.0, "cloud_coverage": 15.0, "cloud_opacity": 40.0,
        "show_atmosphere": True, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 38.0, "comp_silicate_pct": 61.5, "comp_so2_pct": 0.5,
    },
    "gas_giant": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": JUPITER_MASS_KG, "radius_m": JUPITER_RADIUS_M, "simulate_radius": False,
        "surface_temp_k": 140.0, "avg_temp_k": 140.0, "min_temp_k": 110.0, "max_temp_k": 170.0,
        "albedo": 0.45, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 3.0e20, "emissivity_ir": 0.85, "atmosphere_layers": 1,
        "mean_molecular_weight": 2.3, "degrees_of_freedom": 5, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 4.2, "mag_pole_angle_deg": 9.6, "particle_jets": False,
        "rotation_period_hours": 9.9, "obliquity_deg": 3.1, "age_years": 4.5e9,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 30.0, "cloud_coverage": 100.0, "cloud_opacity": 100.0,
        "show_atmosphere": True, "show_clouds": True, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 1.0, "comp_silicate_pct": 2.0, "comp_water_pct": 1.0, "comp_gas_pct": 74.0, "comp_helium_pct": 22.0,
    },
    "ice_giant": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 17.15 * EARTH_MASS_KG, "radius_m": 2.4622e7, "simulate_radius": False,
        "surface_temp_k": 72.0, "avg_temp_k": 72.0, "min_temp_k": 55.0, "max_temp_k": 90.0,
        "albedo": 0.41, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 1.5e25, "emissivity_ir": 0.85, "atmosphere_layers": 2,
        "mean_molecular_weight": 2.6, "degrees_of_freedom": 5, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 0.23, "mag_pole_angle_deg": 47.0, "particle_jets": False,
        "rotation_period_hours": 16.1, "obliquity_deg": 28.3, "age_years": 4.5e9,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 35.0, "cloud_coverage": 90.0, "cloud_opacity": 95.0,
        "show_atmosphere": True, "show_clouds": True, "use_water": False, "use_ice": True, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 2.0, "comp_silicate_pct": 13.0, "comp_water_pct": 55.0, "comp_gas_pct": 20.0, "comp_helium_pct": 7.0, "comp_methane_pct": 2.0, "comp_ammonia_pct": 1.0,
    },
    "dwarf_planet": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 1.303e22, "radius_m": 1.1883e6, "simulate_radius": False,
        "surface_temp_k": 44.0, "avg_temp_k": 44.0, "min_temp_k": 33.0, "max_temp_k": 55.0,
        "albedo": 0.52, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 6.5e13, "emissivity_ir": 0.90, "atmosphere_layers": 1,
        "mean_molecular_weight": 28.0, "degrees_of_freedom": 5, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 0.0, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": -153.3, "obliquity_deg": 57.5, "age_years": 4.5e9,
        "elevation_span_ratio": 0.004, "atm_opacity_pct": 5.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": True, "use_snow": True,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 12.0, "comp_silicate_pct": 58.0, "comp_water_pct": 28.0, "comp_nitrogen_pct": 1.5, "comp_methane_pct": 0.5,
    },
    "star": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": SOLAR_MASS_KG, "radius_m": SOLAR_RADIUS_M, "simulate_radius": False,
        "surface_temp_k": 5778.0, "avg_temp_k": 5778.0, "min_temp_k": 5600.0, "max_temp_k": 5950.0,
        "albedo": 0.0, "luminosity_w": SOLAR_LUM_W,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 1.28, "degrees_of_freedom": 3, "atm_height_multiplier": 0.0,
        "magnetic_field_gauss": 1.0, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": 609.0, "obliquity_deg": 7.25, "age_years": 4.6e9,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_gas_pct": 73.5, "comp_helium_pct": 25.0, "comp_silicate_pct": 1.0, "comp_iron_pct": 0.5,
    },
    "red_dwarf": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 0.12 * SOLAR_MASS_KG, "radius_m": 0.15 * SOLAR_RADIUS_M, "simulate_radius": False,
        "surface_temp_k": 3042.0, "avg_temp_k": 3042.0, "min_temp_k": 2850.0, "max_temp_k": 3250.0,
        "albedo": 0.0, "luminosity_w": 0.0017 * SOLAR_LUM_W,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 1.3, "degrees_of_freedom": 3, "atm_height_multiplier": 0.0,
        "magnetic_field_gauss": 600.0, "mag_pole_angle_deg": 10.0, "particle_jets": False,
        "rotation_period_hours": 1900.0, "obliquity_deg": 0.0, "age_years": 4.8e9,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_gas_pct": 72.0, "comp_helium_pct": 26.5, "comp_silicate_pct": 1.0, "comp_iron_pct": 0.5,
    },
    "white_dwarf": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 0.98 * SOLAR_MASS_KG, "radius_m": 5.8e6, "simulate_radius": False,
        "surface_temp_k": 25000.0, "avg_temp_k": 25000.0, "min_temp_k": 24500.0, "max_temp_k": 25500.0,
        "albedo": 0.0, "luminosity_w": 0.056 * SOLAR_LUM_W,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 4.0, "degrees_of_freedom": 3, "atm_height_multiplier": 0.0,
        "magnetic_field_gauss": 1.0e5, "mag_pole_angle_deg": 12.0, "particle_jets": False,
        "rotation_period_hours": 12.0, "obliquity_deg": 0.0, "age_years": 2.3e8,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True, "stabilize_temp": True,
        "comp_helium_pct": 40.0, "comp_silicate_pct": 40.0, "comp_iron_pct": 20.0, "comp_degenerate_pct": 100.0,
    },
    "brown_dwarf": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 35.0 * JUPITER_MASS_KG, "radius_m": 0.95 * JUPITER_RADIUS_M, "simulate_radius": False,
        "surface_temp_k": 1100.0, "avg_temp_k": 1100.0, "min_temp_k": 950.0, "max_temp_k": 1250.0,
        "albedo": 0.12, "luminosity_w": 1.0e22,
        "atmosphere_mass_kg": 5.0e21, "emissivity_ir": 0.90, "atmosphere_layers": 2,
        "mean_molecular_weight": 2.35, "degrees_of_freedom": 5, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 1500.0, "mag_pole_angle_deg": 15.0, "particle_jets": False,
        "rotation_period_hours": 4.5, "obliquity_deg": 5.0, "age_years": 2.0e9,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 35.0, "cloud_coverage": 75.0, "cloud_opacity": 80.0,
        "show_atmosphere": True, "show_clouds": True, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_gas_pct": 74.0, "comp_helium_pct": 24.0, "comp_silicate_pct": 1.0, "comp_iron_pct": 1.0,
    },
    "pulsar": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 1.4 * SOLAR_MASS_KG, "radius_m": 10500.0, "simulate_radius": False,
        "surface_temp_k": 1.0e6, "avg_temp_k": 1.0e6, "min_temp_k": 9.0e5, "max_temp_k": 1.2e6,
        "albedo": 0.0, "luminosity_w": 7.8e25,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 56.0, "degrees_of_freedom": 3, "atm_height_multiplier": 0.0,
        "magnetic_field_gauss": 3.0e12, "mag_pole_angle_deg": 15.0, "particle_jets": True,
        "show_magnetosphere": True, "show_magnetic_axis": True, "stabilize_temp": True,
        "rotation_period_hours": 0.033 / 3600.0, "obliquity_deg": 0.0, "age_years": 1.0e5,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 100.0, "comp_degenerate_pct": 100.0,
    },
    "magnetar": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 1.6 * SOLAR_MASS_KG, "radius_m": 11000.0, "simulate_radius": False,
        "surface_temp_k": 1.5e6, "avg_temp_k": 1.5e6, "min_temp_k": 1.3e6, "max_temp_k": 1.8e6,
        "albedo": 0.0, "luminosity_w": 4.3e26,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 56.0, "degrees_of_freedom": 3, "atm_height_multiplier": 0.0,
        "magnetic_field_gauss": 1.0e15, "mag_pole_angle_deg": 20.0, "particle_jets": True,
        "show_magnetosphere": True, "show_magnetic_axis": True, "stabilize_temp": True,
        "rotation_period_hours": 5.0 / 3600.0, "obliquity_deg": 0.0, "age_years": 1.0e4,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 100.0, "comp_degenerate_pct": 100.0,
    },
    "moon": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": MOON_MASS_KG, "radius_m": 1.7374e6, "simulate_radius": False,
        "surface_temp_k": 220.0, "avg_temp_k": 220.0, "min_temp_k": 100.0, "max_temp_k": 390.0,
        "albedo": 0.12, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.95, "atmosphere_layers": 0,
        "mean_molecular_weight": 28.0, "degrees_of_freedom": 5, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 0.0, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": 655.7, "obliquity_deg": 6.7, "age_years": 4.5e9, "tidally_locked": True,
        "elevation_span_ratio": 0.008, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 15.0, "comp_silicate_pct": 85.0,
    },
    "sso": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 9.38e20, "radius_m": 4.697e5, "simulate_radius": False,
        "surface_temp_k": 168.0, "avg_temp_k": 168.0, "min_temp_k": 110.0, "max_temp_k": 235.0,
        "albedo": 0.09, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.90, "atmosphere_layers": 0,
        "mean_molecular_weight": 28.0, "degrees_of_freedom": 5, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 0.0, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": 9.07, "obliquity_deg": 4.0, "age_years": 4.5e9,
        "elevation_span_ratio": 0.005, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": True, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_iron_pct": 10.0, "comp_silicate_pct": 65.0, "comp_water_pct": 25.0,
    },
    "comet": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 2.2e14, "radius_m": 5500.0, "simulate_radius": False,
        "surface_temp_k": 170.0, "avg_temp_k": 170.0, "min_temp_k": 60.0, "max_temp_k": 260.0,
        "albedo": 0.04, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.95, "atmosphere_layers": 0,
        "mean_molecular_weight": 18.0, "degrees_of_freedom": 6, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 0.0, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": 52.8, "obliquity_deg": 0.0, "age_years": 4.5e9,
        "elevation_span_ratio": 0.01, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": True, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": True,
        "comp_silicate_pct": 50.0, "comp_water_pct": 50.0,
    },
    "blackhole": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 10.0 * SOLAR_MASS_KG, "radius_m": (2.0 * G_CONST * 10.0 * SOLAR_MASS_KG) / (C_CONST ** 2),
        "simulate_radius": False, "grav_lensing": True,
        "surface_temp_k": 0.0, "avg_temp_k": 0.0, "min_temp_k": 0.0, "max_temp_k": 0.0,
        "albedo": 0.0, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 1.0, "degrees_of_freedom": 3, "atm_height_multiplier": 0.0,
        "magnetic_field_gauss": 0.0, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": 0.0, "obliquity_deg": 0.0, "age_years": 5.0e9,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": False, "show_trail": True,
        "comp_degenerate_pct": 100.0,
    },
    "nebula": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 2000.0 * SOLAR_MASS_KG, "radius_m": 12.0 * 9.46073047e15, "simulate_radius": False,
        "surface_temp_k": 8000.0, "avg_temp_k": 8000.0, "min_temp_k": 50.0, "max_temp_k": 15000.0,
        "albedo": 0.0, "luminosity_w": 1.0e5 * SOLAR_LUM_W,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 1.2, "degrees_of_freedom": 3, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 1.0e-5, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": 0.0, "obliquity_deg": 0.0, "age_years": 1.0e6,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 40.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": False,
        "comp_gas_pct": 74.0, "comp_helium_pct": 25.0, "comp_silicate_pct": 1.0,
    },
    "galaxy": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 1.0e11 * SOLAR_MASS_KG, "radius_m": 50000.0 * 9.46073047e15, "simulate_radius": False,
        "surface_temp_k": 4500.0, "avg_temp_k": 4500.0, "min_temp_k": 100.0, "max_temp_k": 30000.0,
        "albedo": 0.0, "luminosity_w": 2.0e10 * SOLAR_LUM_W,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 1.28, "degrees_of_freedom": 3, "atm_height_multiplier": 1.0,
        "magnetic_field_gauss": 5.0e-6, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": 0.0, "obliquity_deg": 0.0, "age_years": 1.3e10,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 30.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": True, "show_trail": False,
        "comp_gas_pct": 73.0, "comp_helium_pct": 25.0, "comp_silicate_pct": 1.5, "comp_iron_pct": 0.5,
    },
    "hso": {
        **COMMON_SIM_SETTINGS, **BASE_ORBIT_ZERO, **BASE_COMP_ZERO, **BASE_VISUAL_ZERO,
        "mass_kg": 11110.0, "radius_m": 6.6, "simulate_radius": False, "stabilize_temp": True,
        "surface_temp_k": 280.0, "avg_temp_k": 280.0, "min_temp_k": 150.0, "max_temp_k": 350.0,
        "albedo": 0.4, "luminosity_w": 0.0,
        "atmosphere_mass_kg": 0.0, "emissivity_ir": 0.0, "atmosphere_layers": 0,
        "mean_molecular_weight": 28.97, "degrees_of_freedom": 5, "atm_height_multiplier": 0.0,
        "magnetic_field_gauss": 0.0, "mag_pole_angle_deg": 0.0, "particle_jets": False,
        "rotation_period_hours": 0.0, "obliquity_deg": 0.0, "age_years": 30.0,
        "elevation_span_ratio": 0.0, "atm_opacity_pct": 0.0, "cloud_coverage": 0.0, "cloud_opacity": 0.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "use_vegetation": False, "use_city_lights": False, "heat_glow": False, "show_trail": True,
        "comp_iron_pct": 90.0, "comp_silicate_pct": 10.0,
    },
}


# ---------------------------------------------------------------------------
# Keplerian 3D Vector Math (Consistent Unity Y-up Left-Handed Coordinates)
# ---------------------------------------------------------------------------

def mean_to_true_anomaly(mean_anom_deg: float, ecc: float) -> float:
    """Solve Kepler's equation M = E - e*sin(E) for true anomaly nu (deg)."""
    e = min(max(float(ecc or 0.0), 0.0), 0.999)
    M = math.radians(float(mean_anom_deg or 0.0) % 360.0)
    if e < 1e-8:
        return math.degrees(M) % 360.0
    E = M if e < 0.8 else math.pi
    for _ in range(30):
        f = E - e * math.sin(E) - M
        fp = 1.0 - e * math.cos(E)
        dE = f / max(fp, 1e-12)
        E -= dE
        if abs(dE) < 1e-11:
            break
    nu = 2.0 * math.atan2(math.sqrt(1.0 + e) * math.sin(E * 0.5), math.sqrt(1.0 - e) * math.cos(E * 0.5))
    return math.degrees(nu) % 360.0


def true_to_mean_anomaly(true_anom_deg: float, ecc: float) -> float:
    """Convert true anomaly nu (deg) to mean anomaly M (deg)."""
    e = min(max(float(ecc or 0.0), 0.0), 0.999)
    nu = math.radians(float(true_anom_deg or 0.0) % 360.0)
    if e < 1e-8:
        return math.degrees(nu) % 360.0
    E = 2.0 * math.atan2(math.sqrt(1.0 - e) * math.sin(nu * 0.5), math.sqrt(1.0 + e) * math.cos(nu * 0.5))
    M = E - e * math.sin(E)
    return math.degrees(M) % 360.0


def kepler_to_cartesian_y_up(
    a_m: float,
    ecc: float,
    inc_deg: float,
    argp_deg: float,
    lan_deg: float,
    nu_deg: float,
    mu: float,
) -> Tuple[Tuple[float, float, float], Tuple[float, float, float], float]:
    """Convert Keplerian orbital elements to 3D (pos, vel, speed) in Unity Y-up coordinates.

    Orbital plane i=0 lies in X-Z, with +Y up. Rotation matches prograde rotation about -Y.
    Uses identical orthogonal perifocal->inertial matrix R for BOTH r and v so vis-viva and r x v are exact.
    """
    if a_m <= 0.0 or mu <= 0.0:
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.0

    e = min(max(ecc, 0.0), 0.999)
    p = a_m * (1.0 - e * e)
    nu = math.radians(nu_deg)
    inc = math.radians(inc_deg)
    argp = math.radians(argp_deg)
    lan = math.radians(lan_deg)

    denom = max(1.0 + e * math.cos(nu), 1e-6)
    r_dist = p / denom

    # Perifocal frame in X-Z plane (p-hat = +X, q-hat = +Z)
    x_orb = r_dist * math.cos(nu)
    z_orb = r_dist * math.sin(nu)

    fac = math.sqrt(mu / p)
    vx_orb = -fac * math.sin(nu)
    vz_orb = fac * (e + math.cos(nu))

    # Orthogonal rotation R(lan, inc, argp) mapping (x_orb, 0, z_orb) -> (X, Y, Z)
    cos_l, sin_l = math.cos(lan), math.sin(lan)
    cos_i, sin_i = math.cos(inc), math.sin(inc)
    cos_w, sin_w = math.cos(argp), math.sin(argp)

    r11 = cos_l * cos_w - sin_l * sin_w * cos_i
    r13 = -cos_l * sin_w - sin_l * cos_w * cos_i
    r21 = sin_w * sin_i
    r23 = cos_w * sin_i
    r31 = sin_l * cos_w + cos_l * sin_w * cos_i
    r33 = -sin_l * sin_w + cos_l * cos_w * cos_i

    px = r11 * x_orb + r13 * z_orb
    py = r21 * x_orb + r23 * z_orb
    pz = r31 * x_orb + r33 * z_orb

    vx = r11 * vx_orb + r13 * vz_orb
    vy = r21 * vx_orb + r23 * vz_orb
    vz = r31 * vx_orb + r33 * vz_orb

    speed = math.sqrt(vx * vx + vy * vy + vz * vz)
    return (px, py, pz), (vx, vy, vz), speed


# ---------------------------------------------------------------------------
# Color & ESI Physics
# ---------------------------------------------------------------------------

def planck_color_rgb(temp_k: float) -> Tuple[int, int, int]:
    """Approximate blackbody RGB (0..255) for stars & glowing bodies."""
    t = max(min(temp_k, 40000.0), 800.0) / 100.0
    if t <= 66.0:
        r = 255.0
        g = max(0.0, min(255.0, 99.4708025861 * math.log(t) - 161.1195681661))
        if t <= 19.0:
            b = 0.0
        else:
            b = max(0.0, min(255.0, 138.5177312231 * math.log(t - 10.0) - 305.0447927307))
    else:
        r = max(0.0, min(255.0, 329.698727446 * ((t - 60.0) ** -0.1332047592)))
        g = max(0.0, min(255.0, 288.1221695283 * ((t - 60.0) ** -0.0755148492)))
        b = 255.0
    return int(round(r)), int(round(g)), int(round(b))


def compute_color_from_physics(params: Dict[str, Any], object_type: str) -> str:
    """Derive a physically realistic hex color from temperature, composition, and type."""
    temp = float(params.get("surface_temp_k") or 288.0)
    water = float(params.get("comp_water_pct") or 0.0)
    methane = float(params.get("comp_methane_pct") or 0.0)
    atm = float(params.get("atmosphere_mass_kg") or 0.0)

    if object_type == "blackhole":
        return "#FF8C42"
    if object_type == "hso":
        return "#D0D7E5"
    if object_type == "nebula":
        return "#B56EFF"
    if object_type == "galaxy":
        return "#F2DFC0"
    if object_type in ("pulsar", "magnetar"):
        return "#A8D4FF" if temp >= 5e5 else "#C4E0FF"
    if object_type == "brown_dwarf":
        return "#7A2B45" if temp < 1400 else "#B8472A"
    if object_type in ("star", "red_dwarf", "white_dwarf"):
        r, g, b = planck_color_rgb(max(temp, 1800.0))
        return f"#{r:02X}{g:02X}{b:02X}"
    if object_type == "ice_giant":
        return "#52A5E6"
    if object_type == "gas_giant":
        if temp >= 1000:
            return "#D95236"
        if methane >= 1.5 or temp <= 90:
            return "#5FAEE3"
        if temp <= 140:
            return "#E0C997"
        return "#D6A16A"
    if object_type == "lava_planet" or temp >= 1100:
        return "#E85A2A"
    if object_type == "ocean_planet":
        return "#1D6EC4"
    if object_type == "dwarf_planet":
        return "#B8ADA0"
    if temp <= 170 and water >= 15.0:
        return "#B8D4EE"
    if water >= 15.0 and 255 <= temp <= 350:
        return "#2E7CC4"
    if atm >= 1e17 and 220 <= temp <= 340:
        return "#4E8FD9"
    return "#9C8470"


def _compute_esi(radius_m: float, density: float, esc_v: float, temp_k: float) -> float:
    r_e = max(radius_m / EARTH_RADIUS_M, 1e-6)
    d_e = max(density / 5514.0, 1e-6)
    v_e = max(esc_v / 11186.0, 1e-6)
    t_e = max(temp_k, 1.0)
    t_ref = 288.0
    terms = [
        (1.0 - abs(r_e - 1.0) / (r_e + 1.0)) ** (0.57 / 4.0),
        (1.0 - abs(d_e - 1.0) / (d_e + 1.0)) ** (1.07 / 4.0),
        (1.0 - abs(v_e - 1.0) / (v_e + 1.0)) ** (0.70 / 4.0),
        (1.0 - abs(t_e - t_ref) / (t_e + t_ref)) ** (5.58 / 4.0),
    ]
    esi = 1.0
    for x in terms:
        esi *= max(x, 0.0)
    return round(esi, 3)


# ---------------------------------------------------------------------------
# Physical Plausibility Validation Engine
# ---------------------------------------------------------------------------

def validate_plausibility(params: Dict[str, Any], object_type: str) -> Dict[str, Tuple[bool, str]]:
    """Return {param_key: (is_plausible, note)} for every field against astrophysics bounds."""
    out: Dict[str, Tuple[bool, str]] = {}
    mass = float(params.get("mass_kg") or 0.0)
    rad = float(params.get("radius_m") or 0.0)
    dens = float(params.get("density_kg_m3") or 0.0)
    temp = float(params.get("surface_temp_k") or 0.0)
    lum = float(params.get("luminosity_w") or 0.0)
    albedo = float(params.get("albedo") or 0.0)
    ecc = float(params.get("eccentricity") or 0.0)
    inc = float(params.get("inclination_deg") or 0.0)
    mag = float(params.get("magnetic_field_gauss") or 0.0)
    rot_h = abs(float(params.get("rotation_period_hours") or 0.0))

    # Universal sanity
    if mass <= 0:
        out["mass_kg"] = (False, "Mass must be > 0 kg")
    if rad <= 0:
        out["radius_m"] = (False, "Radius must be > 0 m")
    if albedo < 0.0 or albedo > 1.0:
        out["albedo"] = (False, f"Bond albedo {albedo} outside [0, 1]")
    if ecc < 0.0 or ecc >= 10.0:
        out["eccentricity"] = (False, f"Eccentricity {ecc} out of valid range")
    if inc < -180.0 or inc > 180.0:
        out["inclination_deg"] = (False, f"Inclination {inc}° out of range")

    # Mass/Volume consistency (except Black Hole where radius=Rs is event horizon, not density)
    if mass > 0 and rad > 0 and dens > 0 and object_type != "blackhole":
        calc_d = mass / ((4.0 / 3.0) * math.pi * (rad ** 3))
        ratio = max(calc_d, 1e-12) / max(dens, 1e-12)
        if ratio > 3.5 or ratio < (1.0 / 3.5):
            out["density_kg_m3"] = (False, f"Density {dens:.3g} differs strongly from M/V = {calc_d:.3g} kg/m³")

    if object_type in ("pulsar", "magnetar"):
        m_sun = mass / SOLAR_MASS_KG
        if not (0.8 <= m_sun <= 3.2):
            out["mass_kg"] = (False, f"Neutron star mass {m_sun:.2f} M☉ outside Chandrasekhar/TOV bounds (0.8–3.2 M☉)")
        if not (4000.0 <= rad <= 35000.0):
            out["radius_m"] = (False, f"Neutron star radius {rad/1000:.1f} km implausible (expected 5–30 km)")
        if dens > 0 and dens < 1e14:
            out["density_kg_m3"] = (False, f"Density {dens:.2e} kg/m³ too low for degenerate neutron matter (~1e17 kg/m³)")
        if mag < 1e7:
            out["magnetic_field_gauss"] = (False, f"Magnetic field {mag:.2e} G unusually weak for a pulsar/magnetar")
        if rot_h > 10.0:
            out["rotation_period_hours"] = (False, f"Rotation period {rot_h:.1f} h unusually slow for active pulsar")
    elif object_type == "white_dwarf":
        m_sun = mass / SOLAR_MASS_KG
        if not (0.15 <= m_sun <= 1.44):
            out["mass_kg"] = (False, f"White dwarf mass {m_sun:.2f} M☉ outside electron degeneracy limit (<=1.44 M☉)")
        if not (2.0e6 <= rad <= 2.5e7):
            out["radius_m"] = (False, f"White dwarf radius {rad/1000:.0f} km unusual (expected ~2,000–25,000 km)")
    elif object_type == "brown_dwarf":
        m_j = mass / JUPITER_MASS_KG
        if not (12.0 <= m_j <= 85.0):
            out["mass_kg"] = (False, f"Brown dwarf mass {m_j:.1f} M_J outside 13–80 M_J deuterium-burning range")
    elif object_type == "blackhole":
        if mass > 0 and rad > 0:
            r_s = (2.0 * G_CONST * mass) / (C_CONST ** 2)
            if abs(rad - r_s) / max(r_s, 1.0) > 0.25:
                out["radius_m"] = (False, f"Radius {rad:.3g} m doesn't match Schwarzschild radius {r_s:.3g} m")
    elif object_type in ("star", "red_dwarf"):
        m_sun = mass / SOLAR_MASS_KG
        if object_type == "red_dwarf" and not (0.06 <= m_sun <= 0.65):
            out["mass_kg"] = (False, f"Red dwarf mass {m_sun:.2f} M☉ outside M/late-K dwarf bounds (0.075–0.65 M☉)")
        elif not (0.01 <= m_sun <= 400.0):
            out["mass_kg"] = (False, f"Star mass {m_sun:.3g} M☉ outside stellar range (0.01–400 M☉)")
        if not (5.0e6 <= rad <= 2.5e12):
            out["radius_m"] = (False, f"Stellar radius {rad:.3g} m outside physical stellar range")
        if not (500.0 <= temp <= 250000.0):
            out["surface_temp_k"] = (False, f"Stellar temperature {temp:.0f} K outside stellar range")
        if rad > 0 and temp > 0 and lum > 0:
            sb_lum = 4.0 * math.pi * (rad ** 2) * SIGMA_SB * (temp ** 4)
            lr = lum / max(sb_lum, 1.0)
            if lr > 25.0 or lr < 0.04:
                out["luminosity_w"] = (False, f"Luminosity {lum:.2e} W disagrees with 4πR²σT⁴ ({sb_lum:.2e} W)")
    elif object_type in ("gas_giant", "ice_giant"):
        m_e = mass / EARTH_MASS_KG
        if not (3.0 <= m_e <= 26000.0):
            out["mass_kg"] = (False, f"Giant planet mass {m_e:.2f} M⊕ unusual")
        if not (1.2e7 <= rad <= 3.0e8):
            out["radius_m"] = (False, f"Giant planet radius {rad/1000:.0f} km outside typical range (12,000–300,000 km)")
        if dens > 0 and (dens < 80.0 or dens > 10000.0):
            out["density_kg_m3"] = (False, f"Giant planet density {dens:.0f} kg/m³ unusual (expected 100–6000)")
    elif object_type in ("planet", "ocean_planet", "lava_planet"):
        m_e = mass / EARTH_MASS_KG
        if m_e > 100.0:
            out["mass_kg"] = (False, f"Rocky/terrestrial mass {m_e:.1f} M⊕ would retain H/He envelope (consider Gas Giant)")
        if rad > 2.5e7:
            out["radius_m"] = (False, f"Terrestrial radius {rad/EARTH_RADIUS_M:.1f} R⊕ likely gaseous")
        if dens > 0 and (dens < 400.0 or dens > 30000.0):
            out["density_kg_m3"] = (False, f"Planet density {dens:.0f} kg/m³ unusual")
    elif object_type in ("moon", "sso", "dwarf_planet", "comet"):
        if dens > 0 and (dens < 50.0 or dens > 15000.0):
            out["density_kg_m3"] = (False, f"Small-body/moon density {dens:.0f} kg/m³ outside 50–15000 kg/m³")

    return out


# ---------------------------------------------------------------------------
# Parameter Merge, Calculations & Trust Classification
# ---------------------------------------------------------------------------

def _normalize_composition(params: Dict[str, Any], meta: Dict[str, Any], object_type: str):
    if object_type == "blackhole":
        for k in BASE_COMP_ZERO:
            params[k] = 100.0 if k == "comp_degenerate_pct" else 0.0
            meta.setdefault(k, {"trust": "assumed", "estimated": True, "source": "Type Default (Degenerate Matter)", "source_url": "", "fetch_mode": "default", "plausible": True, "plausibility_note": ""})
        return

    if object_type in ("pulsar", "magnetar", "white_dwarf"):
        user_comp = any(meta.get(k, {}).get("trust") == "user" for k in BASE_COMP_ZERO if k != "comp_degenerate_pct")
        if not user_comp:
            params["comp_degenerate_pct"] = 100.0
            dflt = TYPE_DEFAULTS.get(object_type, TYPE_DEFAULTS["pulsar"])
            for k in BASE_COMP_ZERO:
                if k != "comp_degenerate_pct":
                    params[k] = float(dflt.get(k, 0.0))
            return

    comp_keys = [k for k in BASE_COMP_ZERO if k != "comp_degenerate_pct"]
    vals = {k: max(float(params.get(k) or 0.0), 0.0) for k in comp_keys}
    tot = sum(vals.values())
    if tot <= 0.0:
        dflt = TYPE_DEFAULTS.get(object_type, TYPE_DEFAULTS["planet"])
        for k in comp_keys:
            params[k] = float(dflt.get(k, 0.0))
        params["comp_degenerate_pct"] = 0.0
    elif abs(tot - 100.0) > 0.01:
        for k in comp_keys:
            params[k] = round((vals[k] / tot) * 100.0, 3)


def fill_and_estimate(
    partial: Dict[str, Any],
    sources: Dict[str, str],
    object_type: str,
    source_urls: Optional[Dict[str, str]] = None,
    trust_overrides: Optional[Dict[str, str]] = None,
    fetch_mode: str = "live",
) -> Dict[str, Any]:
    """Combine User -> Live Internet -> Calculated -> Assumed values with strict trust metadata."""
    source_urls = source_urls or {}
    trust_overrides = trust_overrides or {}
    defaults = TYPE_DEFAULTS.get(object_type, TYPE_DEFAULTS["planet"])

    params: Dict[str, Any] = {}
    meta: Dict[str, Dict[str, Any]] = {}

    for pdef in PARAM_DEFINITIONS:
        k = pdef["key"]
        if k in partial and partial[k] is not None and partial[k] != "":
            params[k] = partial[k]
            src_label = sources.get(k, "User Input")
            t_mode = trust_overrides.get(k)
            if not t_mode:
                if src_label in ("User Edited", "User Input", "Pasted Text", "Chat Edit", "Chat Paste"):
                    t_mode = "user"
                elif "Offline" in src_label or "Assumed" in src_label or "Default" in src_label:
                    t_mode = "assumed"
                elif "Loaded .ubox" in src_label:
                    t_mode = "user"
                else:
                    t_mode = "verified"
            f_mode = "user" if t_mode == "user" else ("offline" if "Offline" in src_label else ("live" if t_mode == "verified" else "default"))
            meta[k] = {
                "trust": t_mode,
                "estimated": (t_mode == "assumed"),
                "derived_from_assumed": False,
                "source": src_label,
                "source_url": source_urls.get(k, ""),
                "fetch_mode": f_mode,
                "plausible": True,
                "plausibility_note": "",
            }
        else:
            val = defaults.get(k, 0.0 if pdef["type"] == "number" else (False if pdef["type"] == "toggle" else ""))
            params[k] = val
            if pdef.get("calculated"):
                meta[k] = {
                    "trust": "calculated",
                    "estimated": False,
                    "derived_from_assumed": True,
                    "source": "Calculated",
                    "source_url": "",
                    "fetch_mode": "calculated",
                    "plausible": True,
                    "plausibility_note": "",
                }
            else:
                meta[k] = {
                    "trust": "assumed",
                    "estimated": True,
                    "derived_from_assumed": True,
                    "source": "Type Default (Assumed)",
                    "source_url": "",
                    "fetch_mode": "default",
                    "plausible": True,
                    "plausibility_note": "No live value found; using type-appropriate estimate",
                }

    if not params.get("name"):
        params["name"] = "Custom Object"
        meta["name"]["trust"] = "assumed"
        meta["name"]["estimated"] = True
        meta["name"]["source"] = "Default Name (Assumed)"

    # Clean description of any tool notes
    desc = str(params.get("description") or "").strip()
    desc = re.sub(r"Created with US Object Creator.*$", "", desc, flags=re.I).strip()
    params["description"] = desc

    # Normalize composition
    _normalize_composition(params, meta, object_type)

    mass = max(float(params.get("mass_kg") or 1.0), 1.0)
    radius = max(float(params.get("radius_m") or 1.0), 1.0)

    # Temperature consistency: sync avg_temp_k <-> surface_temp_k and estimate diurnal min/max
    if meta.get("avg_temp_k", {}).get("trust") == "user" and meta.get("surface_temp_k", {}).get("trust") == "assumed":
        params["surface_temp_k"] = float(params["avg_temp_k"])
        meta["surface_temp_k"] = {**meta["surface_temp_k"], "trust": "calculated", "estimated": False, "source": "Synced from Average Temperature"}
    elif meta.get("avg_temp_k", {}).get("trust") == "assumed":
        t_cur = float(params.get("surface_temp_k") or 288.0)
        params["avg_temp_k"] = t_cur
        dep_t = meta["surface_temp_k"]["trust"] == "assumed"
        meta["avg_temp_k"] = {"trust": "calculated", "estimated": dep_t, "derived_from_assumed": dep_t, "source": "Synced from Surface Temperature", "source_url": "", "fetch_mode": "calculated", "plausible": True, "plausibility_note": ""}

    t_cur = max(float(params.get("surface_temp_k") or 0.0), 0.0)
    atm_tmp = max(float(params.get("atmosphere_mass_kg") or 0.0), 0.0)
    spread = 0.08 if object_type in ("star", "red_dwarf", "white_dwarf", "pulsar", "magnetar") else (0.15 if atm_tmp > 1e16 else 0.40)
    if meta.get("min_temp_k", {}).get("trust") == "assumed":
        params["min_temp_k"] = round(max(t_cur * (1.0 - spread), 0.0), 2)
    if meta.get("max_temp_k", {}).get("trust") == "assumed":
        params["max_temp_k"] = round(t_cur * (1.0 + spread), 2)

    # EOS / Schwarzschild Calculated Radius (calc_radius_m) + BH fallback
    if object_type == "blackhole":
        r_eos = (2.0 * G_CONST * mass) / (C_CONST ** 2)
        if meta["radius_m"]["trust"] == "assumed":
            radius = r_eos
            params["radius_m"] = radius
            meta["radius_m"] = {
                "trust": "calculated",
                "estimated": meta["mass_kg"]["trust"] == "assumed",
                "derived_from_assumed": meta["mass_kg"]["trust"] == "assumed",
                "source": "Calculated (Schwarzschild 2GM/c²)",
                "source_url": "",
                "fetch_mode": "calculated",
                "plausible": True,
                "plausibility_note": "",
            }
    elif object_type in ("pulsar", "magnetar"):
        r_eos = 10500.0 * ((mass / (1.4 * SOLAR_MASS_KG)) ** -0.05)
    elif object_type == "white_dwarf":
        r_eos = 5.8e6 * ((mass / SOLAR_MASS_KG) ** (-1.0 / 3.0))
    elif object_type in ("star", "red_dwarf"):
        ms = max(mass / SOLAR_MASS_KG, 0.05)
        r_eos = SOLAR_RADIUS_M * (ms ** 0.8 if ms < 1.0 else ms ** 0.57)
    elif object_type == "brown_dwarf":
        r_eos = 0.95 * JUPITER_RADIUS_M
    elif object_type in ("gas_giant", "ice_giant"):
        r_eos = JUPITER_RADIUS_M * ((max(mass, 1e24) / JUPITER_MASS_KG) ** 0.08) if object_type == "gas_giant" else 2.46e7 * ((max(mass, 1e24) / (17.15 * EARTH_MASS_KG)) ** 0.30)
    else:
        r_eos = EARTH_RADIUS_M * ((max(mass, 1e10) / EARTH_MASS_KG) ** 0.27)
    params["calc_radius_m"] = r_eos

    # Density derived from M/V if not explicitly provided
    if mass > 0 and radius > 0 and meta["density_kg_m3"]["trust"] == "assumed":
        vol = (4.0 / 3.0) * math.pi * (radius ** 3)
        params["density_kg_m3"] = mass / vol if vol > 0 else 5514.0
        dep_assumed = (meta["mass_kg"]["trust"] == "assumed") or (meta["radius_m"]["trust"] == "assumed")
        meta["density_kg_m3"] = {
            "trust": "calculated",
            "estimated": dep_assumed,
            "derived_from_assumed": dep_assumed,
            "source": "Calculated (M / V)",
            "source_url": "",
            "fetch_mode": "calculated",
            "plausible": True,
            "plausibility_note": "",
        }

    # Stefan-Boltzmann Luminosity for luminous bodies if not provided
    if object_type in ("star", "red_dwarf", "white_dwarf", "brown_dwarf", "pulsar", "magnetar") and radius > 0 and meta["luminosity_w"]["trust"] == "assumed":
        temp = float(params.get("surface_temp_k") or 5778.0)
        params["luminosity_w"] = 4.0 * math.pi * (radius ** 2) * SIGMA_SB * (temp ** 4)
        dep_assumed = (meta["radius_m"]["trust"] == "assumed") or (meta["surface_temp_k"]["trust"] == "assumed")
        meta["luminosity_w"] = {
            "trust": "calculated",
            "estimated": dep_assumed,
            "derived_from_assumed": dep_assumed,
            "source": "Calculated (Stefan-Boltzmann 4πR²σT⁴)",
            "source_url": "",
            "fetch_mode": "calculated",
            "plausible": True,
            "plausibility_note": "",
        }

    # Orbital Kepler 3rd Law consistency: if bound orbit & host mass known
    a_orb = max(float(params.get("semi_major_axis_m") or 0.0), 0.0)
    p_days = max(float(params.get("orbital_period_days") or 0.0), 0.0)
    host_mass = max(float(params.get("host_mass_kg") or 0.0), 0.0)
    if (a_orb > 0 or p_days > 0) and host_mass <= 0 and object_type in ("planet", "ocean_planet", "lava_planet", "gas_giant", "ice_giant", "dwarf_planet", "sso", "comet"):
        if a_orb > 0 and p_days > 0:
            t_s = p_days * DAY_S
            m_tot = (4.0 * (math.pi ** 2) * (a_orb ** 3)) / (G_CONST * (t_s ** 2))
            host_mass = max(m_tot - mass, 0.0)
            params["host_mass_kg"] = host_mass
            meta["host_mass_kg"] = {
                "trust": "calculated",
                "estimated": False,
                "derived_from_assumed": (meta["semi_major_axis_m"]["trust"] == "assumed" or meta["orbital_period_days"]["trust"] == "assumed"),
                "source": "Calculated (Kepler 3rd Law)",
                "source_url": "",
                "fetch_mode": "calculated",
                "plausible": True,
                "plausibility_note": "",
            }
        elif a_orb > 0 or p_days > 0:
            host_mass = SOLAR_MASS_KG
            params["host_mass_kg"] = host_mass

    mu = G_CONST * (host_mass + mass) if host_mass > 0 else 0.0
    if a_orb > 0 and meta["orbital_period_days"]["trust"] == "assumed" and mu > 0:
        params["orbital_period_days"] = (2.0 * math.pi * math.sqrt((a_orb ** 3) / mu)) / DAY_S
        meta["orbital_period_days"] = {
            "trust": "calculated",
            "estimated": meta["semi_major_axis_m"]["trust"] == "assumed",
            "derived_from_assumed": meta["semi_major_axis_m"]["trust"] == "assumed",
            "source": "Calculated (Kepler 3rd Law)",
            "source_url": "",
            "fetch_mode": "calculated",
            "plausible": True,
            "plausibility_note": "",
        }
    elif p_days > 0 and a_orb == 0 and mu > 0:
        t_s = p_days * DAY_S
        a_orb = ((mu * (t_s ** 2)) / (4.0 * (math.pi ** 2))) ** (1.0 / 3.0)
        params["semi_major_axis_m"] = a_orb
        meta["semi_major_axis_m"] = {
            "trust": "calculated",
            "estimated": meta["orbital_period_days"]["trust"] == "assumed",
            "derived_from_assumed": meta["orbital_period_days"]["trust"] == "assumed",
            "source": "Calculated (Kepler 3rd Law)",
            "source_url": "",
            "fetch_mode": "calculated",
            "plausible": True,
            "plausibility_note": "",
        }

    # Sync Mean Anomaly <-> True Anomaly
    ecc_orb = min(max(float(params.get("eccentricity") or 0.0), 0.0), 0.999)
    if meta.get("mean_anomaly_deg", {}).get("trust") == "user" and meta.get("true_anomaly_deg", {}).get("trust") != "user":
        params["true_anomaly_deg"] = round(mean_to_true_anomaly(float(params["mean_anomaly_deg"]), ecc_orb), 4)
        meta["true_anomaly_deg"] = {"trust": "calculated", "estimated": False, "derived_from_assumed": False, "source": "Calculated (Kepler Eq. from Mean Anomaly)", "source_url": "", "fetch_mode": "calculated", "plausible": True, "plausibility_note": ""}
    elif meta.get("mean_anomaly_deg", {}).get("trust") != "user":
        params["mean_anomaly_deg"] = round(true_to_mean_anomaly(float(params.get("true_anomaly_deg") or 0.0), ecc_orb), 4)

    # Tidal locking: sync rotation period to orbital period if orbital period > 0
    if params.get("tidally_locked") and float(params.get("orbital_period_days") or 0.0) > 0 and meta["rotation_period_hours"]["trust"] == "assumed":
        params["rotation_period_hours"] = float(params["orbital_period_days"]) * 24.0
        meta["rotation_period_hours"]["source"] = "Calculated (Tidally Locked)"
        meta["rotation_period_hours"]["trust"] = "calculated"
        meta["rotation_period_hours"]["estimated"] = False

    # Cartesian 3D Position & Velocity from Keplerian elements (unless user manually set vectors)
    vec_keys = ("pos_x_m", "pos_y_m", "pos_z_m", "vel_x_m_s", "vel_y_m_s", "vel_z_m_s")
    user_set_vecs = any(meta[vk]["trust"] == "user" for vk in vec_keys)
    user_set_speed = meta.get("orbital_velocity_m_s", {}).get("trust") == "user"
    if a_orb > 0 and mu > 0 and not user_set_vecs:
        (px, py, pz), (vx, vy, vz), v_mag = kepler_to_cartesian_y_up(
            a_orb,
            ecc_orb,
            float(params.get("inclination_deg") or 0.0),
            float(params.get("arg_pericenter_deg") or 0.0),
            float(params.get("long_asc_node_deg") or 0.0),
            float(params.get("true_anomaly_deg") or 0.0),
            mu,
        )
        if user_set_speed and v_mag > 0:
            scale = max(float(params.get("orbital_velocity_m_s") or v_mag), 0.0) / v_mag
            vx, vy, vz = vx * scale, vy * scale, vz * scale
            v_mag = math.sqrt(vx * vx + vy * vy + vz * vz)
        params["pos_x_m"], params["pos_y_m"], params["pos_z_m"] = px, py, pz
        params["vel_x_m_s"], params["vel_y_m_s"], params["vel_z_m_s"] = vx, vy, vz
        if not user_set_speed:
            params["orbital_velocity_m_s"] = v_mag
        dep_orb_assumed = (meta["semi_major_axis_m"]["trust"] == "assumed") or (meta["host_mass_kg"]["trust"] == "assumed")
        for vk in vec_keys:
            meta[vk] = {
                "trust": "calculated",
                "estimated": dep_orb_assumed,
                "derived_from_assumed": dep_orb_assumed,
                "source": "Calculated (3D Keplerian State)",
                "source_url": "",
                "fetch_mode": "calculated",
                "plausible": True,
                "plausibility_note": "",
            }
        if not user_set_speed:
            meta["orbital_velocity_m_s"] = {
                "trust": "calculated",
                "estimated": dep_orb_assumed,
                "derived_from_assumed": dep_orb_assumed,
                "source": "Calculated (Vis-Viva)",
                "source_url": "",
                "fetch_mode": "calculated",
                "plausible": True,
                "plausibility_note": "",
            }
    elif user_set_vecs:
        vx, vy, vz = float(params["vel_x_m_s"]), float(params["vel_y_m_s"]), float(params["vel_z_m_s"])
        params["orbital_velocity_m_s"] = math.sqrt(vx * vx + vy * vy + vz * vz)

    # Derived physical quantities
    g_surf = (G_CONST * mass) / (radius ** 2)
    v_esc = math.sqrt((2.0 * G_CONST * mass) / radius)
    params["volume_m3"] = (4.0 / 3.0) * math.pi * (radius ** 3)
    params["surface_gravity_m_s2"] = g_surf
    params["escape_velocity_m_s"] = v_esc
    params["earth_similarity"] = _compute_esi(radius, float(params["density_kg_m3"] or 5514.0), v_esc, float(params["surface_temp_k"] or 288.0))
    params["pericenter_m"] = a_orb * (1.0 - ecc_orb)
    params["apocenter_m"] = a_orb * (1.0 + ecc_orb)

    atm_mass = max(float(params.get("atmosphere_mass_kg") or 0.0), 0.0)
    area_s = 4.0 * math.pi * (radius ** 2)
    col_mass = atm_mass / area_s if area_s > 0 else 0.0
    p_surf = col_mass * g_surf
    params["mass_air_column_kg_m2"] = col_mass
    params["surface_pressure_pa"] = p_surf

    mmw_g = max(float(params.get("mean_molecular_weight") or 28.97), 1.0)
    mmw = mmw_g * 1e-3
    dof = max(float(params.get("degrees_of_freedom") or 5), 3.0)
    gamma_g = (dof + 2.0) / dof
    temp_k = max(float(params.get("surface_temp_k") or 288.0), 1.0)
    params["atm_density_kg_m3"] = (p_surf * mmw) / (8.31446 * temp_k) if atm_mass > 0 else 0.0
    params["atmosphere_scale_height_m"] = (8.31446 * temp_k) / (mmw * max(g_surf, 1e-6)) if atm_mass > 0 else 0.0
    params["speed_of_sound_m_s"] = math.sqrt((gamma_g * 8.31446 * temp_k) / mmw) if atm_mass > 0 else 0.0

    # Specific heat & lapse rate
    cp_calc = ((dof + 2.0) / 2.0) * (8314.462 / mmw_g)
    if meta.get("specific_heat_cp", {}).get("trust") != "user":
        params["specific_heat_cp"] = round(cp_calc, 2)
        meta["specific_heat_cp"] = {"trust": "calculated", "estimated": meta["mean_molecular_weight"]["trust"] == "assumed", "derived_from_assumed": meta["mean_molecular_weight"]["trust"] == "assumed", "source": "Calculated (Ideal Gas cp)", "source_url": "", "fetch_mode": "calculated", "plausible": True, "plausibility_note": ""}
    cp_use = max(float(params.get("specific_heat_cp") or cp_calc), 1.0)
    if meta.get("lapse_rate_k_m", {}).get("trust") != "user":
        params["lapse_rate_k_m"] = round(g_surf / cp_use, 6)
        meta["lapse_rate_k_m"] = {"trust": "calculated", "estimated": meta["mass_kg"]["trust"] == "assumed", "derived_from_assumed": meta["mass_kg"]["trust"] == "assumed", "source": "Calculated (g / cp)", "source_url": "", "fetch_mode": "calculated", "plausible": True, "plausibility_note": ""}

    # Greenhouse effect estimate (optical depth approximation scaling with pressure & CO2/H2O/CH4)
    if atm_mass > 1e12 and object_type not in ("star", "red_dwarf", "white_dwarf", "pulsar", "magnetar", "blackhole", "nebula", "galaxy", "hso"):
        emiss = min(max(float(params.get("emissivity_ir") or 0.65), 0.05), 1.0)
        p_atm = min(p_surf / 101325.0, 100.0)
        tau_gh = max(0.0, (1.0 - emiss) * 1.15 * (p_atm ** 0.25))
        t_eq_approx = t_cur / ((1.0 + 0.75 * tau_gh) ** 0.25)
        params["greenhouse_effect_k"] = round(max(t_cur - t_eq_approx, 0.0), 2)
    else:
        params["greenhouse_effect_k"] = 0.0

    mag_g = float(params.get("magnetic_field_gauss") or 0.0)
    params["magnetosphere_size_m"] = radius * (1.0 + (mag_g / 0.31) ** 0.33 * 9.0) if mag_g > 0 else 0.0

    # Sync surface visual toggles consistently when still assumed
    rocky_surf_types = ("planet", "ocean_planet", "lava_planet", "dwarf_planet", "moon", "sso", "comet")
    atm_surf_types = ("planet", "ocean_planet", "lava_planet", "gas_giant", "ice_giant", "dwarf_planet", "brown_dwarf")
    if meta["show_atmosphere"]["trust"] == "assumed":
        params["show_atmosphere"] = (object_type in atm_surf_types) and atm_mass > 1e12
    if meta["show_clouds"]["trust"] == "assumed":
        params["show_clouds"] = (object_type in ("planet", "ocean_planet", "gas_giant", "ice_giant", "brown_dwarf")) and atm_mass > 1e15
    if meta["use_water"]["trust"] == "assumed":
        params["use_water"] = (object_type in ("planet", "ocean_planet")) and float(params.get("comp_water_pct") or 0.0) >= 0.02 and 255.0 <= temp_k <= 390.0 and atm_mass > 1e14
    if meta["use_ice"]["trust"] == "assumed":
        params["use_ice"] = (object_type in rocky_surf_types or object_type == "ice_giant") and float(params.get("comp_water_pct") or 0.0) > 0.05 and temp_k < 290.0
    if meta["use_snow"]["trust"] == "assumed":
        params["use_snow"] = (object_type in ("planet", "ocean_planet", "dwarf_planet")) and atm_mass > 1e14 and float(params.get("comp_water_pct") or 0.0) > 0.02 and 180.0 <= temp_k < 295.0
    if meta.get("grav_lensing", {}).get("trust") == "assumed":
        params["grav_lensing"] = (object_type == "blackhole")

    # Propagate assumed-dependency flag on calculated fields
    for pdef in PARAM_DEFINITIONS:
        if pdef.get("calculated"):
            ck = pdef["key"]
            if ck in ("volume_m3",):
                dep_ass = meta["radius_m"]["trust"] == "assumed"
            elif ck in ("calc_radius_m",):
                dep_ass = meta["mass_kg"]["trust"] == "assumed"
            elif ck in ("surface_gravity_m_s2", "escape_velocity_m_s", "earth_similarity"):
                dep_ass = (meta["mass_kg"]["trust"] == "assumed") or (meta["radius_m"]["trust"] == "assumed")
            elif ck in ("pericenter_m", "apocenter_m"):
                dep_ass = meta["semi_major_axis_m"]["trust"] == "assumed"
            elif ck in ("surface_pressure_pa", "atm_density_kg_m3", "mass_air_column_kg_m2", "atmosphere_scale_height_m", "speed_of_sound_m_s", "greenhouse_effect_k"):
                dep_ass = meta["atmosphere_mass_kg"]["trust"] == "assumed"
            elif ck == "magnetosphere_size_m":
                dep_ass = meta["magnetic_field_gauss"]["trust"] == "assumed"
            else:
                dep_ass = meta[ck].get("derived_from_assumed", False)
            meta[ck]["derived_from_assumed"] = dep_ass
            meta[ck]["estimated"] = dep_ass

    # Color from physics unless user set it
    if meta.get("color_hex", {}).get("trust") != "user":
        params["color_hex"] = compute_color_from_physics(params, object_type)
        dep_c = (meta["surface_temp_k"]["trust"] == "assumed") and object_type in ("star", "red_dwarf", "white_dwarf", "brown_dwarf", "planet", "ocean_planet", "lava_planet", "gas_giant", "ice_giant")
        meta["color_hex"] = {
            "trust": "calculated",
            "estimated": dep_c,
            "derived_from_assumed": dep_c,
            "source": "Calculated (Blackbody / Surface Physics)",
            "source_url": "",
            "fetch_mode": "calculated",
            "plausible": True,
            "plausibility_note": "",
        }

    # Physical plausibility check — downgrades live "verified" -> "unverified_live" if implausible!
    plaus_map = validate_plausibility(params, object_type)
    warnings: List[str] = []
    for k, (ok, note) in plaus_map.items():
        if k in meta:
            meta[k]["plausible"] = ok
            meta[k]["plausibility_note"] = note
            if not ok:
                warnings.append(f"{k}: {note}")
                if meta[k]["trust"] == "verified":
                    meta[k]["trust"] = "unverified_live"

    return {
        "object_type": object_type,
        "params": params,
        "meta": meta,
        "hidden_keys": HIDDEN_BY_TYPE.get(object_type, []),
        "plausibility_warnings": warnings,
        "fetch_mode": fetch_mode,
    }


# ---------------------------------------------------------------------------
# Live Internet APIs: NASA Exoplanet Archive, JPL SBDB, Wikipedia
# ---------------------------------------------------------------------------

def _query_nasa_exoplanet(name: str) -> Tuple[Dict[str, Any], Dict[str, str], Dict[str, str], Optional[str], List[Dict[str, Any]]]:
    """Query NASA Exoplanet Archive TAP API (exact match first, then smart normalized fallback)."""
    found: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    urls: Dict[str, str] = {}
    detected_type: Optional[str] = None
    sibling_planets: List[Dict[str, Any]] = []

    clean = re.sub(r"\s+", " ", name.strip()).replace("'", "''")
    if len(clean) < 2:
        return found, sources, urls, detected_type, sibling_planets

    cols = "pl_name,hostname,pl_bmasse,pl_rade,pl_dens,pl_eqt,pl_orbper,pl_orbsmax,pl_orbeccen,pl_orbincl,st_mass,st_rad,st_teff,st_lum,st_age,sy_pnum"
    queries = [
        f"select top 1 {cols} from pscomppars where lower(pl_name) = lower('{clean}')",
    ]
    # Only allow LIKE if the name looks like an exoplanet designation (contains space/hyphen+letter or digit)
    if re.search(r"(\d|-[a-zA-Z]|\s[b-zB-Z]$)", clean):
        queries.append(f"select top 1 {cols} from pscomppars where lower(pl_name) like lower('%{clean}%')")

    api_url = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
    row = None
    used_url = ""
    for sql in queries:
        data, used_url = _http_get_json(api_url, params={"query": sql, "format": "json"}, timeout=8)
        if isinstance(data, list) and data:
            row = data[0]
            break

    if not row:
        return found, sources, urls, detected_type, sibling_planets

    src = "NASA Exoplanet Archive (Live)"
    if row.get("pl_name"):
        found["name"] = row["pl_name"]
        sources["name"] = src
        urls["name"] = used_url
    if row.get("pl_bmasse") is not None:
        found["mass_kg"] = float(row["pl_bmasse"]) * EARTH_MASS_KG
        sources["mass_kg"] = src
        urls["mass_kg"] = used_url
    if row.get("pl_rade") is not None:
        r_earth = float(row["pl_rade"])
        found["radius_m"] = r_earth * EARTH_RADIUS_M
        sources["radius_m"] = src
        urls["radius_m"] = used_url
        detected_type = "gas_giant" if r_earth > 3.8 else "planet"
    elif found.get("mass_kg", 0) > 15 * EARTH_MASS_KG:
        detected_type = "gas_giant"
    else:
        detected_type = "planet"
    if row.get("pl_dens") is not None:
        found["density_kg_m3"] = float(row["pl_dens"]) * 1000.0
        sources["density_kg_m3"] = src
        urls["density_kg_m3"] = used_url
    if row.get("pl_eqt") is not None:
        found["surface_temp_k"] = float(row["pl_eqt"])
        sources["surface_temp_k"] = src
        urls["surface_temp_k"] = used_url
    if row.get("pl_orbsmax") is not None:
        found["semi_major_axis_m"] = float(row["pl_orbsmax"]) * AU_M
        sources["semi_major_axis_m"] = src
        urls["semi_major_axis_m"] = used_url
    if row.get("pl_orbper") is not None:
        found["orbital_period_days"] = float(row["pl_orbper"])
        sources["orbital_period_days"] = src
        urls["orbital_period_days"] = used_url
    if row.get("pl_orbeccen") is not None:
        found["eccentricity"] = float(row["pl_orbeccen"])
        sources["eccentricity"] = src
        urls["eccentricity"] = used_url
    if row.get("pl_orbincl") is not None:
        found["inclination_deg"] = float(row["pl_orbincl"])
        sources["inclination_deg"] = src
        urls["inclination_deg"] = used_url
    if row.get("st_mass") is not None:
        found["host_mass_kg"] = float(row["st_mass"]) * SOLAR_MASS_KG
        sources["host_mass_kg"] = src
        urls["host_mass_kg"] = used_url

    host = (row.get("hostname") or "").strip()
    if host:
        found["description"] = f"Confirmed exoplanet orbiting {host}" + (
            f" in a {int(row['sy_pnum'])}-planet system." if row.get("sy_pnum") else "."
        )
        sources["description"] = src
        urls["description"] = used_url
        # Also query all planets around this host star for whole-system research
        h_clean = host.replace("'", "''")
        sib_sql = f"select {cols} from pscomppars where lower(hostname) = lower('{h_clean}') order by pl_orbsmax asc"
        sib_data, _ = _http_get_json(api_url, params={"query": sib_sql, "format": "json"}, timeout=8)
        if isinstance(sib_data, list):
            sibling_planets = sib_data

    return found, sources, urls, detected_type, sibling_planets


def _query_nasa_exoplanet_host(hostname: str) -> Tuple[List[Dict[str, Any]], str]:
    clean = re.sub(r"\s+(?:system|planetary system)$", "", hostname.strip(), flags=re.I).replace("'", "''")
    cols = "pl_name,hostname,pl_bmasse,pl_rade,pl_dens,pl_eqt,pl_orbper,pl_orbsmax,pl_orbeccen,pl_orbincl,st_mass,st_rad,st_teff,st_lum,st_age,sy_pnum"
    api_url = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
    sql = f"select {cols} from pscomppars where lower(hostname) = lower('{clean}') order by pl_orbsmax asc"
    rows, used_url = _http_get_json(api_url, params={"query": sql, "format": "json"}, timeout=8)
    if isinstance(rows, list) and rows:
        return rows, used_url
    return [], used_url


def _query_jpl_sbdb(name: str) -> Tuple[Dict[str, Any], Dict[str, str], Dict[str, str], Optional[str]]:
    """Query JPL Small-Body Database API for asteroids, comets, dwarf planets + orbital elements."""
    found: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    urls: Dict[str, str] = {}
    detected_type: Optional[str] = None
    data, used_url = _http_get_json(
        "https://ssd-api.jpl.nasa.gov/sbdb.api",
        params={"sstr": name.strip(), "phys-par": "1"},
        timeout=8,
    )
    if not isinstance(data, dict) or "object" not in data:
        return found, sources, urls, detected_type

    src = "JPL Small-Body DB (Live)"
    obj = data["object"]
    found["name"] = obj.get("fullname") or name
    sources["name"] = src
    urls["name"] = used_url
    kind = (obj.get("kind") or "").lower()
    detected_type = "comet" if "c" in kind else "sso"

    # Physical parameters
    for p in data.get("phys_par", []):
        pname = p.get("name")
        val = p.get("value")
        if val is None:
            continue
        try:
            fval = float(val)
        except ValueError:
            continue
        if pname == "diameter":
            found["radius_m"] = (fval * 1000.0) / 2.0
            sources["radius_m"] = src
            urls["radius_m"] = used_url
        elif pname == "GM":
            found["mass_kg"] = (fval * 1e9) / G_CONST
            sources["mass_kg"] = src
            urls["mass_kg"] = used_url
        elif pname == "density":
            found["density_kg_m3"] = fval * 1000.0
            sources["density_kg_m3"] = src
            urls["density_kg_m3"] = used_url
        elif pname == "albedo":
            found["albedo"] = fval
            sources["albedo"] = src
            urls["albedo"] = used_url
        elif pname == "rot_per":
            found["rotation_period_hours"] = fval
            sources["rotation_period_hours"] = src
            urls["rotation_period_hours"] = used_url

    # Orbital elements from JPL
    orbit = data.get("orbit", {})
    found["host_mass_kg"] = SOLAR_MASS_KG
    sources["host_mass_kg"] = src
    urls["host_mass_kg"] = used_url
    for el in orbit.get("elements", []):
        ename = el.get("name")
        val = el.get("value")
        if val is None:
            continue
        try:
            fval = float(val)
        except ValueError:
            continue
        if ename == "a":
            found["semi_major_axis_m"] = fval * AU_M
            sources["semi_major_axis_m"] = src
            urls["semi_major_axis_m"] = used_url
        elif ename == "e":
            found["eccentricity"] = fval
            sources["eccentricity"] = src
            urls["eccentricity"] = used_url
        elif ename == "i":
            found["inclination_deg"] = fval
            sources["inclination_deg"] = src
            urls["inclination_deg"] = used_url
        elif ename == "w":
            found["arg_pericenter_deg"] = fval
            sources["arg_pericenter_deg"] = src
            urls["arg_pericenter_deg"] = used_url
        elif ename == "om":
            found["long_asc_node_deg"] = fval
            sources["long_asc_node_deg"] = src
            urls["long_asc_node_deg"] = used_url
        elif ename == "per":
            found["orbital_period_days"] = fval * 365.25 if el.get("units") == "y" else fval
            sources["orbital_period_days"] = src
            urls["orbital_period_days"] = used_url

    return found, sources, urls, detected_type


def _classify_from_wiki(wikitext: str, first_sent: str) -> Optional[str]:
    low_wt = wikitext.lower()
    low_fs = first_sent.lower()

    m_box = re.search(r"\{\{\s*infobox\s+([^\n|}]+)", low_wt)
    if m_box:
        box = m_box.group(1).strip()
        if "black hole" in box:
            return "blackhole"
        if "magnetar" in box:
            return "magnetar"
        if "pulsar" in box or "neutron star" in box:
            return "pulsar"
        if "nebula" in box:
            return "nebula"
        if "galaxy" in box:
            return "galaxy"
        if "comet" in box:
            return "comet"
        if "dwarf planet" in low_fs:
            return "dwarf_planet"
        if "minor planet" in box or "asteroid" in box:
            return "sso"
        if "spaceflight" in box or "spacecraft" in box or "observatory" in box:
            return "hso"
        if "star" in box:
            if "white dwarf" in low_fs:
                return "white_dwarf"
            if "brown dwarf" in low_fs:
                return "brown_dwarf"
            if "red dwarf" in low_fs or "m-type" in low_fs:
                return "red_dwarf"
            return "star"
        if "planet" in box:
            if "ice giant" in low_fs:
                return "ice_giant"
            if "gas giant" in low_fs:
                return "gas_giant"
            if any(w in low_fs for w in ("moon", "natural satellite")):
                return "moon"
            if "dwarf planet" in low_fs:
                return "dwarf_planet"
            if "ocean planet" in low_fs or "water world" in low_fs:
                return "ocean_planet"
            if "lava planet" in low_fs:
                return "lava_planet"
            return "planet"

    if "black hole" in low_fs:
        return "blackhole"
    if "magnetar" in low_fs:
        return "magnetar"
    if "pulsar" in low_fs or "neutron star" in low_fs:
        return "pulsar"
    if "white dwarf" in low_fs:
        return "white_dwarf"
    if "brown dwarf" in low_fs:
        return "brown_dwarf"
    if "red dwarf" in low_fs:
        return "red_dwarf"
    if "nebula" in low_fs:
        return "nebula"
    if "galaxy" in low_fs:
        return "galaxy"
    if "ice giant" in low_fs:
        return "ice_giant"
    if "gas giant" in low_fs:
        return "gas_giant"
    if "lava planet" in low_fs:
        return "lava_planet"
    if "ocean planet" in low_fs or "water world" in low_fs:
        return "ocean_planet"
    if "exoplanet" in low_fs or "extrasolar planet" in low_fs or "super-earth" in low_fs:
        return "planet"
    if "comet" in low_fs:
        return "comet"
    if "dwarf planet" in low_fs:
        return "dwarf_planet"
    if "asteroid" in low_fs or "trans-neptunian" in low_fs:
        return "sso"
    if "natural satellite" in low_fs or "moon of" in low_fs:
        return "moon"
    if "space telescope" in low_fs or "spacecraft" in low_fs or "space probe" in low_fs:
        return "hso"
    if any(w in low_fs for w in ("main-sequence star", "red giant", "supergiant", "binary star", "star in the", "is a star")):
        return "star"
    if "planet" in low_fs:
        return "planet"
    return None


def _is_astronomy_article(summary_json: Dict[str, Any], wikitext: str) -> bool:
    if summary_json.get("type") == "disambiguation":
        return False
    text = (summary_json.get("extract") or "").lower() + " " + wikitext[:1500].lower()
    astro_terms = (
        "planet", "star", "moon", "satellite", "asteroid", "comet", "galaxy", "nebula",
        "pulsar", "neutron star", "magnetar", "black hole", "exoplanet", "white dwarf", "brown dwarf",
        "spacecraft", "telescope", "constellation", "light-year", "parsec",
        "astronomical", "orbit", "infobox planet", "infobox star", "infobox comet",
        "infobox minor planet", "infobox pulsar", "infobox spaceflight", "infobox galaxy", "infobox nebula",
    )
    return any(t in text for t in astro_terms)


def _query_wikipedia(name: str, name_hint: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, str], Dict[str, str], Optional[str], str]:
    """Query Wikipedia search + REST summary + Infobox wikitext with smart astronomy disambiguation."""
    found: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    urls: Dict[str, str] = {}
    detected_type: Optional[str] = None
    summary_text = ""

    suffixes = {
        "planet": " (planet)",
        "ocean_planet": " (planet)",
        "lava_planet": " (planet)",
        "gas_giant": " (planet)",
        "ice_giant": " (planet)",
        "dwarf_planet": " (dwarf planet)",
        "moon": " (moon)",
        "star": " (star)",
        "red_dwarf": " (star)",
        "white_dwarf": " (star)",
        "brown_dwarf": " (brown dwarf)",
        "pulsar": " (pulsar)",
        "magnetar": " (magnetar)",
        "sso": " (asteroid)",
        "comet": " (comet)",
        "blackhole": " (black hole)",
        "nebula": " (nebula)",
        "galaxy": " (galaxy)",
    }

    candidate_queries = [name.strip()]
    if name_hint and name_hint in suffixes:
        candidate_queries.append(f"{name.strip()}{suffixes[name_hint]}")
    else:
        candidate_queries.append(f"{name.strip()} astronomy")

    chosen_title = None
    chosen_sum: Dict[str, Any] = {}
    chosen_wt = ""
    chosen_url = ""

    for q in candidate_queries:
        sr, _ = _http_get_json(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": 5},
            timeout=8,
        )
        titles = [h["title"] for h in (sr or {}).get("query", {}).get("search", [])]
        if not titles:
            titles = [q]

        for t in titles[:3]:
            sum_j, _ = _http_get_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(t)}", timeout=8)
            if not isinstance(sum_j, dict):
                continue
            wt_j, _ = _http_get_json(
                "https://en.wikipedia.org/w/api.php",
                params={"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "titles": t, "format": "json"},
                timeout=8,
            )
            wt_text = ""
            for p in (wt_j or {}).get("query", {}).get("pages", {}).values():
                revs = p.get("revisions", [])
                if revs:
                    wt_text = revs[0].get("slots", {}).get("main", {}).get("*", "")
                    break
            if _is_astronomy_article(sum_j, wt_text):
                chosen_title = sum_j.get("title") or t
                chosen_sum = sum_j
                chosen_wt = wt_text
                chosen_url = sum_j.get("content_urls", {}).get("desktop", {}).get("page") or f"https://en.wikipedia.org/wiki/{quote(chosen_title.replace(' ', '_'))}"
                break
        if chosen_title:
            break

    if not chosen_title:
        return found, sources, urls, detected_type, summary_text

    src = "Wikipedia (Live)"
    summary_text = (chosen_sum.get("extract") or "").strip()
    clean_title = re.sub(r"\s*\((?:planet|dwarf planet|moon|star|asteroid|comet|black hole|nebula|galaxy|pulsar|magnetar)\)$", "", chosen_title, flags=re.I).strip()
    found["name"] = clean_title or chosen_title
    sources["name"] = src
    urls["name"] = chosen_url
    if summary_text:
        found["description"] = summary_text[:450]
        sources["description"] = src
        urls["description"] = chosen_url

    first_sent = summary_text.split(".")[0] if summary_text else ""
    detected_type = _classify_from_wiki(chosen_wt, first_sent)

    # Isolate the primary {{Infobox ...}} template block using brace depth
    infobox_lines: List[str] = []
    infobox_kind = ""
    m_ib = re.search(r"\{\{\s*Infobox\s+([^\n|}]+)", chosen_wt, re.I)
    if m_ib:
        infobox_kind = m_ib.group(1).strip().lower()
        start_idx = m_ib.start()
        depth = 0
        end_idx = len(chosen_wt)
        i = start_idx
        while i < len(chosen_wt) - 1:
            two = chosen_wt[i:i + 2]
            if two == "{{":
                depth += 1
                i += 2
                continue
            if two == "}}":
                depth -= 1
                i += 2
                if depth <= 0:
                    end_idx = i
                    break
                continue
            i += 1
        infobox_lines = chosen_wt[start_idx:end_idx].splitlines()
    else:
        infobox_lines = chosen_wt.splitlines()[:120]

    is_star_box = any(w in infobox_kind for w in ("star", "pulsar", "neutron star", "black hole"))

    # Parse Infobox parameters carefully
    for line in infobox_lines:
        st = line.strip()
        if not st.startswith("|") or "=" not in st:
            continue
        k, v = st.split("=", 1)
        k = k.lstrip("| ").strip().lower()
        val_str = strip_markup(v)
        if not val_str:
            continue
        low_v = val_str.lower()
        try:
            if k in ("mass", "mass_msun", "mass_earth", "mass_jup", "mass_mj") and "mass_kg" not in found:
                num = _parse_number(val_str)
                has_mass_unit = any(u in low_v for u in ("kg", "g", "tonne", "m☉", "m⊙", "m⊕", "solar", "earth", "jupiter", "moon", "sun", "msun", "m_sun", "mjup", "mearth"))
                if k == "mass_msun":
                    found["mass_kg"] = num * SOLAR_MASS_KG
                elif k == "mass_earth":
                    found["mass_kg"] = num * EARTH_MASS_KG
                elif k in ("mass_jup", "mass_mj"):
                    found["mass_kg"] = num * JUPITER_MASS_KG
                elif has_mass_unit:
                    found["mass_kg"] = _convert_mass(num, val_str)
                elif is_star_box:
                    # {{Infobox star}} mass parameter is implicitly in Solar masses
                    found["mass_kg"] = num * SOLAR_MASS_KG
                else:
                    continue
                sources["mass_kg"] = src
                urls["mass_kg"] = chosen_url
            elif k in ("radius", "radius_km", "radius_rsun", "radius_rearth", "radius_rjup", "mean_radius", "equatorial_radius") and "radius_m" not in found:
                num = _parse_number(val_str)
                has_rad_unit = any(u in low_v for u in ("km", "m", "au", "pc", "ly", "r☉", "r⊙", "r⊕", "solar", "earth", "jupiter", "sun", "rsun", "r_sun", "rjup", "rearth"))
                if k == "radius_km":
                    found["radius_m"] = num * 1000.0
                elif k == "radius_rsun":
                    found["radius_m"] = num * SOLAR_RADIUS_M
                elif k == "radius_rearth":
                    found["radius_m"] = num * EARTH_RADIUS_M
                elif k == "radius_rjup":
                    found["radius_m"] = num * JUPITER_RADIUS_M
                elif has_rad_unit:
                    found["radius_m"] = _convert_radius(num, val_str, is_diameter=False)
                elif is_star_box:
                    # {{Infobox star}} radius parameter is implicitly in Solar radii
                    found["radius_m"] = num * SOLAR_RADIUS_M
                else:
                    continue
                sources["radius_m"] = src
                urls["radius_m"] = chosen_url
            elif k in ("dimensions", "mean_diameter", "diameter", "diameter_km") and "radius_m" not in found:
                num = _parse_number(val_str)
                if k == "diameter_km":
                    found["radius_m"] = (num * 1000.0) / 2.0
                elif any(u in low_v for u in ("km", "m", "au", "pc", "ly", "r☉", "solar", "earth", "jupiter")):
                    found["radius_m"] = _convert_radius(num, val_str, is_diameter=True)
                else:
                    continue
                sources["radius_m"] = src
                urls["radius_m"] = chosen_url
            elif k in ("temperature", "temp", "surface_temp", "mean_temp", "equilibrium_temp", "teff") and "surface_temp_k" not in found:
                if any(w in low_v for w in ("center", "core", "interior")):
                    continue
                num = _parse_number(val_str)
                found["surface_temp_k"] = _convert_temp(num, val_str)
                sources["surface_temp_k"] = src
                urls["surface_temp_k"] = chosen_url
            elif k in ("luminosity",) and "luminosity_w" not in found:
                num = _parse_number(val_str)
                if any(u in low_v for u in ("l☉", "l⊙", "lsun", "l_sun", "solar", "erg", "w", "watt")):
                    found["luminosity_w"] = _convert_luminosity_w(num, val_str)
                elif is_star_box:
                    found["luminosity_w"] = num * SOLAR_LUM_W
                else:
                    continue
                sources["luminosity_w"] = src
                urls["luminosity_w"] = chosen_url
            elif k in ("density",) and "density_kg_m3" not in found:
                num = _parse_number(val_str)
                if "g/cm" in low_v or "g cm" in low_v or "g/cc" in low_v or "kg/m" in low_v:
                    found["density_kg_m3"] = _convert_density_kg_m3(num, val_str)
                    sources["density_kg_m3"] = src
                    urls["density_kg_m3"] = chosen_url
            elif k in ("albedo",) and "albedo" not in found:
                num = _parse_number(val_str)
                if 0.0 <= num <= 1.0:
                    found["albedo"] = num
                    sources["albedo"] = src
                    urls["albedo"] = chosen_url
            elif k in ("rotation", "rot_period", "spin_period", "period") and "rotation_period_hours" not in found:
                if k != "period" or detected_type in ("pulsar", "magnetar"):
                    if any(u in low_v for u in ("ms", "s", "sec", "min", "h", "hr", "d", "day")):
                        num = _parse_number(val_str)
                        found["rotation_period_hours"] = _convert_time_hours(num, val_str)
                        sources["rotation_period_hours"] = src
                        urls["rotation_period_hours"] = chosen_url
            elif k in ("orbital_period", "period") and detected_type not in ("pulsar", "magnetar") and "orbital_period_days" not in found:
                if any(u in low_v for u in ("d", "day", "yr", "year", "h", "hr")):
                    num = _parse_number(val_str)
                    found["orbital_period_days"] = _convert_time_days(num, val_str)
                    sources["orbital_period_days"] = src
                    urls["orbital_period_days"] = chosen_url
            elif k in ("semimajor", "semi_major_axis", "semi-major_axis"):
                if "semi_major_axis_m" not in found and any(u in low_v for u in ("au", "km", "m", "ly", "pc")):
                    num = _parse_number(val_str)
                    found["semi_major_axis_m"] = _convert_radius(num, val_str)
                    sources["semi_major_axis_m"] = src
                    urls["semi_major_axis_m"] = chosen_url
            elif k in ("eccentricity",) and "eccentricity" not in found:
                num = _parse_number(val_str)
                if 0.0 <= num < 10.0:
                    found["eccentricity"] = num
                    sources["eccentricity"] = src
                    urls["eccentricity"] = chosen_url
            elif k in ("inclination",) and "inclination_deg" not in found:
                num = _parse_number(val_str)
                if -180.0 <= num <= 180.0:
                    found["inclination_deg"] = num
                    sources["inclination_deg"] = src
                    urls["inclination_deg"] = chosen_url
            elif k in ("axial_tilt", "obliquity") and "obliquity_deg" not in found:
                num = _parse_number(val_str)
                if -180.0 <= num <= 180.0:
                    found["obliquity_deg"] = num
                    sources["obliquity_deg"] = src
                    urls["obliquity_deg"] = chosen_url
            elif k in ("magnetic_field", "bfield") and "magnetic_field_gauss" not in found:
                num = _parse_number(val_str)
                if any(u in low_v for u in ("g", "gauss", "t", "tesla")):
                    found["magnetic_field_gauss"] = _convert_magnetic_gauss(num, val_str)
                    sources["magnetic_field_gauss"] = src
                    urls["magnetic_field_gauss"] = chosen_url
            elif k in ("age",) and "age_years" not in found:
                if any(u in low_v for u in ("yr", "year", "gyr", "myr", "kyr", "billion", "million", "thousand")):
                    num = _parse_number(val_str)
                    found["age_years"] = _convert_age_years(num, val_str)
                    sources["age_years"] = src
                    urls["age_years"] = chosen_url
        except ValueError:
            continue

    return found, sources, urls, detected_type, summary_text


# ---------------------------------------------------------------------------
# Offline Fallback Catalog (NEVER labeled Verified — used ONLY on API failure)
# ---------------------------------------------------------------------------

OFFLINE_CATALOG: Dict[str, Tuple[str, Dict[str, Any]]] = {
    "sagittarius a*": ("blackhole", {
        "name": "Sagittarius A*",
        "description": "Supermassive black hole at the Galactic Center of the Milky Way (~4.297 million Solar masses).",
        "mass_kg": 4.297e6 * SOLAR_MASS_KG,
        "surface_temp_k": 0.0,
        "age_years": 1.3e10,
    }),
    "m87*": ("blackhole", {
        "name": "M87*",
        "description": "Supermassive black hole at the core of galaxy Messier 87 (~6.5 billion Solar masses).",
        "mass_kg": 6.5e9 * SOLAR_MASS_KG,
        "surface_temp_k": 0.0,
        "age_years": 1.3e10,
    }),
    "ton 618": ("blackhole", {
        "name": "TON 618",
        "description": "Ultramassive black hole powering a hyperluminous quasar (~66 billion Solar masses).",
        "mass_kg": 6.6e10 * SOLAR_MASS_KG,
        "surface_temp_k": 0.0,
    }),
    "cygnus x-1": ("blackhole", {
        "name": "Cygnus X-1",
        "description": "Galactic X-ray binary and stellar-mass black hole (~21.2 Solar masses).",
        "mass_kg": 21.2 * SOLAR_MASS_KG,
        "surface_temp_k": 0.0,
    }),
    "crab pulsar": ("pulsar", {
        "name": "Crab Pulsar",
        "description": "Young neutron star in the Crab Nebula (M1) spinning ~30.2 times per second.",
        "mass_kg": 1.4 * SOLAR_MASS_KG,
        "radius_m": 10500.0,
        "surface_temp_k": 1.6e6,
        "rotation_period_hours": 0.033 / 3600.0,
        "magnetic_field_gauss": 3.8e12,
        "mag_pole_angle_deg": 15.0,
        "age_years": 972.0,
        "particle_jets": True,
    }),
    "sgr 1806-20": ("magnetar", {
        "name": "SGR 1806-20",
        "description": "Soft gamma repeater magnetar with extreme ~10^15 G magnetic field.",
        "mass_kg": 1.6 * SOLAR_MASS_KG,
        "radius_m": 11000.0,
        "surface_temp_k": 1.5e6,
        "rotation_period_hours": 7.56 / 3600.0,
        "magnetic_field_gauss": 1.0e15,
        "mag_pole_angle_deg": 20.0,
        "age_years": 1.0e4,
        "particle_jets": True,
    }),
    "sirius b": ("white_dwarf", {
        "name": "Sirius B",
        "description": "Dense carbon-oxygen white dwarf companion to Sirius A.",
        "mass_kg": 1.018 * SOLAR_MASS_KG,
        "radius_m": 5.84e6,
        "surface_temp_k": 25200.0,
        "luminosity_w": 0.056 * SOLAR_LUM_W,
        "age_years": 2.28e8,
    }),
    "betelgeuse": ("star", {
        "name": "Betelgeuse",
        "description": "Red supergiant star in the constellation Orion.",
        "mass_kg": 16.5 * SOLAR_MASS_KG,
        "radius_m": 764.0 * SOLAR_RADIUS_M,
        "surface_temp_k": 3600.0,
        "luminosity_w": 126000.0 * SOLAR_LUM_W,
        "age_years": 8.5e6,
    }),
    "sun": ("star", {
        "name": "Sun",
        "description": "G2V main-sequence star at the center of the Solar System.",
        "mass_kg": SOLAR_MASS_KG,
        "radius_m": SOLAR_RADIUS_M,
        "surface_temp_k": 5778.0,
        "luminosity_w": SOLAR_LUM_W,
        "rotation_period_hours": 609.12,
        "age_years": 4.6e9,
    }),
    "earth": ("planet", {
        "name": "Earth",
        "description": "Third planet from the Sun and largest terrestrial planet in the Solar System.",
        "mass_kg": EARTH_MASS_KG,
        "radius_m": EARTH_RADIUS_M,
        "surface_temp_k": 288.0,
        "albedo": 0.306,
        "atmosphere_mass_kg": 5.148e18,
        "magnetic_field_gauss": 0.319,
        "obliquity_deg": 23.44,
        "rotation_period_hours": 23.9345,
        "host_mass_kg": SOLAR_MASS_KG,
        "semi_major_axis_m": AU_M,
        "orbital_period_days": 365.256,
        "eccentricity": 0.0167,
        "comp_iron_pct": 32.0,
        "comp_silicate_pct": 67.5,
        "comp_water_pct": 0.02,
        "comp_nitrogen_pct": 0.38,
        "comp_oxygen_pct": 0.10,
        "age_years": 4.54e9,
    }),
    "mars": ("planet", {
        "name": "Mars",
        "description": "Fourth planet from the Sun, a cold desert terrestrial world with a thin CO2 atmosphere.",
        "mass_kg": 6.4171e23,
        "radius_m": 3.3895e6,
        "surface_temp_k": 210.0,
        "albedo": 0.25,
        "atmosphere_mass_kg": 2.5e16,
        "mean_molecular_weight": 43.34,
        "degrees_of_freedom": 7,
        "obliquity_deg": 25.19,
        "rotation_period_hours": 24.6229,
        "host_mass_kg": SOLAR_MASS_KG,
        "semi_major_axis_m": 1.52368 * AU_M,
        "orbital_period_days": 686.98,
        "eccentricity": 0.0934,
        "inclination_deg": 1.85,
        "comp_iron_pct": 21.0,
        "comp_silicate_pct": 78.5,
        "comp_water_pct": 0.5,
        "age_years": 4.6e9,
    }),
    "uranus": ("ice_giant", {
        "name": "Uranus",
        "description": "Seventh planet from the Sun, an ice giant with extreme 97.8° axial tilt.",
        "mass_kg": 8.6810e25, "radius_m": 2.5362e7, "surface_temp_k": 76.0, "albedo": 0.30,
        "magnetic_field_gauss": 0.23, "mag_pole_angle_deg": 58.6, "obliquity_deg": 97.77,
        "rotation_period_hours": -17.24, "host_mass_kg": SOLAR_MASS_KG,
        "semi_major_axis_m": 19.19126 * AU_M, "orbital_period_days": 30688.5, "eccentricity": 0.0472,
        "inclination_deg": 0.77, "age_years": 4.5e9,
    }),
    "neptune": ("ice_giant", {
        "name": "Neptune",
        "description": "Eighth and farthest known planet from the Sun, a dynamic ice giant.",
        "mass_kg": 1.02413e26, "radius_m": 2.4622e7, "surface_temp_k": 72.0, "albedo": 0.29,
        "magnetic_field_gauss": 0.14, "mag_pole_angle_deg": 47.0, "obliquity_deg": 28.32,
        "rotation_period_hours": 16.11, "host_mass_kg": SOLAR_MASS_KG,
        "semi_major_axis_m": 30.07 * AU_M, "orbital_period_days": 60195.0, "eccentricity": 0.0086,
        "inclination_deg": 1.77, "age_years": 4.5e9,
    }),
    "pluto": ("dwarf_planet", {
        "name": "Pluto",
        "description": "Largest known dwarf planet in the Kuiper belt.",
        "mass_kg": 1.303e22, "radius_m": 1.1883e6, "surface_temp_k": 44.0, "albedo": 0.52,
        "obliquity_deg": 122.53, "rotation_period_hours": -153.29, "host_mass_kg": SOLAR_MASS_KG,
        "semi_major_axis_m": 39.48 * AU_M, "orbital_period_days": 90560.0, "eccentricity": 0.2488,
        "inclination_deg": 17.16, "age_years": 4.5e9,
    }),
    "venus": ("planet", {
        "name": "Venus",
        "description": "Second planet from the Sun with dense CO2 runaway greenhouse atmosphere.",
        "mass_kg": 4.8675e24, "radius_m": 6.0518e6, "surface_temp_k": 737.0, "albedo": 0.77,
        "atmosphere_mass_kg": 4.8e20, "mean_molecular_weight": 43.45, "degrees_of_freedom": 7,
        "obliquity_deg": 177.36, "rotation_period_hours": -5832.5, "host_mass_kg": SOLAR_MASS_KG,
        "semi_major_axis_m": 0.72333 * AU_M, "orbital_period_days": 224.701, "eccentricity": 0.0067,
        "inclination_deg": 3.39, "age_years": 4.5e9,
    }),
    "mercury": ("planet", {
        "name": "Mercury",
        "description": "Smallest and innermost planet of the Solar System.",
        "mass_kg": 3.3011e23, "radius_m": 2.4397e6, "surface_temp_k": 440.0, "albedo": 0.088,
        "atmosphere_mass_kg": 1000.0, "rotation_period_hours": 1407.6, "host_mass_kg": SOLAR_MASS_KG,
        "semi_major_axis_m": 0.3871 * AU_M, "orbital_period_days": 87.969, "eccentricity": 0.2056,
        "inclination_deg": 7.0, "age_years": 4.5e9,
    }),
    "saturn": ("gas_giant", {
        "name": "Saturn",
        "description": "Sixth planet from the Sun, famous for its extensive icy ring system.",
        "mass_kg": 5.6834e26, "radius_m": 5.8232e7, "surface_temp_k": 95.0, "albedo": 0.342,
        "magnetic_field_gauss": 0.21, "obliquity_deg": 26.73, "rotation_period_hours": 10.656,
        "host_mass_kg": SOLAR_MASS_KG, "semi_major_axis_m": 9.5826 * AU_M, "orbital_period_days": 10759.22,
        "eccentricity": 0.0565, "inclination_deg": 2.485, "age_years": 4.5e9,
    }),
    "moon": ("moon", {
        "name": "Moon",
        "description": "Earth's only natural satellite.",
        "mass_kg": MOON_MASS_KG,
        "radius_m": 1737400.0,
        "surface_temp_k": 220.0,
        "albedo": 0.12,
        "rotation_period_hours": 655.72,
        "host_mass_kg": EARTH_MASS_KG,
        "orbital_period_days": 27.321,
        "semi_major_axis_m": 3.844e8,
        "eccentricity": 0.0549,
        "inclination_deg": 5.145,
        "tidally_locked": True,
        "age_years": 4.51e9,
    }),
}


def _detect_type_from_name(name: str) -> Optional[str]:
    low = (name or "").lower()
    if any(k in low for k in ("black hole", "blackhole", "sagittarius a", "ton 618", "m87*", "cygnus x-1")):
        return "blackhole"
    if any(k in low for k in ("magnetar", "sgr ", "sgr-", "4u 0142", "xte j1810", "1e 1048", "1e 2259")):
        return "magnetar"
    if any(k in low for k in ("pulsar", "neutron star", "psr ")):
        return "pulsar"
    if "white dwarf" in low or "sirius b" in low:
        return "white_dwarf"
    if "brown dwarf" in low:
        return "brown_dwarf"
    if "red dwarf" in low or "proxima" in low or "trappist-1" in low or "barnard's star" in low:
        return "red_dwarf"
    if "nebula" in low:
        return "nebula"
    if "galaxy" in low or "andromeda" in low or "milky way" in low:
        return "galaxy"
    if "ocean planet" in low or "water world" in low:
        return "ocean_planet"
    if "lava planet" in low or "lava world" in low:
        return "lava_planet"
    if "ice giant" in low or any(k in low for k in ("uranus", "neptune")):
        return "ice_giant"
    if "dwarf planet" in low or any(k in low for k in ("pluto", "eris", "haumea", "makemake", "ceres")):
        return "dwarf_planet"
    if "comet" in low or "halley" in low:
        return "comet"
    if any(k in low for k in ("moon", "phobos", "deimos", "europa", "titan", "ganymede", "enceladus", "triton", "charon", "io", "callisto")):
        return "moon"
    if any(k in low for k in ("asteroid", "vesta", "pallas", "bennu", "apophis")):
        return "sso"
    if any(k in low for k in ("gas giant", "jupiter", "saturn")):
        return "gas_giant"
    if any(k in low for k in ("star", "sun", "betelgeuse", "sirius", "rigel", "vega")):
        return "star"
    if any(k in low for k in ("spacecraft", "telescope", "voyager", "hubble", "jwst", "cassini")):
        return "hso"
    return None


def research_object(
    name: str,
    preferred_type: Optional[str] = None,
    user_locked: Optional[Dict[str, Tuple[Any, str]]] = None,
) -> Dict[str, Any]:
    """Always perform LIVE internet research first. Fall back cleanly offline if APIs fail."""
    merged: Dict[str, Any] = {"name": name.strip()}
    sources: Dict[str, str] = {"name": "User Input"}
    urls: Dict[str, str] = {}
    trust_overrides: Dict[str, str] = {"name": "user"}
    detected_types: List[str] = []
    live_hit = False
    summary = ""

    name_hint = _detect_type_from_name(name)
    if name_hint:
        detected_types.append(name_hint)

    skip_exo = {"blackhole", "pulsar", "magnetar", "white_dwarf", "brown_dwarf", "red_dwarf", "moon", "star", "comet", "sso", "dwarf_planet", "nebula", "galaxy", "hso"}
    if name_hint not in skip_exo:
        nasa_p, nasa_s, nasa_u, nasa_t, _ = _query_nasa_exoplanet(name)
        if nasa_p:
            live_hit = True
            for k, v in nasa_p.items():
                merged[k] = v
                sources[k] = nasa_s[k]
                urls[k] = nasa_u.get(k, "")
                trust_overrides[k] = "verified"
            if nasa_t:
                detected_types.insert(0, nasa_t)

    skip_jpl = {"blackhole", "pulsar", "magnetar", "white_dwarf", "brown_dwarf", "red_dwarf", "star", "nebula", "galaxy", "hso"}
    if name_hint not in skip_jpl and "semi_major_axis_m" not in merged:
        jpl_p, jpl_s, jpl_u, jpl_t = _query_jpl_sbdb(name)
        if jpl_p:
            live_hit = True
            for k, v in jpl_p.items():
                if k not in merged or k == "name":
                    merged[k] = v
                    sources[k] = jpl_s[k]
                    urls[k] = jpl_u.get(k, "")
                    trust_overrides[k] = "verified"
            if jpl_t and name_hint != "dwarf_planet":
                detected_types.append(jpl_t)

    wiki_p, wiki_s, wiki_u, wiki_t, wiki_sum = _query_wikipedia(name, name_hint=name_hint)
    if wiki_p:
        live_hit = True
        summary = wiki_sum
        for k, v in wiki_p.items():
            if k not in merged or k == "name":
                merged[k] = v
                sources[k] = wiki_s[k]
                urls[k] = wiki_u.get(k, "")
                trust_overrides[k] = "verified"
        if wiki_t:
            detected_types.insert(0, wiki_t)

    key_norm = name.strip().lower()
    fetch_mode = "live" if live_hit else "offline"
    if key_norm in OFFLINE_CATALOG:
        ktype, kdata = OFFLINE_CATALOG[key_norm]
        if ktype and not detected_types:
            detected_types.append(ktype)
        elif ktype and detected_types[0] == "planet" and ktype != "planet":
            detected_types.insert(0, ktype)
        fallback_tag = "Offline Reference (No Live Data)" if not live_hit else "Offline Supplement (Assumed)"
        for k, v in kdata.items():
            if k not in merged:
                merged[k] = v
                sources[k] = fallback_tag
                trust_overrides[k] = "assumed"
                if k == "description" and not summary:
                    summary = str(v)

    obj_type = preferred_type or (detected_types[0] if detected_types else "planet")

    if user_locked:
        for uk, (uval, usrc) in user_locked.items():
            merged[uk] = uval
            sources[uk] = usrc
            trust_overrides[uk] = "user"

    result = fill_and_estimate(
        merged, sources, obj_type,
        source_urls=urls, trust_overrides=trust_overrides, fetch_mode=fetch_mode,
    )
    result["summary"] = summary or result["params"].get("description") or f"Researched parameters for {result['params']['name']}."
    return result


def research_from_url(url: str, preferred_type: Optional[str] = None) -> Dict[str, Any]:
    """Fetch any web URL (Wikipedia or astronomical data page) and extract live parameters."""
    u = (url or "").strip()
    m_wiki = re.search(r"wikipedia\.org/wiki/([^#?]+)", u, re.I)
    if m_wiki:
        title = unquote(m_wiki.group(1)).replace("_", " ")
        return research_object(title, preferred_type=preferred_type)

    code, final_url, html_text = _http_get(u, timeout=10)
    if code >= 400:
        raise RuntimeError(f"HTTP {code} fetching {u}")
    title_m = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.S | re.I)
    page_title = re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else "URL Object"
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html_text, flags=re.S | re.I)
    cleaned = re.sub(r"<[^>]+>", "\n", cleaned)
    parsed, _ = parse_raw_text(cleaned)
    sources = {k: "Live Web Page" for k in parsed}
    urls = {k: final_url for k in parsed}
    trusts = {k: "verified" for k in parsed}
    if "name" not in parsed:
        parsed["name"] = page_title.split("-")[0].split("|")[0].strip()[:60]
        sources["name"] = "Live Web Page"
        urls["name"] = final_url
        trusts["name"] = "verified"

    obj_type = preferred_type or _detect_type_from_name(parsed["name"]) or "planet"
    res = fill_and_estimate(parsed, sources, obj_type, source_urls=urls, trust_overrides=trusts, fetch_mode="live")
    res["summary"] = f"Live extracted from {final_url}"
    return res


# ---------------------------------------------------------------------------
# Whole-System Research & Natural Language Multi-Body Simulation Composer
# ---------------------------------------------------------------------------

def _body_entry(body_id: str, parent_id: Optional[str], state: Dict[str, Any], circumbinary_of: Optional[List[str]] = None) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "id": body_id,
        "parent_id": parent_id,
        "object_type": state["object_type"],
        "params": state["params"],
        "meta": state["meta"],
    }
    if circumbinary_of:
        entry["circumbinary_of"] = list(circumbinary_of)
    return entry


def _holman_wiegert_p_crit(a_bin: float, e_bin: float, m1: float, m2: float) -> float:
    """Critical P-type circumbinary stability radius (Holman & Wiegert 1999)."""
    mu = m2 / max(m1 + m2, 1.0)
    if mu > 0.5:
        mu = 1.0 - mu
    e = min(max(e_bin, 0.0), 0.7)
    factor = (1.60 + 5.10 * e - 2.22 * e * e + 4.12 * mu - 4.27 * e * mu - 5.09 * mu * mu + 4.61 * e * e * mu * mu)
    return a_bin * max(factor, 2.2)


def _check_system_stability(bodies: List[Dict[str, Any]]) -> List[str]:
    """Compute orbital stability warnings (mutual Hill sphere, Roche limit, and circumbinary P-type checks)."""
    notes: List[str] = []
    by_id = {b["id"]: b for b in bodies}
    by_parent: Dict[str, List[Dict[str, Any]]] = {}
    circ_kids: List[Dict[str, Any]] = []
    for b in bodies:
        cb = b.get("circumbinary_of")
        if cb and len(cb) == 2 and all(cid in by_id for cid in cb):
            circ_kids.append(b)
            continue
        pid = b.get("parent_id")
        if pid and pid in by_id:
            by_parent.setdefault(pid, []).append(b)

    for pid, kids in by_parent.items():
        parent = by_id[pid]
        mp = max(float(parent["params"].get("mass_kg") or 1.0), 1.0)
        rp = max(float(parent["params"].get("radius_m") or 1.0), 1.0)
        rho_p = max(float(parent["params"].get("density_kg_m3") or 1400.0), 1.0)
        kids_sorted = sorted(kids, key=lambda x: float(x["params"].get("semi_major_axis_m") or 0.0))
        for i, kb in enumerate(kids_sorted):
            kp = kb["params"]
            a = float(kp.get("semi_major_axis_m") or 0.0)
            e = float(kp.get("eccentricity") or 0.0)
            m = max(float(kp.get("mass_kg") or 1.0), 1.0)
            rho_m = max(float(kp.get("density_kg_m3") or 3000.0), 1.0)
            q = a * (1.0 - e)
            roche = 2.44 * rp * ((rho_p / rho_m) ** (1.0 / 3.0))
            if a > 0 and q < rp * 1.05:
                notes.append(f"{kp['name']}: pericenter ({q:.2e} m) collides inside {parent['params']['name']}!")
            elif a > 0 and kb["object_type"] in ("planet", "ocean_planet", "lava_planet", "dwarf_planet", "moon", "sso", "comet") and q < roche:
                notes.append(f"{kp['name']}: pericenter inside fluid Roche limit ({roche:.2e} m) of {parent['params']['name']} — tidal disruption likely.")
            if i > 0:
                prev = kids_sorted[i - 1]["params"]
                a1 = float(prev.get("semi_major_axis_m") or 0.0)
                m1 = max(float(prev.get("mass_kg") or 1.0), 1.0)
                if a1 > 0 and a > a1:
                    rh_mut = ((m1 + m) / (3.0 * mp)) ** (1.0 / 3.0) * 0.5 * (a1 + a)
                    sep = (a - a1) / max(rh_mut, 1.0)
                    if sep < 10.0:
                        notes.append(f"Tight spacing between {prev['name']} and {kp['name']}: {sep:.1f} mutual Hill radii (<10 may be unstable).")

    if circ_kids:
        circ_sorted = sorted(circ_kids, key=lambda x: float(x["params"].get("semi_major_axis_m") or 0.0))
        for i, kb in enumerate(circ_sorted):
            c1, c2 = by_id[kb["circumbinary_of"][0]], by_id[kb["circumbinary_of"][1]]
            m1 = max(float(c1["params"].get("mass_kg") or 1.0), 1.0)
            m2 = max(float(c2["params"].get("mass_kg") or 1.0), 1.0)
            a_bin = max(float(c2["params"].get("semi_major_axis_m") or c1["params"].get("semi_major_axis_m") or 0.0), 1.0)
            e_bin = float(c2["params"].get("eccentricity") or 0.0)
            a_crit = _holman_wiegert_p_crit(a_bin, e_bin, m1, m2)
            kp = kb["params"]
            a = float(kp.get("semi_major_axis_m") or 0.0)
            e = float(kp.get("eccentricity") or 0.0)
            if a > 0 and a * (1.0 - e) < a_crit:
                notes.append(f"{kp['name']}: orbit inside Holman-Wiegert circumbinary stability limit ({a_crit / AU_M:.2f} AU).")
            if i > 0:
                prev = circ_sorted[i - 1]["params"]
                a1 = float(prev.get("semi_major_axis_m") or 0.0)
                m_prev = max(float(prev.get("mass_kg") or 1.0), 1.0)
                m_cur = max(float(kp.get("mass_kg") or 1.0), 1.0)
                if a1 > 0 and a > a1:
                    rh_mut = ((m_prev + m_cur) / (3.0 * (m1 + m2))) ** (1.0 / 3.0) * 0.5 * (a1 + a)
                    sep = (a - a1) / max(rh_mut, 1.0)
                    if sep < 10.0:
                        notes.append(f"Tight circumbinary spacing between {prev['name']} and {kp['name']}: {sep:.1f} Hill radii.")
    return notes


_GENERIC_ARCHETYPES: List[Tuple[str, str, Dict[str, Any]]] = [
    ("black hole", "blackhole", {"name": "Black Hole (10 M☉)", "description": "10 Solar-mass Schwarzschild black hole.", "mass_kg": 10.0 * SOLAR_MASS_KG, "surface_temp_k": 0.0}),
    ("blackhole", "blackhole", {"name": "Black Hole (10 M☉)", "description": "10 Solar-mass Schwarzschild black hole.", "mass_kg": 10.0 * SOLAR_MASS_KG, "surface_temp_k": 0.0}),
    ("magnetar", "magnetar", {"name": "Magnetar", "description": "Ultra-magnetized neutron star (10^15 G).", "mass_kg": 1.6 * SOLAR_MASS_KG, "radius_m": 11000.0, "surface_temp_k": 1.5e6, "magnetic_field_gauss": 1.0e15, "rotation_period_hours": 5.0 / 3600.0, "particle_jets": True}),
    ("pulsar", "pulsar", {"name": "Pulsar", "description": "Rapidly rotating magnetized neutron star.", "mass_kg": 1.4 * SOLAR_MASS_KG, "radius_m": 10500.0, "surface_temp_k": 1.0e6, "magnetic_field_gauss": 3.0e12, "rotation_period_hours": 0.033 / 3600.0, "particle_jets": True}),
    ("neutron star", "pulsar", {"name": "Neutron Star", "description": "Degenerate neutron star remnant.", "mass_kg": 1.4 * SOLAR_MASS_KG, "radius_m": 10500.0, "surface_temp_k": 1.0e6, "magnetic_field_gauss": 3.0e12, "rotation_period_hours": 0.05 / 3600.0, "particle_jets": True}),
    ("white dwarf", "white_dwarf", {"name": "White Dwarf", "description": "Electron-degenerate stellar remnant.", "mass_kg": 0.65 * SOLAR_MASS_KG, "radius_m": 7.5e6, "surface_temp_k": 22000.0}),
    ("red dwarf", "red_dwarf", {"name": "Red Dwarf Star", "description": "Cool M-type main-sequence star.", "mass_kg": 0.20 * SOLAR_MASS_KG, "radius_m": 0.23 * SOLAR_RADIUS_M, "surface_temp_k": 3200.0}),
    ("brown dwarf", "brown_dwarf", {"name": "Brown Dwarf", "description": "Sub-stellar object (~35 Jupiter masses).", "mass_kg": 35.0 * JUPITER_MASS_KG, "radius_m": 0.95 * JUPITER_RADIUS_M, "surface_temp_k": 1100.0}),
    ("ice giant", "ice_giant", {"name": "Ice Giant", "description": "Sub-Neptunian / Neptune-class ice giant.", "mass_kg": 17.0 * EARTH_MASS_KG, "radius_m": 2.46e7, "surface_temp_k": 75.0}),
    ("gas giant", "gas_giant", {"name": "Gas Giant", "description": "Jovian hydrogen-helium gas giant.", "mass_kg": JUPITER_MASS_KG, "radius_m": JUPITER_RADIUS_M, "surface_temp_k": 140.0}),
    ("ocean planet", "ocean_planet", {"name": "Ocean World", "description": "Deep global liquid-water planet.", "mass_kg": 2.0 * EARTH_MASS_KG, "radius_m": 1.35 * EARTH_RADIUS_M, "surface_temp_k": 290.0}),
    ("lava planet", "lava_planet", {"name": "Lava Planet", "description": "Tidally heated magma planet.", "mass_kg": 1.6 * EARTH_MASS_KG, "radius_m": 1.15 * EARTH_RADIUS_M, "surface_temp_k": 1800.0}),
    ("dwarf planet", "dwarf_planet", {"name": "Dwarf Planet", "description": "Icy Kuiper-belt dwarf planet.", "mass_kg": 1.3e22, "radius_m": 1.19e6, "surface_temp_k": 45.0}),
    ("star", "star", {"name": "G-Type Star", "description": "Solar-mass main-sequence star.", "mass_kg": SOLAR_MASS_KG, "radius_m": SOLAR_RADIUS_M, "surface_temp_k": 5778.0}),
    ("planet", "planet", {"name": "Rocky Planet", "description": "Earth-like rocky terrestrial planet.", "mass_kg": EARTH_MASS_KG, "radius_m": EARTH_RADIUS_M, "surface_temp_k": 288.0}),
    ("moon", "moon", {"name": "Moon", "description": "Natural rocky satellite.", "mass_kg": MOON_MASS_KG, "radius_m": 1.7374e6, "surface_temp_k": 220.0}),
]


def _resolve_entity_for_system(phrase: str, custom_name: Optional[str] = None) -> Dict[str, Any]:
    """Resolve either a generic astronomical archetype ('a black hole', 'a red dwarf') OR a real named body ('Earth', 'Mars', 'Sirius')."""
    raw = re.sub(r"^(?:a|an|the|ek|one)\s+", "", (phrase or "").strip(), flags=re.I).strip(" ,.-?!")
    low = raw.lower()
    # Explicit generic archetype match ONLY when phrase has no distinct proper name
    for kw, otype, data in _GENERIC_ARCHETYPES:
        if low in (kw, f"{kw}s", f"{kw} planet", f"{kw} star"):
            p = dict(data)
            if custom_name:
                p["name"] = custom_name
            srcs = {k: "System Archetype (Assumed)" for k in p}
            trusts = {k: "assumed" for k in p}
            st = fill_and_estimate(p, srcs, otype, trust_overrides=trusts, fetch_mode="default")
            return st
    st = research_object(raw)
    if custom_name:
        st["params"]["name"] = custom_name
    return st


def _safe_binary_separation_m(st1: Dict[str, Any], st2: Dict[str, Any]) -> float:
    p1, p2 = st1["params"], st2["params"]
    r1 = max(float(p1.get("radius_m") or 1.0), 1.0)
    r2 = max(float(p2.get("radius_m") or 1.0), 1.0)
    d1 = max(float(p1.get("density_kg_m3") or 3000.0), 100.0)
    d2 = max(float(p2.get("density_kg_m3") or 3000.0), 100.0)
    roche12 = 2.44 * r1 * ((d1 / d2) ** (1.0 / 3.0))
    roche21 = 2.44 * r2 * ((d2 / d1) ** (1.0 / 3.0))
    t1, t2 = st1["object_type"], st2["object_type"]
    min_phys = max(4.5 * roche12, 4.5 * roche21, 5.0 * (r1 + r2))
    if t1 in ("star", "red_dwarf", "white_dwarf", "pulsar", "magnetar", "blackhole") or t2 in ("star", "red_dwarf", "white_dwarf", "pulsar", "magnetar", "blackhole"):
        return max(min_phys, 0.35 * AU_M)
    if t1 in ("gas_giant", "ice_giant") or t2 in ("gas_giant", "ice_giant"):
        return max(min_phys, 2.5e9)
    return max(min_phys, 3.844e8)


def _safe_orbit_radius_m(sat_state: Dict[str, Any], host_state: Dict[str, Any]) -> float:
    hp, sp = host_state["params"], sat_state["params"]
    ht, st = host_state["object_type"], sat_state["object_type"]
    rp = max(float(hp.get("radius_m") or 1.0), 1.0)
    dp = max(float(hp.get("density_kg_m3") or 3000.0), 100.0)
    dm = max(float(sp.get("density_kg_m3") or 3000.0), 100.0)
    roche = 2.44 * rp * ((dp / dm) ** (1.0 / 3.0))
    min_clear = max(roche * 3.5, rp * 6.0)
    if ht in ("blackhole",):
        return max(min_clear, 1.0 * AU_M)
    if ht in ("star", "red_dwarf", "white_dwarf", "pulsar", "magnetar"):
        lum = max(float(hp.get("luminosity_w") or SOLAR_LUM_W), 1e20)
        hz = math.sqrt(lum / SOLAR_LUM_W) * AU_M
        return max(min_clear, min(max(hz, 0.08 * AU_M), 8.0 * AU_M))
    if ht in ("gas_giant", "ice_giant"):
        return max(min_clear, 6.7e8)
    # Planet/dwarf host + moon
    return max(min_clear, min(max(rp * 30.0, 2.0e7), 3.844e8) if st == "moon" else max(min_clear, 3.844e8))


def _clear_host_to_root(st: Dict[str, Any]) -> Dict[str, Any]:
    p = dict(st["params"])
    m = dict(st["meta"])
    srcs = {k: (m.get(k) or {}).get("source") or "Researched" for k in p}
    urls = {k: (m.get(k) or {}).get("source_url") or "" for k in p if (m.get(k) or {}).get("source_url")}
    trusts = {k: (m.get(k) or {}).get("trust") or "assumed" for k in p}
    for ok in ("host_mass_kg", "semi_major_axis_m", "orbital_period_days", "eccentricity", "inclination_deg", "arg_pericenter_deg", "long_asc_node_deg", "true_anomaly_deg", "mean_anomaly_deg", "orbital_velocity_m_s", "pos_x_m", "pos_y_m", "pos_z_m", "vel_x_m_s", "vel_y_m_s", "vel_z_m_s"):
        p[ok] = 0.0
        srcs[ok] = "System Root (Barycentric Origin)"
        trusts[ok] = "calculated"
    out = fill_and_estimate(p, srcs, st["object_type"], source_urls=urls, trust_overrides=trusts, fetch_mode=st.get("fetch_mode") or "live")
    out["summary"] = st.get("summary") or out.get("summary", "")
    return out


def _place_satellite_state(sat_state: Dict[str, Any], host_mass_kg: float, a_m: float, true_anom_deg: float = 0.0, ecc: float = 0.015, inc: float = 0.5) -> Dict[str, Any]:
    p = dict(sat_state["params"])
    m = dict(sat_state["meta"])
    srcs = {k: (m.get(k) or {}).get("source") or "System Placement" for k in p}
    urls = {k: (m.get(k) or {}).get("source_url") or "" for k in p if (m.get(k) or {}).get("source_url")}
    trusts = {k: (m.get(k) or {}).get("trust") or "assumed" for k in p}
    for vk in ("pos_x_m", "pos_y_m", "pos_z_m", "vel_x_m_s", "vel_y_m_s", "vel_z_m_s", "orbital_period_days", "orbital_velocity_m_s", "mean_anomaly_deg"):
        p.pop(vk, None)
    p["host_mass_kg"] = host_mass_kg
    p["semi_major_axis_m"] = a_m
    p["eccentricity"] = ecc
    p["inclination_deg"] = inc
    p["true_anomaly_deg"] = true_anom_deg
    srcs["host_mass_kg"] = "System Parent Mass"
    srcs["semi_major_axis_m"] = "System Orbit Placement"
    srcs["orbital_period_days"] = "Calculated (Kepler 3rd Law)"
    trusts["host_mass_kg"] = "calculated"
    trusts["semi_major_axis_m"] = "user"
    trusts["orbital_period_days"] = "assumed"
    trusts["eccentricity"] = "assumed"
    trusts["inclination_deg"] = "assumed"
    trusts["true_anomaly_deg"] = "assumed"
    return fill_and_estimate(p, srcs, sat_state["object_type"], source_urls=urls, trust_overrides=trusts, fetch_mode=sat_state.get("fetch_mode") or "live")


def parse_and_build_system_request(query: str) -> Optional[Dict[str, Any]]:
    """Parse English & Hinglish natural-language orbit/binary/multi-body requests into stable N-body systems."""
    raw = (query or "").strip()
    if not raw:
        return None
    # Strip polite filler words around core request without erasing host/satellite names
    clean = re.sub(r"\b(?:please|pls|hey|hi|can\s+you|could\s+you|make|create|build|generate|simulate|simulation|banao|bana\s*do|banado|banake|bana|banana|for\s+me)\b", " ", raw, flags=re.I)
    clean = re.sub(r"\bbalack\s*hole\b", "black hole", clean, flags=re.I)
    clean = re.sub(r"\s+", " ", clean).strip(" ,.-?!")
    low = clean.lower()

    # Pattern A: "<host> with <N> planets" or "a binary star with <N> planet(s)"
    m_with = re.match(
        r"^(.+?)\s+(?:with|having|ke\s+saath|and)\s+(?:(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)\s+)?planets?$",
        clean, re.I,
    )
    if m_with:
        host_txt = m_with.group(1).strip()
        n_tok = (m_with.group(2) or "3").lower()
        word_nums = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
        n_planets = int(n_tok) if n_tok.isdigit() else word_nums.get(n_tok, 3)
        n_planets = max(1, min(n_planets, 12))

        # Special case: "Sun with 8 planets" -> real Solar System!
        if re.search(r"\b(?:sun|solar)\b", host_txt, re.I) and n_planets >= 8 and "binary" not in host_txt.lower():
            return research_system("Solar System")

        is_binary_host = "binary" in host_txt.lower()
        if is_binary_host:
            st1 = _resolve_entity_for_system("star", custom_name="Alpha Prime")
            st2 = _resolve_entity_for_system("red dwarf" if "red" in host_txt.lower() else "star", custom_name="Alpha Secondary")
            if "red" not in host_txt.lower():
                st2["params"]["mass_kg"] = 0.72 * SOLAR_MASS_KG
                st2["params"]["radius_m"] = (0.72 ** 0.8) * SOLAR_RADIUS_M
                st2["params"]["surface_temp_k"] = 4600.0
                st2 = fill_and_estimate(st2["params"], {k: m["source"] for k, m in st2["meta"].items()}, "star", fetch_mode="default")
                st2["params"]["name"] = "Alpha Secondary"
            st1 = _clear_host_to_root(st1)
            a_bin = 0.25 * AU_M
            st2 = _place_satellite_state(st2, st1["params"]["mass_kg"], a_bin, true_anom_deg=180.0, ecc=0.05, inc=0.0)
            bodies: List[Dict[str, Any]] = [_body_entry("star_1", None, st1), _body_entry("star_2", "star_1", st2)]
            m_tot = st1["params"]["mass_kg"] + st2["params"]["mass_kg"]
            l_tot = st1["params"].get("luminosity_w", SOLAR_LUM_W) + st2["params"].get("luminosity_w", 0.3 * SOLAR_LUM_W)
            r_eff = max(st1["params"].get("radius_m", SOLAR_RADIUS_M), 1.0)
            t_eff = st1["params"].get("surface_temp_k", 5778.0)
            a_crit = _holman_wiegert_p_crit(a_bin, 0.05, st1["params"]["mass_kg"], st2["params"]["mass_kg"])
            start_a = max(a_crit * 1.45, 1.35 * AU_M)
            host_label = "Binary Star"
        else:
            host_st = _clear_host_to_root(_resolve_entity_for_system(host_txt))
            bodies = [_body_entry("host_1", None, host_st)]
            m_tot = max(host_st["params"]["mass_kg"], 1.0)
            l_tot = max(host_st["params"].get("luminosity_w") or SOLAR_LUM_W, 1e20)
            r_eff = max(host_st["params"].get("radius_m") or 1.0, 1.0)
            t_eff = max(host_st["params"].get("surface_temp_k") or 0.0, 0.0)
            start_a = 0.45 * AU_M if host_st["object_type"] != "red_dwarf" else 0.08 * AU_M
            start_a = max(start_a, r_eff * 12.0)
            host_label = host_st["params"]["name"]

        # Place N stable planets spacing a_k = start_a * (1.72 ** k)
        for i in range(n_planets):
            a_m = start_a * (1.72 ** i)
            if i == n_planets - 1 and n_planets >= 3:
                ptype, m_e, rad_m, alb, water, atm = ("gas_giant", 280.0, JUPITER_RADIUS_M, 0.48, 2.0, 3e20)
            elif i == 1 or (n_planets == 1):
                ptype, m_e, rad_m, alb, water, atm = ("ocean_planet", 1.35, 1.15 * EARTH_RADIUS_M, 0.28, 22.0, 6.2e18)
            else:
                ptype, m_e, rad_m, alb, water, atm = ("planet", 0.9 + 0.35 * i, ((0.9 + 0.35 * i) ** 0.27) * EARTH_RADIUS_M, 0.26, 1.5, 4.5e18)

            if t_eff > 0:
                t_eq = ((l_tot * (1.0 - alb)) / (16.0 * math.pi * SIGMA_SB * (a_m ** 2))) ** 0.25
                t_surf = round(max(t_eq + (22.0 if atm > 1e18 else 0.0), 35.0), 1)
            else:
                t_surf = 50.0  # dark black-hole world heated only internally/tidal

            pname = f"{host_label} {chr(98 + i)}"
            pp = {
                "name": pname,
                "description": f"Planet orbiting at {a_m / AU_M:.2f} AU in the {host_label} system.",
                "mass_kg": m_e * EARTH_MASS_KG,
                "radius_m": rad_m,
                "surface_temp_k": t_surf,
                "albedo": alb,
                "atmosphere_mass_kg": atm,
                "comp_water_pct": water,
                "comp_silicate_pct": max(1.0, 70.0 - water) if ptype != "gas_giant" else 2.0,
                "comp_iron_pct": 28.0 if ptype != "gas_giant" else 1.0,
                "comp_gas_pct": 74.0 if ptype == "gas_giant" else 0.0,
                "comp_helium_pct": 22.0 if ptype == "gas_giant" else 0.0,
                "host_mass_kg": m_tot,
                "semi_major_axis_m": a_m,
                "eccentricity": round(0.015 + 0.008 * i, 3),
                "inclination_deg": round(0.6 * i, 2),
                "true_anomaly_deg": float((i * 83 + 25) % 360),
            }
            p_st = fill_and_estimate(pp, {k: "System Generator (Assumed)" for k in pp}, ptype, trust_overrides={k: "assumed" for k in pp}, fetch_mode="default")
            cb_list = ["star_1", "star_2"] if is_binary_host else None
            pid_link = "star_1" if is_binary_host else "host_1"
            bodies.append(_body_entry(f"planet_{i+1}", pid_link, p_st, circumbinary_of=cb_list))

        return {
            "name": f"{host_label} System",
            "description": f"Stable N-body simulation of {host_label} with {n_planets} orbiting planet(s).",
            "sim_settings": dict(COMMON_SIM_SETTINGS),
            "bodies": bodies,
            "stability_notes": _check_system_stability(bodies),
        }

    # Pattern B: "<A> and <B> orbiting each other" / "<A> aur <B> ek dusre..." / "binary stars" / "binary black hole" / "binary pulsar"
    m_each = re.match(
        r"^(.+?)\s+(?:and|&|aur|with)\s+(.+?)\s+(?:orbiting\s+each\s+other|revolving\s+(?:around\s+)?each\s+other|ek\s+dusre\s+ko\s+orbit.*|binary\s+pair|in\s+(?:a\s+)?binary.*)$",
        clean, re.I,
    )
    if not m_each and re.match(r"^(?:a\s+)?binary\s+(stars?|black\s*holes?|pulsars?|magnetars?|white\s+dwarfs?|planets?)$", low):
        kind_raw = re.sub(r"^(?:a\s+)?binary\s+", "", low).rstrip("s")
        st1 = _clear_host_to_root(_resolve_entity_for_system(kind_raw, custom_name=f"{kind_raw.title()} A"))
        st2 = _resolve_entity_for_system(kind_raw, custom_name=f"{kind_raw.title()} B")
        a_sep = _safe_binary_separation_m(st1, st2)
        st2 = _place_satellite_state(st2, st1["params"]["mass_kg"], a_sep, true_anom_deg=0.0, ecc=0.02, inc=0.0)
        bodies = [_body_entry("body_1", None, st1), _body_entry("body_2", "body_1", st2)]
        return {
            "name": f"Binary {kind_raw.title()} System",
            "description": f"Mutual barycentric binary {kind_raw} simulation.",
            "sim_settings": dict(COMMON_SIM_SETTINGS),
            "bodies": bodies,
            "stability_notes": _check_system_stability(bodies),
        }

    if m_each:
        name_a, name_b = m_each.group(1).strip(), m_each.group(2).strip()
        st_a = _resolve_entity_for_system(name_a)
        st_b = _resolve_entity_for_system(name_b)
        # Put more massive body as primary reference frame, shifted cleanly to mutual barycenter in ubox_builder
        if st_b["params"]["mass_kg"] > st_a["params"]["mass_kg"]:
            st_a, st_b = st_b, st_a
        st_a = _clear_host_to_root(st_a)
        a_sep = _safe_binary_separation_m(st_a, st_b)
        st_b = _place_satellite_state(st_b, st_a["params"]["mass_kg"], a_sep, true_anom_deg=0.0, ecc=0.01, inc=0.0)
        bodies = [_body_entry("body_1", None, st_a), _body_entry("body_2", "body_1", st_b)]
        return {
            "name": f"{st_a['params']['name']} & {st_b['params']['name']} Binary",
            "description": f"Mutual barycentric binary orbit of {st_a['params']['name']} and {st_b['params']['name']}.",
            "sim_settings": dict(COMMON_SIM_SETTINGS),
            "bodies": bodies,
            "stability_notes": _check_system_stability(bodies),
        }

    # Pattern C: "<sat> orbiting <host>" / "<sat> around <host>" / Hinglish "<sat> <host> ke around"
    sat_name, host_name = None, None
    m_orbit = re.match(
        r"^(.+?)\s+(?:orbiting(?:\s+around)?|in\s+orbit\s+around|revolving\s+around|around)\s+(.+)$",
        clean, re.I,
    )
    if m_orbit:
        sat_name, host_name = m_orbit.group(1).strip(), m_orbit.group(2).strip()
    else:
        m_hi = re.match(r"^(.+?)\s+ke\s+(?:around|charo\s*(?:or|taraf)|chakar)\s+(.+)$", clean, re.I)
        if m_hi:
            host_name, sat_name = m_hi.group(1).strip(), m_hi.group(2).strip()
        else:
            m_hi_tail = re.match(r"^(.+?)\s+ke\s+(?:around|charo\s*(?:or|taraf)|chakar).*$", clean, re.I)
            if m_hi_tail:
                prefix = m_hi_tail.group(1).strip()
                # Check if prefix ends with a known multi-word archetype (e.g. 'Earth black hole')
                matched_arch = False
                for kw, _, _ in _GENERIC_ARCHETYPES:
                    m_end = re.match(rf"^(.+?)\s+((?:a\s+|an\s+|ek\s+)?{re.escape(kw)})$", prefix, re.I)
                    if m_end:
                        sat_name, host_name = m_end.group(1).strip(), m_end.group(2).strip()
                        matched_arch = True
                        break
                if not matched_arch:
                    toks = prefix.split()
                    if len(toks) >= 2:
                        sat_name, host_name = toks[0], " ".join(toks[1:])

    if sat_name and host_name:
        host_st = _clear_host_to_root(_resolve_entity_for_system(host_name))
        sat_st = _resolve_entity_for_system(sat_name)
        a_orb = _safe_orbit_radius_m(sat_st, host_st)
        sat_st = _place_satellite_state(sat_st, host_st["params"]["mass_kg"], a_orb, true_anom_deg=0.0, ecc=0.0167, inc=0.0)
        bodies = [_body_entry("host_1", None, host_st), _body_entry("sat_1", "host_1", sat_st)]
        return {
            "name": f"{sat_st['params']['name']} Orbiting {host_st['params']['name']}",
            "description": f"N-body simulation of {sat_st['params']['name']} orbiting {host_st['params']['name']} at {a_orb / AU_M:.4g} AU.",
            "sim_settings": dict(COMMON_SIM_SETTINGS),
            "bodies": bodies,
            "stability_notes": _check_system_stability(bodies),
        }

    return None


def research_system(query: str) -> Dict[str, Any]:
    """Research a real multi-body astronomical system OR build natural-language orbit/binary simulation."""
    q = (query or "").strip()
    low = q.lower()

    # 0. Try natural-language orbit / binary / multi-body request first (fixes Problem 1!)
    nl_sys = parse_and_build_system_request(q)
    if nl_sys is not None:
        return nl_sys

    # 1. Try NASA Exoplanet Archive host star lookup
    clean_host = re.sub(r"\b(?:system|planetary\s+system|planets)\b", "", q, flags=re.I).strip()
    rows, used_url = _query_nasa_exoplanet_host(clean_host)
    if rows:
        r0 = rows[0]
        hostname = r0.get("hostname") or clean_host
        st_mass = float(r0["st_mass"]) * SOLAR_MASS_KG if r0.get("st_mass") else SOLAR_MASS_KG
        st_rad = float(r0["st_rad"]) * SOLAR_RADIUS_M if r0.get("st_rad") else SOLAR_RADIUS_M
        st_teff = float(r0["st_teff"]) if r0.get("st_teff") else 5778.0
        st_lum = (10.0 ** float(r0["st_lum"])) * SOLAR_LUM_W if r0.get("st_lum") is not None else 4 * math.pi * st_rad**2 * SIGMA_SB * st_teff**4

        star_state = research_object(hostname, preferred_type="star", user_locked=None)
        sp_p = dict(star_state["params"])
        sp_s = {k: m["source"] for k, m in star_state["meta"].items() if m["trust"] != "assumed"}
        sp_u = {k: m["source_url"] for k, m in star_state["meta"].items() if m.get("source_url")}
        sp_t = {k: m["trust"] for k, m in star_state["meta"].items() if m["trust"] != "assumed"}
        for k, val in (("name", hostname), ("mass_kg", st_mass), ("radius_m", st_rad), ("surface_temp_k", st_teff), ("luminosity_w", st_lum)):
            if k not in sp_s and val:
                sp_p[k] = val
                sp_s[k] = "NASA Exoplanet Archive (Live)"
                sp_u[k] = used_url
                sp_t[k] = "verified"
        star_state = fill_and_estimate(sp_p, sp_s, star_state["object_type"], source_urls=sp_u, trust_overrides=sp_t, fetch_mode="live")
        bodies = [_body_entry("star_1", None, star_state)]

        for idx, row in enumerate(rows, start=1):
            pname = row.get("pl_name") or f"{hostname} {chr(97+idx)}"
            r_earth = float(row["pl_rade"]) if row.get("pl_rade") is not None else 1.5
            ptype = "gas_giant" if r_earth > 3.8 else "planet"
            pp = {"name": pname, "host_mass_kg": star_state["params"]["mass_kg"], "true_anomaly_deg": (idx * 67.0) % 360.0}
            ps = {"name": "NASA Exoplanet Archive (Live)", "host_mass_kg": "NASA Exoplanet Archive (Live)"}
            pu = {"name": used_url, "host_mass_kg": used_url}
            pt = {"name": "verified", "host_mass_kg": "verified"}
            if row.get("pl_bmasse") is not None:
                pp["mass_kg"] = float(row["pl_bmasse"]) * EARTH_MASS_KG
                ps["mass_kg"] = "NASA Exoplanet Archive (Live)"
                pu["mass_kg"] = used_url
                pt["mass_kg"] = "verified"
            if row.get("pl_rade") is not None:
                pp["radius_m"] = r_earth * EARTH_RADIUS_M
                ps["radius_m"] = "NASA Exoplanet Archive (Live)"
                pu["radius_m"] = used_url
                pt["radius_m"] = "verified"
            if row.get("pl_eqt") is not None:
                pp["surface_temp_k"] = float(row["pl_eqt"])
                ps["surface_temp_k"] = "NASA Exoplanet Archive (Live)"
                pu["surface_temp_k"] = used_url
                pt["surface_temp_k"] = "verified"
            if row.get("pl_orbsmax") is not None:
                pp["semi_major_axis_m"] = float(row["pl_orbsmax"]) * AU_M
                ps["semi_major_axis_m"] = "NASA Exoplanet Archive (Live)"
                pu["semi_major_axis_m"] = used_url
                pt["semi_major_axis_m"] = "verified"
            if row.get("pl_orbper") is not None:
                pp["orbital_period_days"] = float(row["pl_orbper"])
                ps["orbital_period_days"] = "NASA Exoplanet Archive (Live)"
                pu["orbital_period_days"] = used_url
                pt["orbital_period_days"] = "verified"
            if row.get("pl_orbeccen") is not None:
                pp["eccentricity"] = float(row["pl_orbeccen"])
                ps["eccentricity"] = "NASA Exoplanet Archive (Live)"
                pu["eccentricity"] = used_url
                pt["eccentricity"] = "verified"
            if row.get("pl_orbincl") is not None:
                pp["inclination_deg"] = abs(90.0 - float(row["pl_orbincl"]))
                ps["inclination_deg"] = "NASA Exoplanet Archive (Live)"
                pu["inclination_deg"] = used_url
                pt["inclination_deg"] = "verified"
            pstate = fill_and_estimate(pp, ps, ptype, source_urls=pu, trust_overrides=pt, fetch_mode="live")
            bodies.append(_body_entry(f"body_{idx+1}", "star_1", pstate))

        return {
            "name": f"{hostname} System",
            "description": f"Multi-body planetary system around {hostname} with {len(rows)} confirmed exoplanets.",
            "sim_settings": dict(COMMON_SIM_SETTINGS),
            "bodies": bodies,
            "stability_notes": _check_system_stability(bodies),
        }

    # 2. Built-in Live-Researched Named Real Systems (Earth-Moon, Inner Solar System, Solar System)
    if "earth" in low and "moon" in low:
        earth = _clear_host_to_root(research_object("Earth", preferred_type="planet"))
        moon = research_object("Moon", preferred_type="moon")
        moon = _place_satellite_state(moon, earth["params"]["mass_kg"], moon["params"]["semi_major_axis_m"] or 3.844e8, true_anom_deg=0.0, ecc=0.0549, inc=5.145)
        bodies = [_body_entry("earth", None, earth), _body_entry("moon", "earth", moon)]
        return {"name": "Earth-Moon System", "description": "Earth and its natural satellite the Moon.", "sim_settings": dict(COMMON_SIM_SETTINGS), "bodies": bodies, "stability_notes": _check_system_stability(bodies)}

    if "solar" in low:
        sun = _clear_host_to_root(research_object("Sun", preferred_type="star"))
        bodies = [_body_entry("sun", None, sun)]
        targets = [
            ("Mercury", "planet", 0.3871 * AU_M, 0.2056, 7.0),
            ("Venus", "planet", 0.7233 * AU_M, 0.0068, 3.39),
            ("Earth", "planet", 1.0000 * AU_M, 0.0167, 0.0),
            ("Mars", "planet", 1.5237 * AU_M, 0.0934, 1.85),
        ]
        if "inner" not in low:
            targets.extend([
                ("Jupiter", "gas_giant", 5.2044 * AU_M, 0.0489, 1.30),
                ("Saturn", "gas_giant", 9.5826 * AU_M, 0.0565, 2.49),
                ("Uranus", "ice_giant", 19.218 * AU_M, 0.0463, 0.77),
                ("Neptune", "ice_giant", 30.110 * AU_M, 0.0095, 1.77),
            ])
        for idx, (pname, pt_hint, fallback_a, fallback_e, fallback_i) in enumerate(targets):
            ps = research_object(pname, preferred_type=pt_hint)
            pp = dict(ps["params"])
            psrc = {k: m["source"] for k, m in ps["meta"].items() if m["trust"] != "assumed"}
            if pp.get("semi_major_axis_m", 0) <= 0:
                pp["semi_major_axis_m"] = fallback_a
                pp["eccentricity"] = fallback_e
                pp["inclination_deg"] = fallback_i
            for vk in ("pos_x_m", "pos_y_m", "pos_z_m", "vel_x_m_s", "vel_y_m_s", "vel_z_m_s"):
                pp.pop(vk, None)
            pp["host_mass_kg"] = sun["params"]["mass_kg"]
            pp["true_anomaly_deg"] = (idx * 47.0) % 360.0
            ps_final = fill_and_estimate(pp, psrc, ps["object_type"], fetch_mode=ps["fetch_mode"])
            bodies.append(_body_entry(f"p_{idx+1}", "sun", ps_final))
        return {
            "name": "Inner Solar System" if "inner" in low else "Solar System",
            "description": "Heliocentric N-body Solar System.",
            "sim_settings": dict(COMMON_SIM_SETTINGS),
            "bodies": bodies,
            "stability_notes": _check_system_stability(bodies),
        }

    # 3. Generic fallback: research primary body and return 1-body system ready for expansion
    primary = _clear_host_to_root(research_object(clean_host or q))
    bodies = [_body_entry("primary_1", None, primary)]
    return {
        "name": f"{primary['params']['name']} System",
        "description": primary.get("summary") or f"System centered on {primary['params']['name']}.",
        "sim_settings": dict(COMMON_SIM_SETTINGS),
        "bodies": bodies,
        "stability_notes": [],
    }


def generate_imaginary_object(prompt: str, object_type: Optional[str] = None) -> Dict[str, Any]:
    """Generate a scientifically self-consistent imaginary object from a natural-language prompt."""
    low = (prompt or "").lower()
    rng = random.Random(abs(hash(prompt or "imaginary")) % (2**31))

    inferred = object_type or _detect_type_from_name(prompt)
    if not inferred:
        if "lava" in low or "molten" in low:
            inferred = "lava_planet"
        elif "ocean" in low or "water world" in low:
            inferred = "ocean_planet"
        elif any(w in low for w in ("habitable", "earth-like", "super-earth", "carbon", "desert")):
            inferred = "planet"
        elif "ice giant" in low or "neptunian" in low:
            inferred = "ice_giant"
        elif any(w in low for w in ("hot jupiter", "gas")):
            inferred = "gas_giant"
        elif "red dwarf" in low or "m-dwarf" in low:
            inferred = "red_dwarf"
        elif "white dwarf" in low:
            inferred = "white_dwarf"
        elif "brown dwarf" in low:
            inferred = "brown_dwarf"
        elif any(w in low for w in ("blue giant", "hypergiant", "sun", "star", "k-dwarf", "g-dwarf", "f-dwarf")):
            inferred = "star"
        else:
            inferred = "planet"

    partial: Dict[str, Any] = {}
    if inferred in ("planet", "ocean_planet", "lava_planet"):
        if inferred == "lava_planet" or "lava" in low or "molten" in low:
            m_e = round(rng.uniform(1.1, 3.5), 2)
            r_e = round(m_e ** 0.27, 2)
            partial = {
                "name": "Pyros-Ib",
                "description": "Tidally roasted rocky exoplanet with global magma oceans and silicate vapor plumes.",
                "mass_kg": m_e * EARTH_MASS_KG, "radius_m": r_e * EARTH_RADIUS_M,
                "surface_temp_k": round(rng.uniform(1400, 2400), 0), "albedo": 0.12,
                "atmosphere_mass_kg": 1e17, "comp_iron_pct": 38.0, "comp_silicate_pct": 62.0,
                "tidally_locked": True, "semi_major_axis_m": 0.018 * AU_M, "host_mass_kg": SOLAR_MASS_KG,
            }
        elif inferred == "ocean_planet" or "ocean" in low or "water" in low:
            m_e = round(rng.uniform(1.4, 4.2), 2)
            r_e = round((m_e ** 0.29) * 1.15, 2)
            partial = {
                "name": "Pelagia-c",
                "description": "Temperate ocean super-Earth with deep global liquid water mantle and nitrogen-rich sky.",
                "mass_kg": m_e * EARTH_MASS_KG, "radius_m": r_e * EARTH_RADIUS_M,
                "surface_temp_k": 292.0, "albedo": 0.26, "atmosphere_mass_kg": 1.2e19,
                "comp_iron_pct": 20.0, "comp_silicate_pct": 45.0, "comp_water_pct": 34.0, "comp_nitrogen_pct": 0.8, "comp_oxygen_pct": 0.2,
                "use_water": True, "show_atmosphere": True, "show_clouds": True,
                "semi_major_axis_m": 1.05 * AU_M, "host_mass_kg": SOLAR_MASS_KG,
            }
        else:
            m_e = round(rng.uniform(0.8, 2.8), 2)
            r_e = round(m_e ** 0.27, 2)
            partial = {
                "name": "Aurelia Prime",
                "description": "Habitable terrestrial world with plate tectonics, liquid oceans, and protective magnetosphere.",
                "mass_kg": m_e * EARTH_MASS_KG, "radius_m": r_e * EARTH_RADIUS_M,
                "surface_temp_k": 286.0, "albedo": 0.31, "atmosphere_mass_kg": 5.8e18,
                "magnetic_field_gauss": 0.45, "comp_iron_pct": 33.0, "comp_silicate_pct": 65.0, "comp_water_pct": 1.8, "comp_nitrogen_pct": 0.16, "comp_oxygen_pct": 0.04,
                "use_water": True, "show_atmosphere": True, "show_clouds": True,
                "semi_major_axis_m": 0.98 * AU_M, "host_mass_kg": SOLAR_MASS_KG,
            }
    elif inferred in ("gas_giant", "ice_giant"):
        is_hot = "hot" in low
        m_j = round(rng.uniform(0.6, 2.4), 2)
        r_j = round(1.25 if is_hot else 1.02, 2)
        partial = {
            "name": "Hyperion-b" if is_hot else ("Boreas Minor" if inferred == "ice_giant" else "Boreas Major"),
            "description": "Inflated hot Jupiter in close circular orbit." if is_hot else "Cold hydrogen/ice giant beyond the frost line.",
            "mass_kg": (17.0 * EARTH_MASS_KG) if inferred == "ice_giant" else (m_j * JUPITER_MASS_KG),
            "radius_m": 2.46e7 if inferred == "ice_giant" else (r_j * JUPITER_RADIUS_M),
            "surface_temp_k": 1450.0 if is_hot else (75.0 if inferred == "ice_giant" else 115.0),
            "albedo": 0.15 if is_hot else 0.48,
            "magnetic_field_gauss": 6.5, "rotation_period_hours": 36.0 if is_hot else 9.4,
            "semi_major_axis_m": (0.04 * AU_M) if is_hot else (18.0 * AU_M if inferred == "ice_giant" else 4.8 * AU_M),
            "host_mass_kg": SOLAR_MASS_KG, "tidally_locked": is_hot,
        }
    elif inferred in ("pulsar", "magnetar"):
        is_mag = inferred == "magnetar"
        partial = {
            "name": "PSR J0000+0001" if not is_mag else "SGR 0000+01",
            "description": "Rapidly spinning degenerate neutron star with extreme dipolar magnetic field.",
            "mass_kg": 1.55 * SOLAR_MASS_KG, "radius_m": 10800.0,
            "surface_temp_k": 1.8e6 if is_mag else 9.5e5,
            "rotation_period_hours": (4.2 / 3600.0) if is_mag else (0.018 / 3600.0),
            "magnetic_field_gauss": 8.0e14 if is_mag else 4.5e12,
            "mag_pole_angle_deg": 18.0, "particle_jets": True,
        }
    elif inferred == "blackhole":
        m_s = 15.0 if "stellar" in low else (4.0e6 if "super" in low else 2500.0)
        partial = {
            "name": "Vortex-X1",
            "description": f"Isolated {m_s:.3g} Solar-mass black hole.",
            "mass_kg": m_s * SOLAR_MASS_KG,
            "radius_m": (2.0 * G_CONST * m_s * SOLAR_MASS_KG) / (C_CONST ** 2),
            "surface_temp_k": 0.0,
        }
    elif inferred in ("star", "red_dwarf", "white_dwarf", "brown_dwarf"):
        if inferred == "red_dwarf" or "red dwarf" in low or "m-dwarf" in low:
            m_s = 0.25
        elif "blue" in low:
            m_s = 4.5
        else:
            m_s = 1.05
        if inferred in ("white_dwarf", "brown_dwarf"):
            partial = {"name": f"Astra-{inferred.replace('_', '-').title()}"}
        else:
            r_s = m_s ** 0.8 if m_s < 1.0 else m_s ** 0.57
            l_s = (m_s ** 3.5)
            t_eff = ((l_s * SOLAR_LUM_W) / (4 * math.pi * (r_s * SOLAR_RADIUS_M)**2 * SIGMA_SB)) ** 0.25
            partial = {
                "name": "Astra-Prime",
                "description": f"Procedurally synthesized {m_s:.2f} M☉ star.",
                "mass_kg": m_s * SOLAR_MASS_KG, "radius_m": r_s * SOLAR_RADIUS_M,
                "luminosity_w": l_s * SOLAR_LUM_W, "surface_temp_k": round(t_eff, 0),
            }
    else:
        partial = {"name": f"Imaginary {inferred.replace('_', ' ').title()}", "description": f"Scientifically consistent {inferred.replace('_', ' ')}."}

    sources = {k: "Assumed (Scientific Generator)" for k in partial}
    trusts = {k: "assumed" for k in partial}
    res = fill_and_estimate(partial, sources, inferred, trust_overrides=trusts, fetch_mode="default")
    res["summary"] = partial.get("description", "Scientifically generated imaginary object.")
    return res


def generate_imaginary_system(prompt: str) -> Dict[str, Any]:
    """Generate a multi-body planetary/stellar/pulsar system obeying Keplerian stability & HZ physics."""
    low = (prompt or "").lower()
    rng = random.Random(abs(hash(prompt or "sys")) % (2**31))

    is_pulsar_sys = "pulsar" in low or "neutron" in low
    is_red_dwarf = "red dwarf" in low or "trappist" in low or "m-dwarf" in low
    is_binary = "binary" in low

    bodies: List[Dict[str, Any]] = []
    if is_pulsar_sys:
        star_state = generate_imaginary_object("millisecond pulsar", "pulsar")
        star_state["params"]["name"] = "PSR Aethelgard"
        star_state["params"]["description"] = "Millisecond pulsar hosting survivors of supernova remnant disk."
        bodies.append(_body_entry("star_1", None, star_state))
        m_star = star_state["params"]["mass_kg"]
        r_star = star_state["params"]["radius_m"]
        t_star = star_state["params"]["surface_temp_k"]
        l_star = star_state["params"]["luminosity_w"]
    else:
        m_sun = 0.22 if is_red_dwarf else (1.15 if "f-type" in low else round(rng.uniform(0.75, 1.15), 2))
        r_sun = (m_sun ** 0.8) if m_sun < 1.0 else (m_sun ** 0.57)
        l_sun = m_sun ** 3.5
        t_eff = ((l_sun * SOLAR_LUM_W) / (4 * math.pi * (r_sun * SOLAR_RADIUS_M)**2 * SIGMA_SB)) ** 0.25
        star_p = {
            "name": "Helios-Vega" if not is_red_dwarf else "Gliese-Nova",
            "description": f"Main-sequence host star ({m_sun:.2f} M☉, {t_eff:.0f} K).",
            "mass_kg": m_sun * SOLAR_MASS_KG,
            "radius_m": r_sun * SOLAR_RADIUS_M,
            "luminosity_w": l_sun * SOLAR_LUM_W,
            "surface_temp_k": round(t_eff, 0),
        }
        star_state = fill_and_estimate(
            star_p, {k: "Assumed (Scientific Generator)" for k in star_p}, "red_dwarf" if is_red_dwarf else "star",
            trust_overrides={k: "assumed" for k in star_p}, fetch_mode="default",
        )
        bodies.append(_body_entry("star_1", None, star_state))
        m_star = star_state["params"]["mass_kg"]
        r_star = star_state["params"]["radius_m"]
        t_star = star_state["params"]["surface_temp_k"]
        l_star = star_state["params"]["luminosity_w"]

    hz_au = math.sqrt(max(l_star / SOLAR_LUM_W, 1e-4))
    frost_au = 2.7 * hz_au

    m_host_eff = m_star
    if is_binary:
        m2 = 0.65 * SOLAR_MASS_KG
        r2 = (0.65 ** 0.8) * SOLAR_RADIUS_M
        l2 = (0.65 ** 3.5) * SOLAR_LUM_W
        t2 = (l2 / (4 * math.pi * r2**2 * SIGMA_SB)) ** 0.25
        comp_p = {
            "name": f"{star_state['params']['name']} B",
            "description": "Close binary companion star.",
            "mass_kg": m2, "radius_m": r2, "luminosity_w": l2, "surface_temp_k": round(t2, 0),
            "host_mass_kg": m_star, "semi_major_axis_m": 0.28 * AU_M, "eccentricity": 0.06,
            "true_anomaly_deg": 180.0,
        }
        comp_state = fill_and_estimate(comp_p, {k: "Assumed (Scientific Generator)" for k in comp_p}, "star", trust_overrides={k: "assumed" for k in comp_p}, fetch_mode="default")
        bodies.append(_body_entry("star_2", "star_1", comp_state))
        m_host_eff = m_star + m2

    base_scale = max(hz_au, 0.12)
    orbits_au = [0.42 * base_scale, 0.98 * base_scale, 1.85 * base_scale, 3.8 * base_scale]
    if is_binary:
        orbits_au = [1.45, 2.6, 5.2, 9.5]

    specs = [
        ("Inner Rocky", "planet", 0.75, 0.20, 0.0, 1e16),
        ("Habitable Ocean World", "ocean_planet", 1.35, 0.30, 12.0, 6.2e18),
        ("Super-Earth Cold World", "planet", 2.40, 0.40, 35.0, 8.5e18),
        ("Outer Gas Giant", "gas_giant", 280.0, 0.48, 2.0, 3.0e20),
    ]

    for idx, ((pname, ptype, m_earth, alb, water_pct, atm_kg), a_au) in enumerate(zip(specs, orbits_au)):
        a_m = max(a_au * AU_M, r_star * 6.0)
        t_eq = t_star * math.sqrt(r_star / (2.0 * a_m)) * ((1.0 - alb) ** 0.25)
        greenhouse = 32.0 if (atm_kg > 1e18 and 200 <= t_eq <= 320) else (8.0 if atm_kg > 1e16 else 0.0)
        t_surf = max(t_eq + greenhouse, 15.0)
        if ptype == "gas_giant":
            r_m = JUPITER_RADIUS_M * ((m_earth / 317.8) ** 0.08)
            comp = {"comp_gas_pct": 74.0, "comp_helium_pct": 22.0, "comp_water_pct": 2.0, "comp_silicate_pct": 2.0}
        else:
            r_m = EARTH_RADIUS_M * (m_earth ** 0.27)
            comp = {"comp_iron_pct": 30.0, "comp_silicate_pct": max(1.0, 69.0 - water_pct), "comp_water_pct": water_pct, "comp_nitrogen_pct": 0.8 if atm_kg > 1e17 else 0.0, "comp_oxygen_pct": 0.2 if (250 <= t_surf <= 320) else 0.0}

        pp = {
            "name": f"{star_state['params']['name']} {chr(98+idx)}",
            "description": f"{pname} orbiting at {a_au:.2f} AU (Eq. temp ~{t_eq:.0f} K).",
            "mass_kg": m_earth * EARTH_MASS_KG,
            "radius_m": r_m,
            "surface_temp_k": round(t_surf, 1),
            "albedo": alb,
            "atmosphere_mass_kg": atm_kg,
            "host_mass_kg": m_host_eff,
            "semi_major_axis_m": a_m,
            "eccentricity": round(0.015 * (idx + 1), 3),
            "inclination_deg": round(0.8 * idx, 2),
            "true_anomaly_deg": float((idx * 83 + 25) % 360),
            "tidally_locked": is_red_dwarf and idx < 2,
            **comp,
        }
        pstate = fill_and_estimate(pp, {k: "Assumed (Scientific Generator)" for k in pp}, ptype, trust_overrides={k: "assumed" for k in pp}, fetch_mode="default")
        pid = f"planet_{idx+1}"
        bodies.append(_body_entry(pid, "star_1", pstate, circumbinary_of=["star_1", "star_2"] if is_binary else None))

        if idx in (1, 3):
            m_moon = (0.015 * EARTH_MASS_KG) if idx == 1 else (1.8 * MOON_MASS_KG)
            r_moon = 1.9e6 if idx == 1 else 2.6e6
            a_moon = (4.2e8) if idx == 1 else (1.1e9)
            mp_m = {
                "name": f"{pp['name']}-I",
                "description": f"Natural satellite orbiting {pp['name']}.",
                "mass_kg": m_moon, "radius_m": r_moon, "surface_temp_k": round(max(t_eq, 60.0), 1),
                "host_mass_kg": pp["mass_kg"], "semi_major_axis_m": a_moon,
                "eccentricity": 0.02, "inclination_deg": 2.1, "true_anomaly_deg": 110.0, "tidally_locked": True,
            }
            mstate = fill_and_estimate(mp_m, {k: "Assumed (Scientific Generator)" for k in mp_m}, "moon", trust_overrides={k: "assumed" for k in mp_m}, fetch_mode="default")
            bodies.append(_body_entry(f"moon_{idx+1}", pid, mstate))

    return {
        "name": f"{star_state['params']['name']} System",
        "description": f"Scientifically balanced planetary system (HZ ~{hz_au:.2f} AU, frost line ~{frost_au:.2f} AU).",
        "sim_settings": dict(COMMON_SIM_SETTINGS),
        "bodies": bodies,
        "stability_notes": _check_system_stability(bodies),
    }
