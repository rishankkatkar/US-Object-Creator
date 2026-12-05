"""Parse pasted raw astronomical text, Wikipedia wikitext values, or tables into Universe Sandbox parameters."""

import html
import re
from typing import Any, Dict, Optional, Tuple

EARTH_MASS_KG = 5.9722e24
JUPITER_MASS_KG = 1.89813e27
SOLAR_MASS_KG = 1.98847e30
MOON_MASS_KG = 7.342e22
EARTH_RADIUS_M = 6.371e6
JUPITER_RADIUS_M = 6.9911e7
SOLAR_RADIUS_M = 6.957e8
SOLAR_LUM_W = 3.828e26
AU_M = 1.495978707e11
LIGHT_YEAR_M = 9.4607304725808e15
PARSEC_M = 3.08567758149137e16


def strip_markup(raw: str) -> str:
    """Clean Wikipedia wikitext, HTML tags, references, and formatting artifacts."""
    if not raw:
        return ""
    s = html.unescape(str(raw))
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.S)
    s = re.sub(r"<ref[^>]*>.*?</ref>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<ref[^/]*/>", " ", s, flags=re.I)
    # Convert 10<sup>12</sup> or x10<sup>-3</sup> into e12 / e-3 before stripping tags
    s = re.sub(r"(?:[×*x]\s*)?10\s*<sup>\s*([-+−]?\d+)\s*</sup>", r"e\1", s, flags=re.I)
    s = re.sub(r"<sup>\s*([-+−]?\d+)\s*</sup>", r"^\1", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)

    # Handle Wikipedia {{val|...}} templates carefully (pick main value, skip uncertainty)
    def _val_repl(m: re.Match) -> str:
        parts = [p.strip() for p in m.group(1).split("|")]
        num = ""
        exp = ""
        units = []
        for p in parts:
            low_p = p.lower()
            if low_p.startswith("e="):
                exp = p[2:].strip()
            elif low_p.startswith(("u=", "ul=")):
                units.append(p.split("=", 1)[1].strip())
            elif "=" in p:
                continue
            elif not num:
                num = p
        res = f"{num}e{exp}" if (num and exp) else num
        if units:
            res = f"{res} {' '.join(units)}"
        return res

    s = re.sub(r"\{\{\s*val\s*\|([^}]+)\}\}", _val_repl, s, flags=re.I)

    # Handle {{convert|value|unit|...}}
    def _conv_repl(m: re.Match) -> str:
        parts = [p.strip() for p in m.group(1).split("|") if "=" not in p]
        if len(parts) >= 2:
            # Handle range like {{convert|1.2|to|1.6|km}} or {{convert|1.2|-|1.6|km}}
            if len(parts) >= 4 and parts[1].lower() in ("to", "-", "–", "and"):
                return f"{parts[0]} {parts[3]}"
            return f"{parts[0]} {parts[1]}"
        return parts[0] if parts else ""

    s = re.sub(r"\{\{\s*convert\s*\|([^}]+)\}\}", _conv_repl, s, flags=re.I)
    s = re.sub(r"\{\{\s*e\s*\|\s*([^}]+)\s*\}\}", r"e\1", s, flags=re.I)
    s = re.sub(r"\{\{\s*(?:solar mass|m_sun|msun)\s*\|?\s*([^}]*)\}\}", r"\1 solar masses", s, flags=re.I)
    s = re.sub(r"\{\{\s*(?:solar radius|r_sun|rsun)\s*\|?\s*([^}]*)\}\}", r"\1 solar radii", s, flags=re.I)
    s = re.sub(r"\{\{\s*(?:solar luminosity|l_sun|lsun)\s*\|?\s*([^}]*)\}\}", r"\1 solar luminosities", s, flags=re.I)
    s = re.sub(r"\{\{\s*(?:earth mass|m_earth|mearth)\s*\|?\s*([^}]*)\}\}", r"\1 earth masses", s, flags=re.I)
    s = re.sub(r"\{\{\s*(?:earth radius|r_earth|rearth)\s*\|?\s*([^}]*)\}\}", r"\1 earth radii", s, flags=re.I)
    s = re.sub(r"\{\{\s*(?:jupiter mass|m_jupiter|mjup)\s*\|?\s*([^}]*)\}\}", r"\1 jupiter masses", s, flags=re.I)
    s = re.sub(r"\{\{\s*(?:jupiter radius|r_jupiter|rjup)\s*\|?\s*([^}]*)\}\}", r"\1 jupiter radii", s, flags=re.I)
    s = re.sub(r"\{\{[^}]*\}\}", " ", s)
    s = re.sub(r"\[\[([^\]|]+\|)?([^\]]+)\]\]", r"\2", s)
    s = s.replace("\xa0", " ").replace("&nbsp;", " ").replace("−", "-").replace("–", "-").replace("—", "-")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def _parse_number(s: str) -> float:
    """Parse standard, scientific, or text-scaled numbers without corrupting ranges or exponents."""
    cleaned = strip_markup(s)
    # Strip uncertainty suffixes like ± 0.05 or +/- 0.05 before matching
    cleaned = re.sub(r"(?:±|\+/-|\+|-?\s*\(\s*[+-]?\d+\s*\))\s*[\d.,eE+-]+", "", cleaned)
    cleaned = cleaned.replace(",", "")
    # Normalize 1.4 × 10^30 or 1.4*10^-3
    cleaned = re.sub(r"([0-9])\s*[*×x]\s*10\s*\^\s*([-+]?\d+)", r"\1e\2", cleaned, flags=re.I)
    cleaned = re.sub(r"([0-9])\s*[*×x]\s*10\s*([-+]?\d+)", r"\1e\2", cleaned, flags=re.I)
    cleaned = re.sub(r"\b10\s*\^\s*([-+]?\d+)", r"1e\1", cleaned)
    cleaned = cleaned.replace("^", "")

    low = cleaned.lower()
    mult = 1.0
    if re.search(r"\btrillion\b", low):
        mult = 1e12
    elif re.search(r"\bbillion\b", low):
        mult = 1e9
    elif re.search(r"\bmillion\b", low):
        mult = 1e6

    # Match first well-formed number (handling negative only when prefixing number, not as range dash)
    m = re.search(r"(?<![.\w])([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)", cleaned)
    if not m:
        raise ValueError(f"No number in {s!r}")
    return float(m.group(1)) * mult


def _first_unit_tail(unit: str) -> str:
    """Extract only the unit text belonging to the first numeric value, ignoring trailing alternates."""
    u = strip_markup(unit)
    u = re.sub(r"([0-9])\s*[*×x]\s*10\s*\^\s*([-+]?\d+)", r"\1e\2", u, flags=re.I)
    u = re.sub(r"([0-9])\s*[*×x]\s*10\s*([-+]?\d+)", r"\1e\2", u, flags=re.I)
    u = re.sub(r"(?:±|\+/-)\s*[\d.,eE+-]+", "", u)
    # Strip leading numeric expression if caller passed full value+unit string
    u = re.sub(r"^\s*[-+]?(?:\d[\d,]*\.?\d*|\.\d+)(?:[eE][-+]?\d+)?\s*(?:million|billion|trillion)?\s*", "", u, flags=re.I)
    # Truncate before any subsequent numeric value (e.g. 'kg 14.536 Earths' -> 'kg')
    m_next = re.search(r"\s+[-+]?\d", u)
    if m_next:
        u = u[:m_next.start()]
    return u.lower().strip()


def _convert_mass(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if any(k in u for k in ("m☉", "m⊙", "msun", "m_sun", "solar mass", "solar masses", "suns")):
        return val * SOLAR_MASS_KG
    if re.search(r"\b(m_?jup|m_?j|jupiter\s*mass(?:es)?|jupiters?)\b", u):
        return val * JUPITER_MASS_KG
    if re.search(r"\b(m_?earth|mearth|earth\s*mass(?:es)?|earths?)\b", u) or "m⊕" in u:
        return val * EARTH_MASS_KG
    if re.search(r"\b(m_?moon|lunar\s*mass(?:es)?|moons?)\b", u):
        return val * MOON_MASS_KG
    if re.search(r"\b(?:metric\s*)?tonnes?\b", u) or u.strip() == "t":
        return val * 1000.0
    if re.search(r"\bkg\b|kilograms?", u):
        return val
    if re.search(r"\b(?:g|grams?)\b", u):
        return val * 1e-3
    return val


def _convert_radius(val: float, unit: str, is_diameter: bool = False) -> float:
    u = _first_unit_tail(unit)
    if any(k in u for k in ("r☉", "r⊙", "rsun", "r_sun", "solar rad", "solar radii", "suns")):
        r = val * SOLAR_RADIUS_M
    elif re.search(r"\b(r_?jup|r_?j|jupiter\s*rad(?:ius|ii)?|jupiters?)\b", u):
        r = val * JUPITER_RADIUS_M
    elif re.search(r"\b(r_?earth|rearth|earth\s*rad(?:ius|ii)?|earths?)\b", u) or "r⊕" in u:
        r = val * EARTH_RADIUS_M
    elif re.search(r"\bpc|parsecs?\b", u):
        r = val * PARSEC_M
    elif re.search(r"\bly|light[- ]?years?\b", u):
        r = val * LIGHT_YEAR_M
    elif re.search(r"\bau\b", u):
        r = val * AU_M
    elif re.search(r"\be9\s*km\b", u):
        r = val * 1e12
    elif re.search(r"\be6\s*km\b", u):
        r = val * 1e9
    elif re.search(r"\be3\s*km\b", u):
        r = val * 1e6
    elif re.search(r"\bkm\b|kilometers?|kilometres?", u):
        r = val * 1000.0
    elif re.search(r"\bcm\b", u):
        r = val * 0.01
    elif re.search(r"\bmm\b", u):
        r = val * 0.001
    else:
        r = val
    return r / 2.0 if is_diameter else r


def _convert_temp(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if "°c" in u or "celsius" in u or re.search(r"\bc\b", u):
        return val + 273.15
    if "°f" in u or "fahrenheit" in u or re.search(r"\bf\b", u):
        return (val - 32.0) * 5.0 / 9.0 + 273.15
    return val


def _convert_time_hours(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if re.search(r"\b(?:ms|milliseconds?)\b", u):
        return (val * 1e-3) / 3600.0
    if re.search(r"\b(?:s|sec|seconds?)\b", u):
        return val / 3600.0
    if re.search(r"\b(?:min|minutes?)\b", u):
        return val / 60.0
    if re.search(r"\b(?:d|days?)\b", u):
        return val * 24.0
    if re.search(r"\b(?:yr|yrs|years?)\b", u):
        return val * 365.25 * 24.0
    return val


def _convert_time_days(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if re.search(r"\b(?:gyr|billion\s*years?)\b", u):
        return val * 1e9 * 365.25
    if re.search(r"\b(?:myr|million\s*years?)\b", u):
        return val * 1e6 * 365.25
    if re.search(r"\b(?:kyr|thousand\s*years?)\b", u):
        return val * 1e3 * 365.25
    if re.search(r"\b(?:yr|yrs|years?)\b", u):
        return val * 365.25
    if re.search(r"\b(?:h|hr|hrs|hours?)\b", u):
        return val / 24.0
    if re.search(r"\b(?:min|minutes?)\b", u):
        return val / 1440.0
    if re.search(r"\b(?:s|sec|seconds?)\b", u):
        return val / 86400.0
    return val


def _convert_age_years(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if re.search(r"\b(?:gyr|billion\s*years?)\b", u):
        return val * 1e9
    if re.search(r"\b(?:myr|million\s*years?)\b", u):
        return val * 1e6
    if re.search(r"\b(?:kyr|thousand\s*years?)\b", u):
        return val * 1e3
    return val


def _convert_luminosity_w(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if any(k in u for k in ("l☉", "l⊙", "lsun", "l_sun", "solar", "suns")):
        return val * SOLAR_LUM_W
    if "erg" in u:
        return val * 1e-7
    if "kw" in u:
        return val * 1e3
    if "mw" in u:
        return val * 1e6
    if "gw" in u:
        return val * 1e9
    return val


def _convert_magnetic_gauss(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if "µt" in u or "ut" in u or "microtesla" in u:
        return val * 1e-2
    if "mt" in u or "millitesla" in u:
        return val * 10.0
    if "nt" in u or "nanotesla" in u:
        return val * 1e-5
    if re.search(r"\b(?:t|tesla)\b", u):
        return val * 1e4
    return val


def _convert_density_kg_m3(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if "g/cm" in u or "g cm" in u or "g/cc" in u:
        return val * 1000.0
    return val


def _convert_velocity_m_s(val: float, unit: str) -> float:
    u = _first_unit_tail(unit)
    if "km/s" in u or "km s" in u:
        return val * 1000.0
    if "km/h" in u or "kph" in u:
        return val / 3.6
    return val


def parse_raw_text(text: str) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """Extract space-object parameters from arbitrary pasted text or tables.

    Returns (parsed_values, sources_map).
    """
    parsed: Dict[str, Any] = {}
    sources: Dict[str, str] = {}
    if not text or not text.strip():
        return parsed, sources

    num_pat = r"([-+]?(?:\d[\d,]*\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?:\s*[*×x]\s*10\^?[-+]?\d+)?(?:\s*(?:million|billion|trillion))?)"

    def _parse_line_bool(line_low: str) -> Optional[bool]:
        tail = line_low.split(":", 1)[-1].split("=", 1)[-1].strip()
        if re.search(r"\b(true|yes|on|1|enabled?)\b", tail):
            return True
        if re.search(r"\b(false|no|off|0|disabled?)\b", tail):
            return False
        return None

    for raw_line in text.splitlines():
        line = strip_markup(raw_line)
        if not line:
            continue
        low = line.lower()

        m_name = re.match(r"^(?:name|object|body)\s*[:=\t]\s*(.+)$", line, re.I)
        if m_name and "name" not in parsed:
            parsed["name"] = m_name.group(1).strip()
            sources["name"] = "Pasted Text"
            continue

        m_desc = re.match(r"^(?:description|desc|notes)\s*[:=\t]\s*(.+)$", line, re.I)
        if m_desc and "description" not in parsed:
            parsed["description"] = m_desc.group(1).strip()
            sources["description"] = "Pasted Text"
            continue

        if re.search(r"\b(?:central|parent|host|star)\s+mass\b", low) and "host_mass_kg" not in parsed:
            m = re.search(num_pat + r"\s*(kg|g|tonnes?|m[_\s]?☉|m[_\s]?⊙|m[_\s]?⊕|m[_\s]?sun|m[_\s]?earth|m[_\s]?jup|solar\s*mass(?:es)?|earth\s*mass(?:es)?|jupiter\s*mass(?:es)?|earths?|suns?|jupiters?)?", line, re.I)
            if m:
                try:
                    parsed["host_mass_kg"] = _convert_mass(_parse_number(m.group(1)), m.group(2) or "kg")
                    sources["host_mass_kg"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:atmosphere|atmospheric)\s+mass\b", low) and "atmosphere_mass_kg" not in parsed:
            m = re.search(num_pat + r"\s*(kg|g|tonnes?|earth\s*atm|mars\s*atm|earths?)?", line, re.I)
            if m:
                try:
                    val = _parse_number(m.group(1))
                    unit = (m.group(2) or "kg").lower()
                    if "earth atm" in unit:
                        val *= 5.148e18
                    elif "mars atm" in unit:
                        val *= 2.5e16
                    else:
                        val = _convert_mass(val, unit)
                    parsed["atmosphere_mass_kg"] = val
                    sources["atmosphere_mass_kg"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\bmass\b", low) and not any(x in low for x in ("atmosphere", "atmospheric", "molar", "column", "air", "central", "parent", "host", "star mass", "loss")) and "mass_kg" not in parsed:
            m = re.search(
                num_pat + r"\s*(kg|g|tonnes?|m[_\s]?☉|m[_\s]?⊙|m[_\s]?⊕|m[_\s]?sun|m[_\s]?earth|m[_\s]?jup|m[_\s]?moon|solar\s*mass(?:es)?|earth\s*mass(?:es)?|jupiter\s*mass(?:es)?|earths?|suns?|jupiters?|moons?|msun|mearth|mjup)?",
                line, re.I,
            )
            if m:
                try:
                    parsed["mass_kg"] = _convert_mass(_parse_number(m.group(1)), m.group(2) or "kg")
                    sources["mass_kg"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:mean\s+|equatorial\s+)?(?:radius|diameter)\b", low) and "radius_m" not in parsed:
            is_diam = "diameter" in low and "radius" not in low
            m = re.search(
                num_pat + r"\s*(km|m|au|pc|ly|r[_\s]?☉|r[_\s]?⊙|r[_\s]?⊕|r[_\s]?sun|r[_\s]?earth|r[_\s]?jup|solar\s*radi(?:us|i)|earth\s*radi(?:us|i)|jupiter\s*radi(?:us|i)|earths?|suns?|jupiters?)?",
                line, re.I,
            )
            if m:
                try:
                    val = _parse_number(m.group(1))
                    unit = m.group(2) or ("km" if val < 1e6 else "m")
                    parsed["radius_m"] = _convert_radius(val, unit, is_diameter=is_diam)
                    sources["radius_m"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\bdensity\b", low) and "atmosphere" not in low and "density_kg_m3" not in parsed:
            m = re.search(num_pat + r"\s*(g/cm3|g/cm³|g\s*cm-3|g/cc|kg/m3|kg/m³)?", line, re.I)
            if m:
                try:
                    parsed["density_kg_m3"] = _convert_density_kg_m3(_parse_number(m.group(1)), m.group(2) or "kg/m3")
                    sources["density_kg_m3"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:min|minimum)\s+temp(?:erature)?\b", low) and "min_temp_k" not in parsed:
            m = re.search(num_pat + r"\s*(k|kelvin|°c|celsius|°f|fahrenheit)?", line, re.I)
            if m:
                try:
                    parsed["min_temp_k"] = _convert_temp(_parse_number(m.group(1)), m.group(2) or "K")
                    sources["min_temp_k"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:max|maximum)\s+temp(?:erature)?\b", low) and "max_temp_k" not in parsed:
            m = re.search(num_pat + r"\s*(k|kelvin|°c|celsius|°f|fahrenheit)?", line, re.I)
            if m:
                try:
                    parsed["max_temp_k"] = _convert_temp(_parse_number(m.group(1)), m.group(2) or "K")
                    sources["max_temp_k"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\baverage\s+temp(?:erature)?\b", low) and "avg_temp_k" not in parsed:
            m = re.search(num_pat + r"\s*(k|kelvin|°c|celsius|°f|fahrenheit)?", line, re.I)
            if m:
                try:
                    parsed["avg_temp_k"] = _convert_temp(_parse_number(m.group(1)), m.group(2) or "K")
                    sources["avg_temp_k"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:surface\s+|effective\s+|equilibrium\s+|mean\s+)?temp(?:erature)?\b", low) and not any(w in low for w in ("min", "max", "stabilize", "average")) and "surface_temp_k" not in parsed:
            m = re.search(num_pat + r"\s*(k|kelvin|°c|celsius|°f|fahrenheit)?", line, re.I)
            if m:
                try:
                    parsed["surface_temp_k"] = _convert_temp(_parse_number(m.group(1)), m.group(2) or "K")
                    sources["surface_temp_k"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\bluminosity\b", low) and "luminosity_w" not in parsed:
            m = re.search(num_pat + r"\s*(erg/s|mw|gw|kw|w|watts?|l[_\s]?☉|l[_\s]?⊙|l[_\s]?sun|solar\s*luminosit(?:y|ies)|suns?)?", line, re.I)
            if m:
                try:
                    parsed["luminosity_w"] = _convert_luminosity_w(_parse_number(m.group(1)), m.group(2) or "W")
                    sources["luminosity_w"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\balbedo\b", low) and "albedo" not in parsed:
            m = re.search(r"\b(0(?:\.\d+)?|1(?:\.0+)?)\b", line)
            if m:
                parsed["albedo"] = float(m.group(1))
                sources["albedo"] = "Pasted Text"

        if (re.search(r"\b(?:rotation|sidereal\s+rotation|spin|pulse)(?:\s+period)?\b", low) or (re.search(r"\bperiod\b", low) and "orbital" not in low)) and "lock" not in low and "rotation_period_hours" not in parsed:
            m = re.search(num_pat + r"\s*(ms|milliseconds?|s|sec|seconds?|min|minutes?|hours?|hrs?|h|days?|d|yr|years?)", line, re.I)
            if m:
                try:
                    unit_tok = m.group(2).lower()
                    if "days" in unit_tok or unit_tok == "d" or "yr" in unit_tok or "year" in unit_tok:
                        if re.search(r"\b(?:rotation|sidereal|spin)\b", low):
                            parsed["rotation_period_hours"] = _convert_time_hours(_parse_number(m.group(1)), m.group(2))
                            sources["rotation_period_hours"] = "Pasted Text"
                    else:
                        parsed["rotation_period_hours"] = _convert_time_hours(_parse_number(m.group(1)), m.group(2))
                        sources["rotation_period_hours"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\borbital\s+period\b", low) and "orbital_period_days" not in parsed:
            m = re.search(num_pat + r"\s*(s|sec|seconds?|min|minutes?|hours?|hrs?|h|days?|d|yr|yrs|years?)", line, re.I)
            if m:
                try:
                    parsed["orbital_period_days"] = _convert_time_days(_parse_number(m.group(1)), m.group(2))
                    sources["orbital_period_days"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:orbital\s+(?:speed|velocity))\b", low) and "orbital_velocity_m_s" not in parsed:
            m = re.search(num_pat + r"\s*(km/s|m/s|km/h|kph)?", line, re.I)
            if m:
                try:
                    parsed["orbital_velocity_m_s"] = _convert_velocity_m_s(_parse_number(m.group(1)), m.group(2) or "m/s")
                    sources["orbital_velocity_m_s"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:semi[- ]?major\s+axis|orbital\s+distance)\b", low) and "semi_major_axis_m" not in parsed:
            m = re.search(num_pat + r"\s*(au|km|m|ly|pc)", line, re.I)
            if m:
                try:
                    parsed["semi_major_axis_m"] = _convert_radius(_parse_number(m.group(1)), m.group(2) or "AU")
                    sources["semi_major_axis_m"] = "Pasted Text"
                except ValueError:
                    pass

        for axis_key, pat in (
            ("pos_x_m", r"\b(?:position(?:\s+vector)?|pos)\s*x\b"),
            ("pos_y_m", r"\b(?:position(?:\s+vector)?|pos)\s*y\b"),
            ("pos_z_m", r"\b(?:position(?:\s+vector)?|pos)\s*z\b"),
        ):
            if re.search(pat, low) and axis_key not in parsed:
                m = re.search(num_pat + r"\s*(au|km|m|ly|pc)?", line.split(":", 1)[-1], re.I)
                if m:
                    try:
                        parsed[axis_key] = _convert_radius(_parse_number(m.group(1)), m.group(2) or "m")
                        sources[axis_key] = "Pasted Text"
                    except ValueError:
                        pass

        for vaxis_key, pat in (
            ("vel_x_m_s", r"\b(?:velocity(?:\s+vector)?|vel)\s*x\b"),
            ("vel_y_m_s", r"\b(?:velocity(?:\s+vector)?|vel)\s*y\b"),
            ("vel_z_m_s", r"\b(?:velocity(?:\s+vector)?|vel)\s*z\b"),
        ):
            if re.search(pat, low) and vaxis_key not in parsed:
                m = re.search(num_pat + r"\s*(km/s|m/s|km/h)?", line.split(":", 1)[-1], re.I)
                if m:
                    try:
                        parsed[vaxis_key] = _convert_velocity_m_s(_parse_number(m.group(1)), m.group(2) or "m/s")
                        sources[vaxis_key] = "Pasted Text"
                    except ValueError:
                        pass

        if re.search(r"\beccentricity\b", low) and "eccentricity" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1] if ":" in line else line)
            if m:
                try:
                    val = _parse_number(m.group(1))
                    if 0.0 <= val < 10.0:
                        parsed["eccentricity"] = val
                        sources["eccentricity"] = "Pasted Text"
                except ValueError:
                    pass

        for deg_key, pat, lo, hi in (
            ("inclination_deg", r"\binclination\b", -180.0, 180.0),
            ("arg_pericenter_deg", r"\b(?:argument\s+of\s+(?:pericenter|periapsis|perihelion)|arg\s+pericenter)\b", -360.0, 360.0),
            ("long_asc_node_deg", r"\b(?:longitude\s+of\s+(?:the\s+)?ascending\s+node|asc\.?\s*node)\b", -360.0, 360.0),
            ("true_anomaly_deg", r"\btrue\s+anomaly\b", -360.0, 360.0),
            ("mean_anomaly_deg", r"\bmean\s+anomaly\b", -360.0, 360.0),
            ("arg_obliquity_deg", r"\bargument\s+of\s+obliquity\b", -360.0, 360.0),
            ("obliquity_deg", r"\b(?:obliquity|axial\s+tilt)\b", -180.0, 180.0),
            ("yaw_deg", r"\byaw\b", -360.0, 360.0),
            ("mag_pole_angle_deg", r"\b(?:magnetic\s*pole\s*angle|mag\s*pole\s*angle)\b", -180.0, 180.0),
        ):
            if re.search(pat, low) and deg_key not in parsed:
                if deg_key == "obliquity_deg" and "argument" in low:
                    continue
                m = re.search(num_pat, line.split(":", 1)[-1] if ":" in line else line)
                if m:
                    try:
                        val = _parse_number(m.group(1))
                        if lo <= val <= hi:
                            parsed[deg_key] = val
                            sources[deg_key] = "Pasted Text"
                    except ValueError:
                        pass

        if re.search(r"\bmagnetic\s*(?:field)?\b", low) and not any(x in low for x in ("pole", "angle", "axis", "show")) and "magnetic_field_gauss" not in parsed:
            m = re.search(num_pat + r"\s*(gauss|g|µt|ut|mt|nt|tesla|t)?", line, re.I)
            if m:
                try:
                    parsed["magnetic_field_gauss"] = _convert_magnetic_gauss(_parse_number(m.group(1)), m.group(2) or "G")
                    sources["magnetic_field_gauss"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\bage\b", low) and "age_years" not in parsed:
            m = re.search(num_pat + r"\s*(gyr|billion\s*years?|myr|million\s*years?|kyr|thousand\s*years?|years?|yrs?)", line, re.I)
            if m:
                try:
                    parsed["age_years"] = _convert_age_years(_parse_number(m.group(1)), m.group(2))
                    sources["age_years"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\bmean\s+molecular\s+weight\b", low) and "mean_molecular_weight" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1])
            if m:
                try:
                    parsed["mean_molecular_weight"] = _parse_number(m.group(1))
                    sources["mean_molecular_weight"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\bdegrees\s+of\s+freedom\b", low) and "degrees_of_freedom" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1])
            if m:
                try:
                    parsed["degrees_of_freedom"] = int(round(_parse_number(m.group(1))))
                    sources["degrees_of_freedom"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\bspecific\s+heat\b", low) and "specific_heat_cp" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1])
            if m:
                try:
                    parsed["specific_heat_cp"] = _parse_number(m.group(1))
                    sources["specific_heat_cp"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\blapse\s+rate\b", low) and "lapse_rate_k_m" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1])
            if m:
                try:
                    parsed["lapse_rate_k_m"] = _parse_number(m.group(1))
                    sources["lapse_rate_k_m"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:atm\.?|atmosphere)\s+height\s+multiplier\b", low) and "atm_height_multiplier" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1])
            if m:
                try:
                    parsed["atm_height_multiplier"] = _parse_number(m.group(1))
                    sources["atm_height_multiplier"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\batmosphere\s+layers\b", low) and "atmosphere_layers" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1])
            if m:
                try:
                    parsed["atmosphere_layers"] = int(round(_parse_number(m.group(1))))
                    sources["atmosphere_layers"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\b(?:infrared\s+)?emissivity\b", low) and "emissivity_ir" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1])
            if m:
                try:
                    parsed["emissivity_ir"] = _parse_number(m.group(1))
                    sources["emissivity_ir"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\belevation\s+span(?:\s+ratio)?\b", low) and "elevation_span_ratio" not in parsed:
            m = re.search(num_pat, line.split(":", 1)[-1])
            if m:
                try:
                    parsed["elevation_span_ratio"] = _parse_number(m.group(1))
                    sources["elevation_span_ratio"] = "Pasted Text"
                except ValueError:
                    pass

        if re.search(r"\bsea\s+level\b", low) and "sea_level_m" not in parsed:
            m = re.search(num_pat + r"\s*(km|m)?", line.split(":", 1)[-1], re.I)
            if m:
                try:
                    parsed["sea_level_m"] = _convert_radius(_parse_number(m.group(1)), m.group(2) or "m")
                    sources["sea_level_m"] = "Pasted Text"
                except ValueError:
                    pass

        for pct_key, pat in (
            ("atm_opacity_pct", r"\b(?:atmosphere|atm\.?)\s+opacity\b"),
            ("cloud_coverage", r"\bcloud\s+coverage\b"),
            ("cloud_opacity", r"\bcloud\s+opacity\b"),
            ("comp_iron_pct", r"\biron\b"),
            ("comp_silicate_pct", r"\b(?:silicate|rock)\b"),
            ("comp_water_pct", r"\bwater(?:\s*\(h2o\))?\b"),
            ("comp_gas_pct", r"\bhydrogen(?:\s*\(h2\))?\b"),
            ("comp_helium_pct", r"\bhelium\b"),
            ("comp_co2_pct", r"\b(?:carbon\s+dioxide|co2)\b"),
            ("comp_nitrogen_pct", r"\bnitrogen\b"),
            ("comp_oxygen_pct", r"\boxygen\b"),
            ("comp_methane_pct", r"\bmethane\b"),
            ("comp_so2_pct", r"\b(?:sulfur\s+dioxide|so2)\b"),
            ("comp_argon_pct", r"\bargon\b"),
            ("comp_ammonia_pct", r"\bammonia\b"),
            ("comp_degenerate_pct", r"\bdegenerate\s+matter\b"),
        ):
            if re.search(pat, low) and pct_key not in parsed and not any(w in low for w in ("show", "use ", "layer", "transfer", "hide")):
                m = re.search(num_pat, line.split(":", 1)[-1] if ":" in line else line)
                if m:
                    try:
                        parsed[pct_key] = _parse_number(m.group(1))
                        sources[pct_key] = "Pasted Text"
                    except ValueError:
                        pass

        for tog_key, pat in (
            ("simulate_radius", r"\bsimulate\s+radius\b"),
            ("tidally_locked", r"\btidally\s+lock(?:ed)?\b"),
            ("lock_rotation", r"\block\s+rotation\b"),
            ("show_magnetosphere", r"\bshow\s+magnetosphere\b"),
            ("show_magnetic_axis", r"\bshow\s+magnetic\s+axis\b"),
            ("particle_jets", r"\bparticle\s+jets\b"),
            ("use_custom_color", r"\b(?:apply\s+custom\s+tint|use\s+custom\s+color)\b"),
            ("show_elevation_map", r"\bshow\s+elevation\s+map\b"),
            ("exaggerated_terrain", r"\bexaggerated\s+terrain\b"),
            ("stabilize_temp", r"\bstabilize\s+temp(?:erature)?\b"),
            ("hide_atm_surface_lock", r"\bhide\s+atm(?:\.|osphere)?\s+on\s+surface\s+lock\b"),
            ("hide_clouds_surface_lock", r"\bhide\s+clouds\s+on\s+surface\s+lock\b"),
            ("grav_lensing", r"\bgravitational\s+lens(?:ing)?\b"),
            ("show_atmosphere", r"\bshow\s+atmosphere\b"),
            ("show_clouds", r"\bshow\s+clouds\b"),
            ("use_water", r"\b(?:liquid\s+water\s+layer|use\s+water)\b"),
            ("use_ice", r"\b(?:ice\s+layer|use\s+ice)\b"),
            ("use_snow", r"\b(?:snow\s+layer|use\s+snow)\b"),
            ("use_vegetation", r"\b(?:vegetation\s+layer|use\s+vegetation)\b"),
            ("use_city_lights", r"\bcity\s+lights\b"),
            ("heat_glow", r"\bheat\s+glow\b"),
            ("show_trail", r"\bshow\s+trail\b"),
        ):
            if re.search(pat, low) and tog_key not in parsed:
                bv = _parse_line_bool(low)
                if bv is not None:
                    parsed[tog_key] = bv
                    sources[tog_key] = "Pasted Text"

    return parsed, sources

