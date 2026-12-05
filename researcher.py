"""Free, unlimited online astronomical researcher + Universe Sandbox 36.1 parameter estimator."""

import math
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import requests

from text_parser import (
    AU_M,
    EARTH_MASS_KG,
    EARTH_RADIUS_M,
    JUPITER_MASS_KG,
    JUPITER_RADIUS_M,
    SOLAR_LUM_W,
    SOLAR_MASS_KG,
    SOLAR_RADIUS_M,
    _convert_mass,
    _convert_radius,
    _convert_temp,
    _parse_number,
)

G_CONST = 6.67430e-11
C_CONST = 2.99792458e8
SIGMA_SB = 5.670374419e-8

HEADERS = {"User-Agent": "USObjectCreator/1.0 (local astronomical tool)"}

# Complete Universe Sandbox 36.1 Parameter Schema
PARAM_DEFINITIONS: List[Dict[str, Any]] = [
    # 1. General Object Properties
    {"key": "name", "label": "Name", "group": "General", "type": "text", "unit": "text", "desc": "Object display name in Universe Sandbox"},
    {"key": "description", "label": "Description", "group": "General", "type": "text", "unit": "text", "desc": "Description saved in .ubox"},
    {"key": "mass_kg", "label": "Mass", "group": "General", "type": "number", "unit": "kg", "alts": ["Earths", "Jupiters", "Suns", "Moons"], "desc": "Total object mass"},
    {"key": "radius_m", "label": "Radius", "group": "General", "type": "number", "unit": "m", "alts": ["km", "Earths", "Jupiters", "Suns", "AU"], "desc": "Mean radius (Schwarzschild radius for Black Holes)"},
    {"key": "calculated_radius_m", "label": "Calculated Radius [Calc]", "group": "General", "type": "number", "unit": "m", "alts": ["km", "Earths", "Suns"], "calculated": True, "desc": "Radius computed from mass & composition"},
    {"key": "density_kg_m3", "label": "Density", "group": "General", "type": "number", "unit": "kg/m³", "alts": ["g/cm³"], "desc": "Bulk density"},
    {"key": "age_years", "label": "Age", "group": "General", "type": "number", "unit": "years", "alts": ["Myr", "Gyr"], "desc": "Object age"},
    {"key": "average_temp_k", "label": "Average Temperature", "group": "General", "type": "number", "unit": "K", "alts": ["°C", "°F"], "desc": "Global average temperature (Planetary Bodies)"},
    {"key": "surface_temp_k", "label": "Surface Temperature", "group": "General", "type": "number", "unit": "K", "alts": ["°C", "°F"], "desc": "Effective or surface temperature"},
    {"key": "min_temp_k", "label": "Min Temperature", "group": "General", "type": "number", "unit": "K", "alts": ["°C", "°F"], "desc": "Minimum surface temperature"},
    {"key": "max_temp_k", "label": "Max Temperature", "group": "General", "type": "number", "unit": "K", "alts": ["°C", "°F"], "desc": "Maximum surface temperature"},
    {"key": "luminosity_w", "label": "Luminosity", "group": "General", "type": "number", "unit": "W", "alts": ["L☉"], "desc": "Radiated power (Stars / Pulsars / Magnetars)"},
    {"key": "surface_gravity_m_s2", "label": "Surface Gravity [Calc]", "group": "General", "type": "number", "unit": "m/s²", "alts": ["g"], "calculated": True, "desc": "Calculated from Mass and Radius"},
    {"key": "escape_velocity_m_s", "label": "Escape Velocity [Calc]", "group": "General", "type": "number", "unit": "m/s", "alts": ["km/s"], "calculated": True, "desc": "Calculated escape velocity"},
    {"key": "volume_m3", "label": "Volume [Calc]", "group": "General", "type": "number", "unit": "m³", "alts": ["km³"], "calculated": True, "desc": "Calculated spherical volume"},
    {"key": "earth_similarity", "label": "Earth Similarity (ESI) [Calc]", "group": "General", "type": "number", "unit": "0-1", "calculated": True, "desc": "Earth Similarity Index (0 to 1)"},

    # 2 & 3 & 4. Orbital Elements, Motion & Rotation
    {"key": "pos_x_m", "label": "Position Vector X", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "desc": "Cartesian X position"},
    {"key": "pos_y_m", "label": "Position Vector Y", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "desc": "Cartesian Y position"},
    {"key": "pos_z_m", "label": "Position Vector Z", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "desc": "Cartesian Z position"},
    {"key": "vel_x_m_s", "label": "Velocity Vector X", "group": "Orbit & Rotation", "type": "number", "unit": "m/s", "alts": ["km/s"], "desc": "Cartesian X velocity"},
    {"key": "vel_y_m_s", "label": "Velocity Vector Y", "group": "Orbit & Rotation", "type": "number", "unit": "m/s", "alts": ["km/s"], "desc": "Cartesian Y velocity"},
    {"key": "vel_z_m_s", "label": "Velocity Vector Z", "group": "Orbit & Rotation", "type": "number", "unit": "m/s", "alts": ["km/s"], "desc": "Cartesian Z velocity"},
    {"key": "semi_major_axis_m", "label": "Semi-Major Axis", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "desc": "Orbital semi-major axis"},
    {"key": "pericenter_m", "label": "Pericenter Distance [Calc]", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "calculated": True, "desc": "Closest orbital distance a*(1-e)"},
    {"key": "apocenter_m", "label": "Apocenter Distance [Calc]", "group": "Orbit & Rotation", "type": "number", "unit": "m", "alts": ["km", "AU"], "calculated": True, "desc": "Farthest orbital distance a*(1+e)"},
    {"key": "eccentricity", "label": "Eccentricity", "group": "Orbit & Rotation", "type": "number", "unit": "0-1+", "desc": "0 = circular, 0-1 = elliptical, >=1 = open"},
    {"key": "inclination_deg", "label": "Inclination", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Orbital inclination (0° to 180°)"},
    {"key": "arg_pericenter_deg", "label": "Argument of Pericenter", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Angle of closest approach"},
    {"key": "long_asc_node_deg", "label": "Longitude of Asc. Node", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Longitude of ascending node"},
    {"key": "true_anomaly_deg", "label": "True Anomaly", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Current orbital angle"},
    {"key": "mean_anomaly_deg", "label": "Mean Anomaly", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Mean orbital anomaly"},
    {"key": "orbital_period_days", "label": "Orbital Period", "group": "Orbit & Rotation", "type": "number", "unit": "days", "alts": ["hours", "years"], "desc": "Time for one full orbit"},
    {"key": "orbital_velocity_m_s", "label": "Orbital Speed", "group": "Orbit & Rotation", "type": "number", "unit": "m/s", "alts": ["km/s"], "desc": "Initial orbital speed"},
    {"key": "rotation_period_hours", "label": "Rotational Period", "group": "Orbit & Rotation", "type": "number", "unit": "hours", "alts": ["seconds", "days"], "desc": "Sidereal rotation period (negative = retrograde)"},
    {"key": "obliquity_deg", "label": "Obliquity (Axial Tilt)", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Axial tilt relative to orbital plane"},
    {"key": "arg_obliquity_deg", "label": "Argument of Obliquity", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Direction of axial tilt (-180° to 180°)"},
    {"key": "yaw_deg", "label": "Yaw", "group": "Orbit & Rotation", "type": "number", "unit": "°", "desc": "Rotational yaw angle"},
    {"key": "tidally_locked", "label": "Tidally Lock", "group": "Orbit & Rotation", "type": "toggle", "unit": "bool", "desc": "Lock rotation to orbital period"},
    {"key": "lock_rotation", "label": "Lock Rotation", "group": "Orbit & Rotation", "type": "toggle", "unit": "bool", "desc": "Freeze axial rotation"},

    # 7. Composition (Update 36.1 all 12 Materials -> Mass in kg in depots)
    {"key": "comp_iron_pct", "label": "Iron", "group": "Composition", "type": "number", "unit": "%", "desc": "Iron core mass fraction"},
    {"key": "comp_silicate_pct", "label": "Silicate", "group": "Composition", "type": "number", "unit": "%", "desc": "Silicate rock mass fraction"},
    {"key": "comp_water_pct", "label": "Water (H₂O)", "group": "Composition", "type": "number", "unit": "%", "desc": "Water/ice/vapor mass fraction"},
    {"key": "comp_gas_pct", "label": "Hydrogen (H₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Hydrogen mass fraction"},
    {"key": "comp_helium_pct", "label": "Helium (He)", "group": "Composition", "type": "number", "unit": "%", "desc": "Helium mass fraction"},
    {"key": "comp_co2_pct", "label": "Carbon Dioxide (CO₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Carbon dioxide mass fraction"},
    {"key": "comp_nitrogen_pct", "label": "Nitrogen (N₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Nitrogen mass fraction"},
    {"key": "comp_oxygen_pct", "label": "Oxygen (O₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Oxygen mass fraction"},
    {"key": "comp_methane_pct", "label": "Methane (CH₄)", "group": "Composition", "type": "number", "unit": "%", "desc": "Methane mass fraction"},
    {"key": "comp_so2_pct", "label": "Sulfur Dioxide (SO₂)", "group": "Composition", "type": "number", "unit": "%", "desc": "Volcanic SO₂ mass fraction"},
    {"key": "comp_argon_pct", "label": "Argon (Ar)", "group": "Composition", "type": "number", "unit": "%", "desc": "Noble gas Argon mass fraction"},
    {"key": "comp_ammonia_pct", "label": "Ammonia (NH₃)", "group": "Composition", "type": "number", "unit": "%", "desc": "Ammonia mass fraction"},

    # 10 & 15. Atmosphere & Magnetic Field
    {"key": "atmosphere_mass_kg", "label": "Atmosphere Mass", "group": "Atmosphere & Magnetic", "type": "number", "unit": "kg", "alts": ["Earths", "Earth Atm", "Mars Atm"], "desc": "Total mass of atmosphere"},
    {"key": "surface_pressure_pa", "label": "Surface Pressure [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "Pa", "alts": ["kPa", "mbar", "bar", "atm"], "calculated": True, "desc": "Estimated surface pressure from atm mass & gravity"},
    {"key": "atm_density_kg_m3", "label": "Atmosphere Density [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "kg/m³", "calculated": True, "desc": "Surface atmospheric density"},
    {"key": "mass_air_column_kg_m2", "label": "Mass Air Column [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "kg/m²", "calculated": True, "desc": "Atmospheric mass per square meter"},
    {"key": "atmosphere_scale_height_m", "label": "Scale Height [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "m", "alts": ["km"], "calculated": True, "desc": "Atmospheric scale height (RT / Mg)"},
    {"key": "speed_of_sound_m_s", "label": "Speed of Sound [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "m/s", "calculated": True, "desc": "Atmospheric speed of sound"},
    {"key": "greenhouse_effect_k", "label": "Greenhouse Effect [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "K", "calculated": True, "desc": "Estimated greenhouse warming"},
    {"key": "mean_molecular_weight", "label": "Mean Molecular Weight", "group": "Atmosphere & Magnetic", "type": "number", "unit": "g/mol", "desc": "Dry air molecular weight (28.97 Earth, 43.5 CO₂, 2.3 H₂/He)"},
    {"key": "degrees_of_freedom", "label": "Degrees of Freedom", "group": "Atmosphere & Magnetic", "type": "number", "unit": "int", "desc": "5 = diatomic (N₂/O₂), 7 = polyatomic (CO₂)"},
    {"key": "specific_heat_const_p", "label": "Specific Heat (Const Press)", "group": "Atmosphere & Magnetic", "type": "number", "unit": "J/(kg·K)", "desc": "Atmospheric specific heat (1005 Earth, 860 CO₂)"},
    {"key": "lapse_rate_k_m", "label": "Lapse Rate (Dry Adiabatic)", "group": "Atmosphere & Magnetic", "type": "number", "unit": "K/m", "desc": "Temperature drop per meter of altitude"},
    {"key": "atm_height_multiplier", "label": "Atm. Height Multiplier", "group": "Atmosphere & Magnetic", "type": "number", "unit": "x", "desc": "Visual atmosphere thickness multiplier"},
    {"key": "emissivity_ir", "label": "Infrared Emissivity", "group": "Atmosphere & Magnetic", "type": "number", "unit": "0-1", "desc": "IR emissivity (0 to 1)"},
    {"key": "atmosphere_layers", "label": "Atmosphere Layers", "group": "Atmosphere & Magnetic", "type": "number", "unit": "layers", "desc": "Number of atmospheric layers"},
    {"key": "show_magnetosphere", "label": "Show Magnetosphere", "group": "Atmosphere & Magnetic", "type": "toggle", "unit": "bool", "desc": "Display magnetosphere overlay"},
    {"key": "magnetosphere_size_m", "label": "Magnetosphere Size [Calc]", "group": "Atmosphere & Magnetic", "type": "number", "unit": "m", "alts": ["km", "Earths"], "calculated": True, "desc": "Estimated magnetosphere extent"},
    {"key": "show_magnetic_axis", "label": "Show Magnetic Axis", "group": "Atmosphere & Magnetic", "type": "toggle", "unit": "bool", "desc": "Display magnetic pole axis"},
    {"key": "magnetic_field_gauss", "label": "Magnetic Field", "group": "Atmosphere & Magnetic", "type": "number", "unit": "Gauss", "alts": ["Tesla"], "desc": "Surface magnetic field strength"},
    {"key": "mag_pole_angle_deg", "label": "Magnetic Pole Angle", "group": "Atmosphere & Magnetic", "type": "number", "unit": "°", "desc": "Tilt of magnetic poles"},
    {"key": "particle_jets", "label": "Particle Jets (Pulsar)", "group": "Atmosphere & Magnetic", "type": "toggle", "unit": "bool", "desc": "Enable polar particle jets (Neutron Stars)"},

    # 12 & 13 & 18. Visuals & Surface
    {"key": "color_hex", "label": "Primary Color", "group": "Visuals & Surface", "type": "color", "unit": "hex", "desc": "Interface & procedural base tint"},
    {"key": "albedo", "label": "Average Albedo", "group": "Visuals & Surface", "type": "number", "unit": "0-1", "desc": "Bond albedo (reflectivity, 0 to 1)"},
    {"key": "elevation_span_ratio", "label": "Elevation Span Ratio", "group": "Visuals & Surface", "type": "number", "unit": "ratio", "desc": "Terrain height relative to radius (e.g. 0.002)"},
    {"key": "show_elevation_map", "label": "Show Elevation Map", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Enable surface elevation map"},
    {"key": "exaggerated_terrain", "label": "Exaggerated Terrain", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Visually exaggerate terrain height"},
    {"key": "sea_level_m", "label": "Sea Level", "group": "Visuals & Surface", "type": "number", "unit": "m", "alts": ["km"], "desc": "Ocean sea level elevation"},
    {"key": "stabilize_temp", "label": "Stabilize Temperature", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Stabilize surface temperature"},
    {"key": "atm_opacity_pct", "label": "Atmosphere Opacity", "group": "Visuals & Surface", "type": "number", "unit": "%", "desc": "Visual atmosphere opacity (0-100%)"},
    {"key": "hide_atm_surface_lock", "label": "Hide Atm. on Surface Lock", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Hide atmosphere when surface-locked"},
    {"key": "cloud_coverage", "label": "Cloud Coverage", "group": "Visuals & Surface", "type": "number", "unit": "%", "desc": "Cloud coverage percentage (0-100)"},
    {"key": "cloud_opacity", "label": "Cloud Opacity", "group": "Visuals & Surface", "type": "number", "unit": "%", "desc": "Cloud opacity percentage (0-100)"},
    {"key": "hide_clouds_surface_lock", "label": "Hide Clouds on Surface Lock", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Hide clouds when surface-locked"},
    {"key": "gravitational_lens", "label": "Gravitational Lens (BH)", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Enable Black Hole lensing effect"},
    {"key": "show_atmosphere", "label": "Show Atmosphere", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render atmospheric scattering"},
    {"key": "show_clouds", "label": "Show Clouds", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render cloud layer"},
    {"key": "use_water", "label": "Liquid Water Layer", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render surface oceans"},
    {"key": "use_ice", "label": "Ice Layer", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render polar/surface ice"},
    {"key": "use_snow", "label": "Snow Layer", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render snow on high elevation"},
    {"key": "use_vegetation", "label": "Vegetation Layer", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render procedural vegetation"},
    {"key": "use_city_lights", "label": "City Lights", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Render night-side city lights"},
    {"key": "heat_glow", "label": "Heat Glow (Blackbody)", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Emit thermal glow when hot"},
    {"key": "lock_rotation", "label": "Lock Rotation", "group": "Orbit & Rotation", "type": "toggle", "unit": "bool", "desc": "Freeze axial rotation"},
    {"key": "show_trail", "label": "Show Trail / Orbit", "group": "Visuals & Surface", "type": "toggle", "unit": "bool", "desc": "Display orbital trail"},

    # 22 & 23. Simulation Settings (used when saving to Simulations\)
    {"key": "sim_target_speed", "label": "Target Sim Speed", "group": "Simulation Settings", "type": "number", "unit": "sec/s", "desc": "Simulation seconds per real-time second"},
    {"key": "sim_gravity_const", "label": "Gravitational Constant (G)", "group": "Simulation Settings", "type": "number", "unit": "N·m²/kg²", "desc": "Default 6.6740831e-11"},
    {"key": "sim_gravity", "label": "Enable Gravity", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable N-body gravity"},
    {"key": "sim_gravity_between", "label": "Gravity Between Objects", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable mutual gravity between bodies"},
    {"key": "sim_self_gravity", "label": "Self-Gravity", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable object self-gravity"},
    {"key": "sim_auto_limit_speed", "label": "Auto Limit Sim Speed", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Adaptive integration speed limit"},
    {"key": "sim_limit_multiplier", "label": "Accuracy Limit Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "0.1 = Accuracy, 1.0 = Balanced, 10.0 = Performance"},
    {"key": "sim_collisions", "label": "Detect Collisions", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable collision detection"},
    {"key": "sim_collision_elasticity", "label": "Collision Elasticity", "group": "Simulation Settings", "type": "number", "unit": "0-1", "desc": "Bounce elasticity (0-1)"},
    {"key": "sim_pause_on_collision", "label": "Pause on Collision", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Pause simulation when collision occurs"},
    {"key": "sim_collision_heating", "label": "Collision Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable collision heating"},
    {"key": "sim_create_fragments", "label": "Create Fragments", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Create fragments on collision/Roche"},
    {"key": "sim_collision_frag", "label": "Collision Fragmentation", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Fragment bodies on impact"},
    {"key": "sim_roche_frag", "label": "Roche Fragmentation", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Fragment bodies inside Roche limit"},
    {"key": "sim_friction_frag", "label": "Friction Fragmentation", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Fragment bodies from atmospheric drag"},
    {"key": "sim_volatiles", "label": "Volatiles", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Simulate volatile outgassing"},
    {"key": "sim_solar_wind_loss", "label": "Solar Wind Loss", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Simulate stellar wind stripping"},
    {"key": "sim_volatile_accel", "label": "Volatile Acceleration", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Volatile acceleration multiplier"},
    {"key": "sim_mass_loss_mult", "label": "Mass Loss Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Mass loss rate multiplier"},
    {"key": "sim_temp_sim", "label": "Temperature Simulation", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable heating and cooling"},
    {"key": "sim_heating_cooling", "label": "Heating and Cooling", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable radiative heating/cooling"},
    {"key": "sim_stellar_heating", "label": "Stellar Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable stellar radiative heating"},
    {"key": "sim_supernova_heating", "label": "Supernova Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable supernova heating"},
    {"key": "sim_atm_heating", "label": "Atmosphere Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable atmospheric drag heating"},
    {"key": "sim_gas_drag_heating", "label": "Gas Drag Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable gas drag heating"},
    {"key": "sim_laser_heating", "label": "Laser Heating", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable laser heating"},
    {"key": "sim_surface_heat_flow", "label": "Surface Heat Flow", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable surface heat diffusion"},
    {"key": "sim_tidal_heating", "label": "Tidal Heating Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Tidal heating multiplier (default 1.0)"},
    {"key": "sim_phase_changes", "label": "Phase Changes", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable solid/liquid/gas phase changes"},
    {"key": "sim_liquid_flow", "label": "Liquid Flow", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable liquid water flow"},
    {"key": "sim_gas_flow", "label": "Gas Flow", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable atmospheric gas flow"},
    {"key": "sim_gas_loss", "label": "Gas Loss", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable atmospheric escape"},
    {"key": "sim_water_transfer", "label": "Water Transfer", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable water transfer"},
    {"key": "sim_volatiles_mult", "label": "Volatile Speed Multiplier", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Volatile speed multiplier"},
    {"key": "sim_stellar_prominences", "label": "Stellar Prominences", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Enable stellar prominences"},
    {"key": "sim_prominence_freq", "label": "Prominence Frequency", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Stellar prominence frequency multiplier"},
    {"key": "sim_prominence_dur", "label": "Prominence Duration", "group": "Simulation Settings", "type": "number", "unit": "x", "desc": "Stellar prominence duration multiplier"},
    {"key": "sim_show_orbits", "label": "Show Orbits", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "Display orbit lines"},
    {"key": "sim_enhance_detail", "label": "Enhance Surface Detail", "group": "Simulation Settings", "type": "toggle", "unit": "bool", "desc": "High-detail procedural surface"},
]

COMMON_SIM_DEFAULTS = {
    "pos_x_m": 0.0,
    "pos_y_m": 0.0,
    "pos_z_m": 0.0,
    "vel_x_m_s": 0.0,
    "vel_y_m_s": 0.0,
    "vel_z_m_s": 0.0,
    "eccentricity": 0.0,
    "inclination_deg": 0.0,
    "arg_pericenter_deg": 0.0,
    "long_asc_node_deg": 0.0,
    "true_anomaly_deg": 0.0,
    "mean_anomaly_deg": 0.0,
    "orbital_period_days": 365.25,
    "semi_major_axis_m": 0.0,
    "orbital_velocity_m_s": 0.0,
    "obliquity_deg": 23.4,
    "arg_obliquity_deg": 0.0,
    "yaw_deg": 0.0,
    "tidally_locked": False,
    "lock_rotation": False,
    "show_magnetosphere": False,
    "show_magnetic_axis": False,
    "mag_pole_angle_deg": 0.0,
    "particle_jets": False,
    "mean_molecular_weight": 28.97,
    "degrees_of_freedom": 5,
    "specific_heat_const_p": 1005.0,
    "lapse_rate_k_m": 0.0098,
    "atm_height_multiplier": 1.0,
    "elevation_span_ratio": 0.0025,
    "show_elevation_map": True,
    "exaggerated_terrain": False,
    "sea_level_m": 0.0,
    "stabilize_temp": False,
    "atm_opacity_pct": 20.0,
    "hide_atm_surface_lock": False,
    "cloud_coverage": 35.0,
    "cloud_opacity": 80.0,
    "hide_clouds_surface_lock": False,
    "gravitational_lens": True,
    "show_atmosphere": True,
    "show_clouds": True,
    "use_water": False,
    "use_ice": True,
    "use_snow": True,
    "use_vegetation": False,
    "use_city_lights": False,
    "heat_glow": True,
    "show_trail": True,
    "sim_target_speed": 4800.0,
    "sim_gravity_const": 6.6740831e-11,
    "sim_gravity": True,
    "sim_gravity_between": True,
    "sim_self_gravity": True,
    "sim_auto_limit_speed": True,
    "sim_limit_multiplier": 1.0,
    "sim_collisions": True,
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
    "comp_helium_pct": 0.0,
    "comp_co2_pct": 0.0,
    "comp_nitrogen_pct": 0.0,
    "comp_oxygen_pct": 0.0,
    "comp_methane_pct": 0.0,
    "comp_so2_pct": 0.0,
    "comp_argon_pct": 0.0,
    "comp_ammonia_pct": 0.0,
}

TYPE_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "planet": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": EARTH_MASS_KG, "radius_m": EARTH_RADIUS_M, "surface_temp_k": 288.0,
        "albedo": 0.30, "luminosity_w": 0.0, "atmosphere_mass_kg": 5.15e18,
        "emissivity_ir": 0.65, "atmosphere_layers": 215, "magnetic_field_gauss": 0.31,
        "rotation_period_hours": 24.0, "age_years": 4.5e9,
        "comp_iron_pct": 32.0, "comp_silicate_pct": 67.5, "comp_water_pct": 0.5, "comp_gas_pct": 0.0,
    },
    "gas_giant": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": JUPITER_MASS_KG, "radius_m": JUPITER_RADIUS_M, "surface_temp_k": 165.0,
        "albedo": 0.50, "luminosity_w": 0.0, "atmosphere_mass_kg": 3.0e20,
        "emissivity_ir": 0.85, "atmosphere_layers": 215, "magnetic_field_gauss": 4.2,
        "rotation_period_hours": 9.9, "age_years": 4.5e9,
        "use_water": False, "use_ice": False, "use_snow": False,
        "comp_iron_pct": 2.0, "comp_silicate_pct": 3.0, "comp_water_pct": 5.0, "comp_gas_pct": 90.0,
    },
    "star": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": SOLAR_MASS_KG, "radius_m": SOLAR_RADIUS_M, "surface_temp_k": 5778.0,
        "albedo": 0.0, "luminosity_w": SOLAR_LUM_W, "atmosphere_mass_kg": 0.0,
        "emissivity_ir": 1.0, "atmosphere_layers": 0, "magnetic_field_gauss": 1.0,
        "rotation_period_hours": 609.0, "age_years": 4.6e9,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "comp_iron_pct": 0.2, "comp_silicate_pct": 0.3, "comp_water_pct": 0.0, "comp_gas_pct": 99.5,
    },
    "pulsar": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": 1.4 * SOLAR_MASS_KG, "radius_m": 11000.0, "surface_temp_k": 600000.0,
        "albedo": 0.0, "luminosity_w": 1.1e25, "atmosphere_mass_kg": 0.0,
        "emissivity_ir": 1.0, "atmosphere_layers": 0, "magnetic_field_gauss": 1e12,
        "rotation_period_hours": 0.00028, "age_years": 1.0e7, "particle_jets": True,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "comp_iron_pct": 10.0, "comp_silicate_pct": 0.0, "comp_water_pct": 0.0, "comp_gas_pct": 90.0,
    },
    "magnetar": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": 1.6 * SOLAR_MASS_KG, "radius_m": 11500.0, "surface_temp_k": 900000.0,
        "albedo": 0.0, "luminosity_w": 6.2e25, "atmosphere_mass_kg": 0.0,
        "emissivity_ir": 1.0, "atmosphere_layers": 0, "magnetic_field_gauss": 1e15,
        "rotation_period_hours": 0.0014, "age_years": 1.0e4, "particle_jets": True,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False,
        "comp_iron_pct": 10.0, "comp_silicate_pct": 0.0, "comp_water_pct": 0.0, "comp_gas_pct": 90.0,
    },
    "moon": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": 7.342e22, "radius_m": 1.7374e6, "surface_temp_k": 220.0,
        "albedo": 0.12, "luminosity_w": 0.0, "atmosphere_mass_kg": 0.0,
        "emissivity_ir": 0.95, "atmosphere_layers": 0, "magnetic_field_gauss": 0.0,
        "rotation_period_hours": 655.7, "age_years": 4.5e9, "tidally_locked": True,
        "show_atmosphere": False, "show_clouds": False, "use_water": False,
        "comp_iron_pct": 15.0, "comp_silicate_pct": 85.0, "comp_water_pct": 0.0, "comp_gas_pct": 0.0,
    },
    "sso": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": 1.303e22, "radius_m": 1.188e6, "surface_temp_k": 44.0,
        "albedo": 0.50, "luminosity_w": 0.0, "atmosphere_mass_kg": 0.0,
        "emissivity_ir": 0.90, "atmosphere_layers": 0, "magnetic_field_gauss": 0.0,
        "rotation_period_hours": 153.3, "age_years": 4.5e9,
        "show_atmosphere": False, "show_clouds": False, "use_water": False,
        "comp_iron_pct": 10.0, "comp_silicate_pct": 60.0, "comp_water_pct": 30.0, "comp_gas_pct": 0.0,
    },
    "comet": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": 2.2e14, "radius_m": 5500.0, "surface_temp_k": 170.0,
        "albedo": 0.04, "luminosity_w": 0.0, "atmosphere_mass_kg": 0.0,
        "emissivity_ir": 0.95, "atmosphere_layers": 0, "magnetic_field_gauss": 0.0,
        "rotation_period_hours": 52.8, "age_years": 4.5e9,
        "show_atmosphere": False, "show_clouds": False, "use_water": False,
        "comp_iron_pct": 5.0, "comp_silicate_pct": 45.0, "comp_water_pct": 50.0, "comp_gas_pct": 0.0,
    },
    "blackhole": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": 10.0 * SOLAR_MASS_KG, "radius_m": (2 * G_CONST * 10.0 * SOLAR_MASS_KG) / (C_CONST ** 2),
        "surface_temp_k": 2.7, "albedo": 0.0, "luminosity_w": 0.0, "atmosphere_mass_kg": 0.0,
        "emissivity_ir": 0.0, "atmosphere_layers": 0, "magnetic_field_gauss": 0.0,
        "rotation_period_hours": 1.0, "age_years": 5.0e9,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False, "heat_glow": False,
        "comp_iron_pct": 0.0, "comp_silicate_pct": 0.0, "comp_water_pct": 0.0, "comp_gas_pct": 100.0,
    },
    "hso": {
        **COMMON_SIM_DEFAULTS,
        "mass_kg": 11110.0, "radius_m": 6.6, "surface_temp_k": 280.0,
        "albedo": 0.4, "luminosity_w": 0.0, "atmosphere_mass_kg": 0.0,
        "emissivity_ir": 0.8, "atmosphere_layers": 0, "magnetic_field_gauss": 0.0,
        "rotation_period_hours": 1.6, "age_years": 30.0,
        "show_atmosphere": False, "show_clouds": False, "use_water": False, "use_ice": False, "use_snow": False, "heat_glow": False,
        "comp_iron_pct": 100.0, "comp_silicate_pct": 0.0, "comp_water_pct": 0.0, "comp_gas_pct": 0.0,
    },
}


def _query_nasa_exoplanet(name: str) -> Tuple[Dict[str, Any], Dict[str, str], Optional[str]]:
    """Query NASA Exoplanet Archive TAP API for confirmed exoplanets."""
    found: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    detected_type: Optional[str] = None
    clean = name.strip().replace("'", "''")
    sql = (
        "select top 1 pl_name,pl_bmasse,pl_rade,pl_dens,pl_eqt,pl_orbper,pl_orbsmax,pl_orbeccen,pl_orbincl "
        f"from pscomppars where lower(pl_name) like lower('%{clean}%')"
    )
    try:
        r = requests.get(
            "https://exoplanetarchive.ipac.caltech.edu/TAP/sync",
            params={"query": sql, "format": "json"},
            headers=HEADERS,
            timeout=6,
        )
        if r.ok:
            rows = r.json()
            if rows:
                row = rows[0]
                src = "NASA Exoplanet Archive"
                if row.get("pl_name"):
                    found["name"] = row["pl_name"]
                    sources["name"] = src
                if row.get("pl_bmasse") is not None:
                    found["mass_kg"] = float(row["pl_bmasse"]) * EARTH_MASS_KG
                    sources["mass_kg"] = src
                if row.get("pl_rade") is not None:
                    r_earth = float(row["pl_rade"])
                    found["radius_m"] = r_earth * EARTH_RADIUS_M
                    sources["radius_m"] = src
                    detected_type = "gas_giant" if r_earth > 3.8 else "planet"
                if row.get("pl_dens") is not None:
                    found["density_kg_m3"] = float(row["pl_dens"]) * 1000.0
                    sources["density_kg_m3"] = src
                if row.get("pl_eqt") is not None:
                    found["surface_temp_k"] = float(row["pl_eqt"])
                    sources["surface_temp_k"] = src
                if row.get("pl_orbsmax") is not None:
                    found["semi_major_axis_m"] = float(row["pl_orbsmax"]) * AU_M
                    sources["semi_major_axis_m"] = src
                if row.get("pl_orbper") is not None:
                    found["orbital_period_days"] = float(row["pl_orbper"])
                    sources["orbital_period_days"] = src
                if row.get("pl_orbeccen") is not None:
                    found["eccentricity"] = float(row["pl_orbeccen"])
                    sources["eccentricity"] = src
                if row.get("pl_orbincl") is not None:
                    found["inclination_deg"] = float(row["pl_orbincl"])
                    sources["inclination_deg"] = src
    except Exception:
        pass
    return found, sources, detected_type


def _query_jpl_sbdb(name: str) -> Tuple[Dict[str, Any], Dict[str, str], Optional[str]]:
    """Query JPL Small-Body Database API for asteroids, comets, dwarf planets."""
    found: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    detected_type: Optional[str] = None
    try:
        r = requests.get(
            "https://ssd-api.jpl.nasa.gov/sbdb.api",
            params={"sstr": name.strip(), "phys-par": "1"},
            headers=HEADERS,
            timeout=6,
        )
        if r.ok:
            data = r.json()
            if "object" in data:
                src = "JPL Small-Body DB"
                obj = data["object"]
                found["name"] = obj.get("fullname") or name
                sources["name"] = src
                kind = (obj.get("kind") or "").lower()
                detected_type = "comet" if "c" in kind else "sso"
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
                    elif pname == "GM":
                        found["mass_kg"] = (fval * 1e9) / G_CONST
                        sources["mass_kg"] = src
                    elif pname == "density":
                        found["density_kg_m3"] = fval * 1000.0
                        sources["density_kg_m3"] = src
                    elif pname == "albedo":
                        found["albedo"] = fval
                        sources["albedo"] = src
                    elif pname == "rot_per":
                        found["rotation_period_hours"] = fval
                        sources["rotation_period_hours"] = src
    except Exception:
        pass
    return found, sources, detected_type


def _clean_wiki_val(raw: str) -> str:
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", raw, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\{\{val\|([^|}]+)\|e=([^|}]+)([^}]*)\}\}", lambda m: f"{m.group(1)}e{m.group(2)} " + m.group(3).replace("|", " "), s, flags=re.I)
    s = re.sub(r"\{\{(?:val|convert)\|([^|}]+)([^}]*)\}\}", lambda m: m.group(1) + " " + m.group(2).replace("|", " "), s, flags=re.I)
    s = re.sub(r"\{\{e\|([^}]+)\}\}", r"e\1", s, flags=re.I)
    s = re.sub(r"\{\{solar mass\|?([^}]*)\}\}", r"\1 solar masses", s, flags=re.I)
    s = re.sub(r"\[\[([^\]|]+\|)?([^\]]+)\]\]", r"\2", s)
    s = s.replace("&nbsp;", " ").replace("−", "-")
    return s.strip()


def _query_wikipedia(name: str) -> Tuple[Dict[str, Any], Dict[str, str], Optional[str], str]:
    """Query Wikipedia summary + infobox wikitext for any astronomical object."""
    found: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    detected_type: Optional[str] = None
    summary_text = ""
    try:
        sr = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": name, "format": "json", "srlimit": 1},
            headers=HEADERS,
            timeout=6,
        )
        title = name
        if sr.ok:
            hits = sr.json().get("query", {}).get("search", [])
            if hits:
                title = hits[0]["title"]

        sum_r = requests.get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(title)}",
            headers=HEADERS,
            timeout=6,
        )
        if sum_r.ok:
            sj = sum_r.json()
            summary_text = sj.get("extract") or ""
            found["name"] = sj.get("title") or title
            sources["name"] = "Wikipedia"
            if summary_text:
                found["description"] = summary_text[:240]
                sources["description"] = "Wikipedia"
            low_sum = summary_text.lower()
            first_sent = low_sum.split(".")[0] if low_sum else ""
            if "black hole" in first_sent or "black hole" in low_sum:
                detected_type = "blackhole"
            elif "magnetar" in first_sent:
                detected_type = "magnetar"
            elif "pulsar" in first_sent or "neutron star" in first_sent:
                detected_type = "pulsar"
            elif "exoplanet" in first_sent or "extrasolar planet" in first_sent or "super-earth" in first_sent:
                detected_type = "planet"
            elif "gas giant" in first_sent or "ice giant" in first_sent:
                detected_type = "gas_giant"
            elif "comet" in first_sent:
                detected_type = "comet"
            elif "dwarf planet" in first_sent or "asteroid" in first_sent:
                detected_type = "sso"
            elif "moon" in first_sent or "natural satellite" in first_sent:
                detected_type = "moon"
            elif "space telescope" in first_sent or "spacecraft" in first_sent:
                detected_type = "hso"
            elif any(w in first_sent for w in ("star", "red giant", "supergiant", "white dwarf", "red dwarf")):
                detected_type = "star"
            elif "planet" in first_sent:
                detected_type = "planet"

        wt_r = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "titles": title, "format": "json"},
            headers=HEADERS,
            timeout=6,
        )
        if wt_r.ok:
            pages = wt_r.json().get("query", {}).get("pages", {})
            for p in pages.values():
                revs = p.get("revisions", [])
                if not revs:
                    continue
                wikitext = revs[0].get("slots", {}).get("main", {}).get("*", "")
                for line in wikitext.splitlines():
                    if not line.strip().startswith("|") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.lstrip("| ").strip().lower()
                    val_str = _clean_wiki_val(v)
                    if not val_str:
                        continue
                    try:
                        if k in ("mass",) and "mass_kg" not in found:
                            num = _parse_number(val_str)
                            found["mass_kg"] = _convert_mass(num, val_str)
                            sources["mass_kg"] = "Wikipedia"
                        elif k in ("radius", "mean_radius", "equatorial_radius") and "radius_m" not in found:
                            num = _parse_number(val_str)
                            found["radius_m"] = _convert_radius(num, val_str, is_diameter=False)
                            sources["radius_m"] = "Wikipedia"
                        elif k in ("dimensions", "mean_diameter", "diameter") and "radius_m" not in found:
                            num = _parse_number(val_str)
                            found["radius_m"] = _convert_radius(num, val_str, is_diameter=True)
                            sources["radius_m"] = "Wikipedia"
                        elif k in ("temperature", "temp", "surface_temp", "mean_temp", "equilibrium_temp") and "surface_temp_k" not in found:
                            num = _parse_number(val_str)
                            found["surface_temp_k"] = _convert_temp(num, val_str)
                            sources["surface_temp_k"] = "Wikipedia"
                        elif k in ("luminosity",) and "luminosity_w" not in found:
                            num = _parse_number(val_str)
                            found["luminosity_w"] = num * SOLAR_LUM_W if ("l" in val_str.lower() or "sun" in val_str.lower() or num < 1e10) else num
                            sources["luminosity_w"] = "Wikipedia"
                        elif k in ("density",) and "density_kg_m3" not in found:
                            num = _parse_number(val_str)
                            found["density_kg_m3"] = num * 1000.0 if "g/cm" in val_str.lower() or num < 100 else num
                            sources["density_kg_m3"] = "Wikipedia"
                        elif k in ("albedo",) and "albedo" not in found:
                            num = _parse_number(val_str)
                            if 0.0 <= num <= 1.0:
                                found["albedo"] = num
                                sources["albedo"] = "Wikipedia"
                        elif k in ("eccentricity",) and "eccentricity" not in found:
                            num = _parse_number(val_str)
                            if 0.0 <= num < 10.0:
                                found["eccentricity"] = num
                                sources["eccentricity"] = "Wikipedia"
                        elif k in ("inclination",) and "inclination_deg" not in found:
                            num = _parse_number(val_str)
                            if 0.0 <= num <= 180.0:
                                found["inclination_deg"] = num
                                sources["inclination_deg"] = "Wikipedia"
                        elif k in ("axial_tilt", "obliquity") and "obliquity_deg" not in found:
                            num = _parse_number(val_str)
                            if -180.0 <= num <= 180.0:
                                found["obliquity_deg"] = num
                                sources["obliquity_deg"] = "Wikipedia"
                        elif k in ("age",) and "age_years" not in found:
                            num = _parse_number(val_str)
                            low_v = val_str.lower()
                            if "gyr" in low_v or "billion" in low_v or num < 20:
                                num *= 1e9
                            elif "myr" in low_v or "million" in low_v:
                                num *= 1e6
                            found["age_years"] = num
                            sources["age_years"] = "Wikipedia"
                    except ValueError:
                        continue
    except Exception:
        pass
    return found, sources, detected_type, summary_text


def compute_color_from_physics(params: Dict[str, Any], object_type: str) -> str:
    """Derive a realistic hex color from temperature, composition, and atmosphere."""
    temp = float(params.get("surface_temp_k") or 288.0)
    water = float(params.get("comp_water_pct") or 0.0)
    atm = float(params.get("atmosphere_mass_kg") or 0.0)

    if object_type == "blackhole":
        return "#FF8C42"
    if object_type in ("star", "pulsar", "magnetar"):
        if temp >= 10000:
            return "#7AB8FF"
        if temp >= 7500:
            return "#CFE4FF"
        if temp >= 6000:
            return "#FFF4E8"
        if temp >= 5200:
            return "#FFD27D"
        if temp >= 3700:
            return "#FF9E5E"
        return "#FF5E42"
    if object_type == "gas_giant":
        if temp >= 900:
            return "#C94A38"
        if temp <= 120:
            return "#6CB4E8"
        return "#D8A86C"
    if temp >= 1100:
        return "#E85A2A"
    if temp <= 180:
        return "#B8D4EE"
    if water >= 20.0:
        return "#2E7CC4"
    if atm >= 1e17 and 200 <= temp <= 360:
        return "#4E8FD9"
    return "#A8886E"


def _compute_esi(radius_m: float, density: float, esc_v: float, temp_k: float) -> float:
    """Compute Earth Similarity Index (0 to 1)."""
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


def fill_and_estimate(
    partial: Dict[str, Any],
    sources: Dict[str, str],
    object_type: str,
) -> Dict[str, Any]:
    """Combine real values with physics calculations & type-based estimates."""
    defaults = TYPE_DEFAULTS.get(object_type, TYPE_DEFAULTS["planet"])
    params: Dict[str, Any] = {}
    meta: Dict[str, Dict[str, Any]] = {}

    for pdef in PARAM_DEFINITIONS:
        k = pdef["key"]
        if k in partial and partial[k] is not None and partial[k] != "":
            params[k] = partial[k]
            meta[k] = {"estimated": False, "source": sources.get(k, "Real Data")}
        else:
            val = defaults.get(k, 0.0 if pdef["type"] == "number" else (False if pdef["type"] == "toggle" else ""))
            params[k] = val
            meta[k] = {"estimated": True, "source": "Calculated" if pdef.get("calculated") else "Estimated*"}

    if not params.get("name"):
        params["name"] = "Custom Object"
        meta["name"] = {"estimated": True, "source": "Default*"}

    mass = max(float(params.get("mass_kg") or 0.0), 1.0)
    radius = max(float(params.get("radius_m") or 0.0), 1.0)

    if object_type == "blackhole" and mass > 0 and meta["radius_m"]["estimated"]:
        radius = (2.0 * G_CONST * mass) / (C_CONST ** 2)
        params["radius_m"] = radius
        meta["radius_m"] = {"estimated": True, "source": "Calculated (Schwarzschild)*"}

    if mass > 0 and radius > 0 and meta["density_kg_m3"]["estimated"]:
        vol = (4.0 / 3.0) * math.pi * (radius ** 3)
        params["density_kg_m3"] = mass / vol if vol > 0 else 5514.0
        meta["density_kg_m3"] = {"estimated": True, "source": "Calculated (M/V)*"}

    if object_type in ("star", "pulsar", "magnetar") and radius > 0 and meta["luminosity_w"]["estimated"]:
        temp = float(params.get("surface_temp_k") or 5778.0)
        params["luminosity_w"] = 4.0 * math.pi * (radius ** 2) * SIGMA_SB * (temp ** 4)
        meta["luminosity_w"] = {"estimated": True, "source": "Calculated (Stefan-Boltzmann)*"}

    if float(params.get("semi_major_axis_m") or 0.0) > 0 and meta["orbital_velocity_m_s"]["estimated"]:
        a = float(params["semi_major_axis_m"])
        params["orbital_velocity_m_s"] = math.sqrt((G_CONST * SOLAR_MASS_KG) / a)
        meta["orbital_velocity_m_s"] = {"estimated": True, "source": "Calculated (1 M☉ orbit)*"}

    # Calculated cumulative properties (matching Universe Sandbox)
    g_surf = (G_CONST * mass) / (radius ** 2)
    v_esc = math.sqrt((2.0 * G_CONST * mass) / radius)
    params["calculated_radius_m"] = radius
    params["volume_m3"] = (4.0 / 3.0) * math.pi * (radius ** 3)
    params["surface_gravity_m_s2"] = g_surf
    params["escape_velocity_m_s"] = v_esc
    params["earth_similarity"] = _compute_esi(radius, float(params["density_kg_m3"]), v_esc, float(params["surface_temp_k"]))
    a_orb = float(params.get("semi_major_axis_m") or 0.0)
    ecc_orb = min(max(float(params.get("eccentricity") or 0.0), 0.0), 0.99)
    params["pericenter_m"] = a_orb * (1.0 - ecc_orb)
    params["apocenter_m"] = a_orb * (1.0 + ecc_orb)
    if meta.get("average_temp_k", {}).get("estimated", True):
        params["average_temp_k"] = float(params.get("surface_temp_k") or 288.0)
    if meta.get("min_temp_k", {}).get("estimated", True):
        params["min_temp_k"] = max(float(params.get("surface_temp_k") or 288.0) * 0.85, 2.7)
    if meta.get("max_temp_k", {}).get("estimated", True):
        params["max_temp_k"] = float(params.get("surface_temp_k") or 288.0) * 1.15
    atm_mass = max(float(params.get("atmosphere_mass_kg") or 0.0), 0.0)
    p_surf = (atm_mass * g_surf) / (4.0 * math.pi * (radius ** 2))
    params["surface_pressure_pa"] = p_surf
    params["mass_air_column_kg_m2"] = atm_mass / (4.0 * math.pi * (radius ** 2))
    mmw = max(float(params.get("mean_molecular_weight") or 28.97), 1.0) * 1e-3  # kg/mol
    temp_k = max(float(params.get("surface_temp_k") or 288.0), 1.0)
    params["atm_density_kg_m3"] = (p_surf * mmw) / (8.31446 * temp_k) if atm_mass > 0 else 0.0
    params["atmosphere_scale_height_m"] = (8.31446 * temp_k) / (mmw * max(g_surf, 1e-6)) if atm_mass > 0 else 0.0
    params["speed_of_sound_m_s"] = math.sqrt(1.4 * 8.31446 * temp_k / mmw) if atm_mass > 0 else 0.0
    params["greenhouse_effect_k"] = round(temp_k * float(params.get("emissivity_ir") or 0.0) * 0.15, 2) if atm_mass > 0 else 0.0
    mag_g = float(params.get("magnetic_field_gauss") or 0.0)
    params["magnetosphere_size_m"] = radius * (1.0 + (mag_g / 0.31) ** 0.33 * 9.0) if mag_g > 0 else 0.0

    # Derive color from physics unless user explicitly set it
    if meta.get("color_hex", {}).get("estimated", True):
        params["color_hex"] = compute_color_from_physics(params, object_type)
        meta["color_hex"] = {"estimated": True, "source": "Calculated (Physics)*"}

    return {"object_type": object_type, "params": params, "meta": meta}


def _detect_type_from_name(name: str) -> Optional[str]:
    low = (name or "").lower()
    if "black hole" in low or "blackhole" in low or "sagittarius a" in low or "ton 618" in low or "m87*" in low or "cygnus x-1" in low:
        return "blackhole"
    if "magnetar" in low:
        return "magnetar"
    if "pulsar" in low or "neutron star" in low:
        return "pulsar"
    if "comet" in low or "halley" in low:
        return "comet"
    if "moon" in low or "phobos" in low or "europa" in low or "titan" in low or "ganymede" in low:
        return "moon"
    if "dwarf planet" in low or "asteroid" in low or "ceres" in low or "pluto" in low:
        return "sso"
    if "gas giant" in low or "jupiter" in low or "saturn" in low or "neptune" in low or "uranus" in low:
        return "gas_giant"
    if "star" in low or "sun" in low or "betelgeuse" in low or "sirius" in low or "rigel" in low:
        return "star"
    return None


KNOWN_OBJECTS: Dict[str, Tuple[str, Dict[str, Any]]] = {
    "sagittarius a*": ("blackhole", {
        "name": "Sagittarius A*",
        "description": "Supermassive black hole at the Galactic Center of the Milky Way (~4.297 million Solar masses).",
        "mass_kg": 4.297e6 * SOLAR_MASS_KG,
        "surface_temp_k": 2.7,
        "age_years": 1.3e10,
    }),
    "m87*": ("blackhole", {
        "name": "M87*",
        "description": "Supermassive black hole at the core of galaxy Messier 87 (~6.5 billion Solar masses).",
        "mass_kg": 6.5e9 * SOLAR_MASS_KG,
        "surface_temp_k": 2.7,
        "age_years": 1.3e10,
    }),
    "ton 618": ("blackhole", {
        "name": "TON 618",
        "description": "Ultramassive black hole powering a hyperluminous quasar (~66 billion Solar masses).",
        "mass_kg": 6.6e10 * SOLAR_MASS_KG,
        "surface_temp_k": 2.7,
    }),
    "cygnus x-1": ("blackhole", {
        "name": "Cygnus X-1",
        "description": "Galactic X-ray source and stellar-mass black hole (~21.2 Solar masses).",
        "mass_kg": 21.2 * SOLAR_MASS_KG,
        "surface_temp_k": 2.7,
    }),
    "crab pulsar": ("pulsar", {
        "name": "Crab Pulsar",
        "description": "Young neutron star in the Crab Nebula spinning ~30.2 times per second.",
        "mass_kg": 1.4 * SOLAR_MASS_KG,
        "radius_m": 10500.0,
        "surface_temp_k": 1.6e6,
        "rotation_period_hours": 0.033 / 3600.0,
        "magnetic_field_gauss": 3.8e12,
        "age_years": 970.0,
        "particle_jets": True,
    }),
    "betelgeuse": ("star", {
        "name": "Betelgeuse",
        "description": "Red supergiant star in Orion.",
        "mass_kg": 16.5 * SOLAR_MASS_KG,
        "radius_m": 764.0 * SOLAR_RADIUS_M,
        "surface_temp_k": 3600.0,
        "luminosity_w": 126000.0 * SOLAR_LUM_W,
        "age_years": 8.5e6,
    }),
    "moon": ("moon", {
        "name": "Moon",
        "description": "Earth's only natural satellite.",
        "mass_kg": 7.342e22,
        "radius_m": 1737400.0,
        "surface_temp_k": 220.0,
        "albedo": 0.12,
        "rotation_period_hours": 655.72,
        "orbital_period_days": 27.321,
        "semi_major_axis_m": 3.844e8,
        "eccentricity": 0.0549,
        "inclination_deg": 5.145,
        "tidally_locked": True,
        "age_years": 4.51e9,
    }),
    "earth": ("planet", {
        "name": "Earth",
        "description": "Third planet from the Sun.",
        "mass_kg": EARTH_MASS_KG,
        "radius_m": EARTH_RADIUS_M,
        "surface_temp_k": 288.0,
        "albedo": 0.306,
        "atmosphere_mass_kg": 5.148e18,
        "magnetic_field_gauss": 0.319,
        "obliquity_deg": 23.44,
        "rotation_period_hours": 23.9345,
        "semi_major_axis_m": AU_M,
        "eccentricity": 0.0167,
        "age_years": 4.54e9,
    }),
    "sun": ("star", {
        "name": "Sun",
        "description": "G-type main-sequence star at the center of the Solar System.",
        "mass_kg": SOLAR_MASS_KG,
        "radius_m": SOLAR_RADIUS_M,
        "surface_temp_k": 5778.0,
        "luminosity_w": SOLAR_LUM_W,
        "rotation_period_hours": 609.12,
        "age_years": 4.6e9,
    }),
}


def research_object(name: str, preferred_type: Optional[str] = None) -> Dict[str, Any]:
    """Research an object across free APIs + verified catalog and return populated parameters."""
    key_norm = name.strip().lower()
    if key_norm in KNOWN_OBJECTS:
        ktype, kdata = KNOWN_OBJECTS[key_norm]
        obj_type = preferred_type or ktype
        sources = {k: "Verified Astronomical Catalog" for k in kdata}
        result = fill_and_estimate(dict(kdata), sources, obj_type)
        result["summary"] = kdata.get("description", "")
        return result

    merged: Dict[str, Any] = {"name": name.strip()}
    sources: Dict[str, str] = {"name": "User Input"}
    detected_types: List[str] = []

    name_hint = _detect_type_from_name(name)
    if name_hint:
        detected_types.append(name_hint)

    # Query NASA Exoplanet Archive (skip if clearly black hole / pulsar / moon)
    if name_hint not in ("blackhole", "pulsar", "magnetar", "moon", "star"):
        nasa_p, nasa_s, nasa_t = _query_nasa_exoplanet(name)
        for k, v in nasa_p.items():
            merged[k] = v
            sources[k] = nasa_s[k]
        if nasa_t:
            detected_types.insert(0, nasa_t)

    if name_hint not in ("blackhole", "pulsar", "magnetar", "star"):
        jpl_p, jpl_s, jpl_t = _query_jpl_sbdb(name)
        for k, v in jpl_p.items():
            if k not in merged or k == "name":
                merged[k] = v
                sources[k] = jpl_s[k]
        if jpl_t:
            detected_types.append(jpl_t)

    wiki_p, wiki_s, wiki_t, summary = _query_wikipedia(name)
    for k, v in wiki_p.items():
        if k not in merged or k == "name":
            merged[k] = v
            sources[k] = wiki_s[k]
    if wiki_t:
        detected_types.insert(0, wiki_t)

    obj_type = preferred_type or (detected_types[0] if detected_types else "planet")
    result = fill_and_estimate(merged, sources, obj_type)
    result["summary"] = summary
    return result


def research_from_url(url: str, preferred_type: Optional[str] = None) -> Dict[str, Any]:
    """Fetch a web URL (Wikipedia or general page) and extract astronomical parameters."""
    from urllib.parse import unquote
    from text_parser import parse_raw_text

    u = (url or "").strip()
    m_wiki = re.search(r"wikipedia\.org/wiki/([^#?]+)", u, re.I)
    if m_wiki:
        title = unquote(m_wiki.group(1)).replace("_", " ")
        return research_object(title, preferred_type=preferred_type)

    r = requests.get(u, headers=HEADERS, timeout=10)
    r.raise_for_status()
    html = r.text
    title_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    page_title = re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else "URL Object"
    # Strip scripts/styles and tags
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    cleaned = re.sub(r"<[^>]+>", "\n", cleaned)
    parsed, sources = parse_raw_text(cleaned)
    if "name" not in parsed:
        parsed["name"] = page_title.split("-")[0].split("|")[0].strip()[:60]
        sources["name"] = "URL Title"
    obj_type = preferred_type or "planet"
    res = fill_and_estimate(parsed, sources, obj_type)
    res["summary"] = f"Fetched from URL: {u}"
    return res
