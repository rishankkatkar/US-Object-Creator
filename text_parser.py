"""Parse pasted raw astronomical text or tables into Universe Sandbox parameters."""

import re
from typing import Any, Dict, Tuple

EARTH_MASS_KG = 5.9722e24
JUPITER_MASS_KG = 1.89813e27
SOLAR_MASS_KG = 1.98847e30
EARTH_RADIUS_M = 6.371e6
JUPITER_RADIUS_M = 6.9911e7
SOLAR_RADIUS_M = 6.957e8
SOLAR_LUM_W = 3.828e26
AU_M = 1.495978707e11


def _parse_number(s: str) -> float:
    s = s.replace(",", "").replace("×10", "e").replace("x10", "e").replace("^", "")
    s = s.replace("−", "-").replace("–", "-")
    low = s.lower()
    mult = 1.0
    if "trillion" in low:
        mult = 1e12
    elif "billion" in low:
        mult = 1e9
    elif "million" in low:
        mult = 1e6
    m = re.search(r"([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*(?:[*×x]\s*10\s*([-+]?\d+))?", s)
    if not m:
        raise ValueError(f"No number in {s!r}")
    base = float(m.group(1))
    if m.group(2):
        base *= 10.0 ** int(m.group(2))
    return base * mult


def _convert_mass(val: float, unit: str) -> float:
    u = unit.lower().strip()
    if any(k in u for k in ("m☉", "msun", "solar mass", "suns", "m_sun", "m_\\odot", "\\odot", "m⊙")):
        return val * SOLAR_MASS_KG
    if any(k in u for k in ("mj", "m_j", "jupiter", "mjup")):
        return val * JUPITER_MASS_KG
    if any(k in u for k in ("m⊕", "m_earth", "earth", "mearth")):
        return val * EARTH_MASS_KG
    if "g" in u and "kg" not in u:
        return val * 1e-3
    if "t" == u or "tonne" in u:
        return val * 1000.0
    return val


def _convert_radius(val: float, unit: str, is_diameter: bool = False) -> float:
    u = unit.lower().strip()
    if any(k in u for k in ("r☉", "rsun", "solar rad", "suns")):
        r = val * SOLAR_RADIUS_M
    elif any(k in u for k in ("rj", "jupiter", "rjup")):
        r = val * JUPITER_RADIUS_M
    elif any(k in u for k in ("r⊕", "r_earth", "earth", "rearth")):
        r = val * EARTH_RADIUS_M
    elif "km" in u:
        r = val * 1000.0
    elif "au" in u:
        r = val * AU_M
    else:
        r = val
    return r / 2.0 if is_diameter else r


def _convert_temp(val: float, unit: str) -> float:
    u = unit.lower().strip()
    if "°c" in u or "celsius" in u or u == "c":
        return val + 273.15
    if "°f" in u or "fahrenheit" in u or u == "f":
        return (val - 32.0) * 5.0 / 9.0 + 273.15
    return val


def parse_raw_text(text: str) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """Extract space-object parameters from arbitrary pasted text.

    Returns (parsed_values, sources_map).
    """
    parsed: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    if not text or not text.strip():
        return parsed, sources

    lines = text.splitlines()
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()

        # Name
        m_name = re.match(r"^(?:name|object|body)\s*[:=\t]\s*(.+)$", line, re.I)
        if m_name and "name" not in parsed:
            parsed["name"] = m_name.group(1).strip()
            sources["name"] = "Pasted Text"
            continue

        # Mass
        if re.search(r"\bmass\b", low) and "mass_kg" not in parsed:
            m = re.search(r"([-+]?\d[\d,\.]*(?:[eE][-+]?\d+)?(?:\s*[*×x]\s*10\^?[-+]?\d+)?(?:\s*(?:million|billion|trillion))?)\s*(kg|g|tonnes?|m[_\s]?☉|m[_\s]?⊕|solar\s*mass(?:es)?|earth\s*mass(?:es)?|jupiter\s*mass(?:es)?|earths?|suns?|jupiters?|mjup|mearth|msun)?", line, re.I)
            if m:
                try:
                    val = _parse_number(m.group(1))
                    unit = m.group(2) or "kg"
                    parsed["mass_kg"] = _convert_mass(val, unit)
                    sources["mass_kg"] = "Pasted Text"
                except ValueError:
                    pass

        # Radius or Diameter
        if re.search(r"\b(?:mean\s+)?(?:radius|diameter)\b", low) and "radius_m" not in parsed:
            is_diam = "diameter" in low and "radius" not in low
            m = re.search(r"([-+]?\d[\d,\.]*(?:[eE][-+]?\d+)?(?:\s*[*×x]\s*10\^?[-+]?\d+)?)\s*(km|m|au|r[_\s]?☉|r[_\s]?⊕|solar\s*radi(?:us|i)|earth\s*radi(?:us|i)|jupiter\s*radi(?:us|i)|earths?|suns?|jupiters?)?", line, re.I)
            if m:
                try:
                    val = _parse_number(m.group(1))
                    unit = m.group(2) or ("km" if val < 1e6 else "m")
                    parsed["radius_m"] = _convert_radius(val, unit, is_diameter=is_diam)
                    sources["radius_m"] = "Pasted Text"
                except ValueError:
                    pass

        # Density
        if re.search(r"\bdensity\b", low) and "density_kg_m3" not in parsed:
            m = re.search(r"([-+]?\d[\d,\.]*(?:[eE][-+]?\d+)?)\s*(g/cm3|g/cm³|g\s*cm-3|kg/m3|kg/m³)?", line, re.I)
            if m:
                try:
                    val = _parse_number(m.group(1))
                    unit = (m.group(2) or "kg/m3").lower()
                    if "g/cm" in unit or "g cm" in unit:
                        val *= 1000.0
                    parsed["density_kg_m3"] = val
                    sources["density_kg_m3"] = "Pasted Text"
                except ValueError:
                    pass

        # Temperature
        if re.search(r"\b(?:surface\s+|effective\s+|equilibrium\s+)?temp(?:erature)?\b", low) and "surface_temp_k" not in parsed:
            m = re.search(r"([-+]?\d[\d,\.]*(?:[eE][-+]?\d+)?)\s*(k|kelvin|°c|celsius|°f|fahrenheit)?", line, re.I)
            if m:
                try:
                    val = _parse_number(m.group(1))
                    unit = m.group(2) or "K"
                    parsed["surface_temp_k"] = _convert_temp(val, unit)
                    sources["surface_temp_k"] = "Pasted Text"
                except ValueError:
                    pass

        # Luminosity
        if re.search(r"\bluminosity\b", low) and "luminosity_w" not in parsed:
            m = re.search(r"([-+]?\d[\d,\.]*(?:[eE][-+]?\d+)?(?:\s*[*×x]\s*10\^?[-+]?\d+)?)\s*(w|watts?|l[_\s]?☉|l[_\s]?sun|solar\s*luminosit(?:y|ies)|suns?)?", line, re.I)
            if m:
                try:
                    val = _parse_number(m.group(1))
                    unit = (m.group(2) or "W").lower()
                    if any(k in unit for k in ("l", "solar", "sun")):
                        val *= SOLAR_LUM_W
                    parsed["luminosity_w"] = val
                    sources["luminosity_w"] = "Pasted Text"
                except ValueError:
                    pass

        # Albedo
        if re.search(r"\balbedo\b", low) and "albedo" not in parsed:
            m = re.search(r"(0\.\d+|1\.0+)", line)
            if m:
                parsed["albedo"] = float(m.group(1))
                sources["albedo"] = "Pasted Text"

        # Rotation period
        if re.search(r"\b(?:rotation|sidereal\s+rotation)\b", low) and "rotation_period_hours" not in parsed:
            m = re.search(r"([-+]?\d[\d,\.]*)\s*(hours?|hrs?|h|days?|d)", line, re.I)
            if m:
                val = _parse_number(m.group(1))
                unit = m.group(2).lower()
                if unit.startswith("d"):
                    val *= 24.0
                parsed["rotation_period_hours"] = val
                sources["rotation_period_hours"] = "Pasted Text"

        # Age
        if re.search(r"\bage\b", low) and "age_years" not in parsed:
            m = re.search(r"([-+]?\d[\d,\.]*)\s*(gyr|billion\s*years?|myr|million\s*years?|years?|yr)", line, re.I)
            if m:
                val = _parse_number(m.group(1))
                unit = m.group(2).lower()
                if "gyr" in unit or "billion" in unit:
                    val *= 1e9
                elif "myr" in unit or "million" in unit:
                    val *= 1e6
                parsed["age_years"] = val
                sources["age_years"] = "Pasted Text"

    return parsed, sources
