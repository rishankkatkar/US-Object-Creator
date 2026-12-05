"""100% free built-in real-time Smart Chat assistant and trust-preserving state engine."""

import re
from typing import Any, Dict, List, Optional, Tuple

from researcher import (
    ALL_OBJECT_TYPES,
    HIDDEN_BY_TYPE,
    PARAM_DEFINITIONS,
    _detect_type_from_name,
    fill_and_estimate,
    generate_imaginary_object,
    generate_imaginary_system,
    research_from_url,
    research_object,
    research_system,
)
from text_parser import (
    SOLAR_LUM_W,
    SOLAR_MASS_KG,
    _convert_age_years,
    _convert_density_kg_m3,
    _convert_luminosity_w,
    _convert_magnetic_gauss,
    _convert_mass,
    _convert_radius,
    _convert_temp,
    _convert_time_days,
    _convert_time_hours,
    _convert_velocity_m_s,
    _parse_number,
    parse_raw_text,
)

PARAM_ALIASES: Dict[str, str] = {
    "name": "name",
    "description": "description",
    "desc": "description",
    "color": "color_hex",
    "primary color": "color_hex",
    "custom tint": "use_custom_color",
    "apply custom tint": "use_custom_color",
    "mass": "mass_kg",
    "radius": "radius_m",
    "size": "radius_m",
    "calculated radius": "calc_radius_m",
    "simulate radius": "simulate_radius",
    "sim radius": "simulate_radius",
    "density": "density_kg_m3",
    "age": "age_years",
    "avg temp": "avg_temp_k",
    "average temperature": "avg_temp_k",
    "average temp": "avg_temp_k",
    "temp": "surface_temp_k",
    "temperature": "surface_temp_k",
    "surface temperature": "surface_temp_k",
    "min temp": "min_temp_k",
    "min temperature": "min_temp_k",
    "max temp": "max_temp_k",
    "max temperature": "max_temp_k",
    "albedo": "albedo",
    "average albedo": "albedo",
    "luminosity": "luminosity_w",
    "brightness": "luminosity_w",
    "pos x": "pos_x_m",
    "position x": "pos_x_m",
    "pos y": "pos_y_m",
    "position y": "pos_y_m",
    "pos z": "pos_z_m",
    "position z": "pos_z_m",
    "vel x": "vel_x_m_s",
    "velocity x": "vel_x_m_s",
    "vel y": "vel_y_m_s",
    "velocity y": "vel_y_m_s",
    "vel z": "vel_z_m_s",
    "velocity z": "vel_z_m_s",
    "host mass": "host_mass_kg",
    "central mass": "host_mass_kg",
    "parent mass": "host_mass_kg",
    "star mass": "host_mass_kg",
    "distance": "semi_major_axis_m",
    "semi major axis": "semi_major_axis_m",
    "semi-major axis": "semi_major_axis_m",
    "orbit": "semi_major_axis_m",
    "orbital period": "orbital_period_days",
    "period": "orbital_period_days",
    "year": "orbital_period_days",
    "eccentricity": "eccentricity",
    "inclination": "inclination_deg",
    "arg pericenter": "arg_pericenter_deg",
    "argument of pericenter": "arg_pericenter_deg",
    "ascending node": "long_asc_node_deg",
    "longitude of ascending node": "long_asc_node_deg",
    "obliquity": "obliquity_deg",
    "tilt": "obliquity_deg",
    "axial tilt": "obliquity_deg",
    "argument of obliquity": "arg_obliquity_deg",
    "yaw": "yaw_deg",
    "true anomaly": "true_anomaly_deg",
    "mean anomaly": "mean_anomaly_deg",
    "velocity": "orbital_velocity_m_s",
    "orbital speed": "orbital_velocity_m_s",
    "orbital velocity": "orbital_velocity_m_s",
    "rotation": "rotation_period_hours",
    "rotation period": "rotation_period_hours",
    "rotational period": "rotation_period_hours",
    "spin": "rotation_period_hours",
    "spin period": "rotation_period_hours",
    "day": "rotation_period_hours",
    "atmosphere": "atmosphere_mass_kg",
    "atmosphere mass": "atmosphere_mass_kg",
    "mean molecular weight": "mean_molecular_weight",
    "degrees of freedom": "degrees_of_freedom",
    "specific heat": "specific_heat_cp",
    "lapse rate": "lapse_rate_k_m",
    "atmosphere height": "atm_height_multiplier",
    "atmosphere layers": "atmosphere_layers",
    "atmosphere opacity": "atm_opacity_pct",
    "emissivity": "emissivity_ir",
    "infrared emissivity": "emissivity_ir",
    "magnetic": "magnetic_field_gauss",
    "magnetic field": "magnetic_field_gauss",
    "mag angle": "mag_pole_angle_deg",
    "magnetic angle": "mag_pole_angle_deg",
    "magnetic pole angle": "mag_pole_angle_deg",
    "pole angle": "mag_pole_angle_deg",
    "show magnetosphere": "show_magnetosphere",
    "show magnetic axis": "show_magnetic_axis",
    "jets": "particle_jets",
    "particle jets": "particle_jets",
    "pulsar beams": "particle_jets",
    "tidally locked": "tidally_locked",
    "tidally lock": "tidally_locked",
    "tidal lock": "tidally_locked",
    "lock rotation": "lock_rotation",
    "elevation span": "elevation_span_ratio",
    "show elevation map": "show_elevation_map",
    "exaggerated terrain": "exaggerated_terrain",
    "sea level": "sea_level_m",
    "stabilize temp": "stabilize_temp",
    "stabilize temperature": "stabilize_temp",
    "cloud coverage": "cloud_coverage",
    "cloud opacity": "cloud_opacity",
    "show atmosphere": "show_atmosphere",
    "show clouds": "show_clouds",
    "use water": "use_water",
    "liquid water": "use_water",
    "use ice": "use_ice",
    "use snow": "use_snow",
    "use vegetation": "use_vegetation",
    "city lights": "use_city_lights",
    "heat glow": "heat_glow",
    "show trail": "show_trail",
    "gravitational lens": "grav_lensing",
    "gravity": "sim_gravity",
    "target sim speed": "sim_target_speed",
    "iron": "comp_iron_pct",
    "silicate": "comp_silicate_pct",
    "rock": "comp_silicate_pct",
    "water": "comp_water_pct",
    "hydrogen": "comp_gas_pct",
    "gas": "comp_gas_pct",
    "helium": "comp_helium_pct",
    "co2": "comp_co2_pct",
    "nitrogen": "comp_nitrogen_pct",
    "oxygen": "comp_oxygen_pct",
    "methane": "comp_methane_pct",
    "so2": "comp_so2_pct",
    "sulfur dioxide": "comp_so2_pct",
    "argon": "comp_argon_pct",
    "ammonia": "comp_ammonia_pct",
    "degenerate": "comp_degenerate_pct",
    "degenerate matter": "comp_degenerate_pct",
}

TYPE_ALIASES: Dict[str, str] = {
    "gas": "gas_giant",
    "gas_giant": "gas_giant",
    "ice_giant": "ice_giant",
    "ocean": "ocean_planet",
    "ocean_planet": "ocean_planet",
    "lava": "lava_planet",
    "lava_planet": "lava_planet",
    "black_hole": "blackhole",
    "blackhole": "blackhole",
    "asteroid": "sso",
    "dwarf_planet": "dwarf_planet",
    "sso": "sso",
    "neutron_star": "pulsar",
    "neutron": "pulsar",
    "pulsar": "pulsar",
    "magnetar": "magnetar",
    "star": "star",
    "red_dwarf": "red_dwarf",
    "white_dwarf": "white_dwarf",
    "brown_dwarf": "brown_dwarf",
    "nebula": "nebula",
    "galaxy": "galaxy",
    "planet": "planet",
    "moon": "moon",
    "comet": "comet",
    "spacecraft": "hso",
    "hso": "hso",
}

VALID_TYPES = set(ALL_OBJECT_TYPES)


def recompute_state_preserving_trust(
    state: Dict[str, Any],
    new_type: Optional[str] = None,
    updates: Optional[Dict[str, Any]] = None,
    update_source: str = "User Edited",
    update_trust: str = "user",
    drop_keys: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Rebuild state via fill_and_estimate without discarding user edits, live URLs, or trust tiers."""
    old_params = state.get("params") or {}
    old_meta = state.get("meta") or {}
    old_type = state.get("object_type") or "planet"
    target_type = new_type or old_type
    type_changed = target_type != old_type
    hidden_target = set(HIDDEN_BY_TYPE.get(target_type, []))
    drops = set(drop_keys or [])

    kept_params: Dict[str, Any] = {}
    kept_sources: Dict[str, str] = {}
    kept_urls: Dict[str, str] = {}
    kept_trusts: Dict[str, str] = {}

    for k, val in old_params.items():
        if k in drops:
            continue
        m = old_meta.get(k) or {}
        t = m.get("trust")
        # Compatibility fallback if caller passed legacy estimated flag
        if not t:
            t = "assumed" if m.get("estimated", True) else "verified"

        if t in ("user", "verified", "unverified_live"):
            # On type switch, allow new type's clean defaults for parameters hidden on target type
            # unless the user explicitly locked that field themselves.
            if type_changed and k in hidden_target and t != "user":
                continue
            # On type switch, don't carry non-user assumed/planetary composition if switching between radically different regimes
            if type_changed and k.startswith("comp_") and t != "user":
                continue
            kept_params[k] = val
            kept_sources[k] = m.get("source") or "User Edited"
            if m.get("source_url"):
                kept_urls[k] = m["source_url"]
            kept_trusts[k] = "verified" if t == "unverified_live" else t  # re-evaluated by validate_plausibility

    if updates:
        for uk, uval in updates.items():
            kept_params[uk] = uval
            kept_sources[uk] = update_source
            kept_trusts[uk] = update_trust
            kept_urls.pop(uk, None)

    rebuilt = fill_and_estimate(
        kept_params,
        kept_sources,
        target_type,
        source_urls=kept_urls,
        trust_overrides=kept_trusts,
        fetch_mode=state.get("fetch_mode") or "live",
    )
    if state.get("summary") and not type_changed:
        rebuilt["summary"] = state["summary"]
    else:
        rebuilt["summary"] = rebuilt["params"].get("description") or f"{target_type.replace('_', ' ').title()}: {rebuilt['params']['name']}"
    return rebuilt


def _trust_summary_counts(meta: Dict[str, Dict[str, Any]]) -> Dict[str, int]:
    counts = {"user": 0, "verified": 0, "unverified_live": 0, "calculated": 0, "assumed": 0}
    for m in meta.values():
        t = m.get("trust") or ("assumed" if m.get("estimated", True) else "verified")
        if t in counts:
            counts[t] += 1
        else:
            counts["assumed"] += 1
    return counts


def _format_research_reply(new_state: Dict[str, Any], prefix: str = "Researched") -> str:
    c = _trust_summary_counts(new_state.get("meta") or {})
    mode = (new_state.get("fetch_mode") or "live").upper()
    warns = new_state.get("plausibility_warnings") or []
    lines = [
        f"{prefix} **{new_state['params']['name']}** (`{new_state['object_type']}`, fetch: **{mode}**).",
        f"Verified Live: **{c['verified']}** | User: **{c['user']}** | Calc: **{c['calculated']}** | Unverified: **{c['unverified_live']}** | Assumed: **{c['assumed']}**.",
    ]
    if warns:
        lines.append(f"⚠️ Plausibility check flagged {len(warns)} field(s): {warns[0]}")
    if mode == "OFFLINE":
        lines.append("⚠️ Live APIs unreachable — offline fallback / assumed defaults used (NOT marked Verified).")
    return "\n".join(lines)


def _extract_user_locked(state: Dict[str, Any]) -> Dict[str, Tuple[Any, str]]:
    params = state.get("params") or {}
    meta = state.get("meta") or {}
    return {
        k: (params[k], meta[k].get("source") or "User Edited")
        for k in params
        if (meta.get(k) or {}).get("trust") == "user" and k != "name"
    }


def _parse_bool(raw: str) -> Optional[bool]:
    low = raw.strip().lower()
    if low in ("on", "true", "yes", "1", "enable", "enabled"):
        return True
    if low in ("off", "false", "no", "0", "disable", "disabled"):
        return False
    return None


def handle_chat_message(message: str, state: Dict[str, Any]) -> Dict[str, Any]:
    """Process a user chat message and return {reply, state, system?}."""
    msg = (message or "").strip()
    if not msg:
        return {
            "reply": "Type a command or question (e.g. `help`, `research Crab Pulsar`, `system TRAPPIST-1`, `imaginary ocean planet`, `set mass to 2 earths`).",
            "state": state,
        }

    low = msg.lower()
    params = dict(state.get("params") or {})
    meta = dict(state.get("meta") or {})
    obj_type = state.get("object_type") or "planet"

    # 1. Help
    if low in ("help", "?", "commands"):
        return {
            "reply": (
                "Here is what I can do in real time (100% free, live-first):\n"
                "• **Research Object:** `Crab Pulsar banao`, `research TRAPPIST-1e`, `Betelgeuse`\n"
                "• **Research Whole System:** `system TRAPPIST-1`, `Solar System banao`, `Earth orbiting a black hole`, `Mars and Earth orbiting each other`, `binary star with a planet`\n"
                "• **Imaginary Generator:** `imaginary ocean planet`, `imaginary pulsar system`, `generate lava world`\n"
                "• **Fetch Link:** Paste any `https://...` Wikipedia or astronomy URL\n"
                "• **Paste Data:** Paste multi-line stats (e.g. `Mass: 1.4 Suns\\nPeriod: 33 ms`)\n"
                "• **Edit Params:** `set mass to 2.5 earths`, `set rotation to 33 ms`, `double radius`, `type pulsar`\n"
                "• **Inspect Trust:** `sources`, `trust`, `show assumed`, `plausibility`"
            ),
            "state": state,
        }

    # 2. URL fetch directly in chat
    m_url = re.search(r"(https?://\S+)", msg)
    if m_url:
        url = m_url.group(1)
        try:
            new_state = research_from_url(url)
            return {"reply": _format_research_reply(new_state, "Fetched URL for"), "state": new_state}
        except Exception as exc:
            return {"reply": f"Could not fetch URL ({exc}). Try an object name or paste its stats directly.", "state": state}

    # 3. Multi-line or key:value pasted data directly in chat
    if "\n" in msg or (":" in msg and not low.startswith(("http", "set ", "explain ", "system "))):
        parsed, p_sources = parse_raw_text(msg)
        if parsed:
            new_state = recompute_state_preserving_trust(
                state,
                updates=parsed,
                update_source="Chat Paste",
                update_trust="user",
            )
            return {
                "reply": (
                    f"Parsed **{len(parsed)}** user value(s) from pasted data ({', '.join(parsed.keys())}).\n"
                    "Remaining missing fields are marked **ASSUMED** (orange) or **CALCULATED**."
                ),
                "state": new_state,
            }

    # 4. Inspect Trust, Sources, Assumed, Plausibility
    if any(w in low for w in ("show estimated", "show assumed", "show fake", "which are fake", "which are real", "sources", "trust", "plausibility", "status")):
        c = _trust_summary_counts(meta)
        live_keys = [k for k, m in meta.items() if m.get("trust") == "verified"]
        user_keys = [k for k, m in meta.items() if m.get("trust") == "user"]
        assumed_keys = [k for k, m in meta.items() if m.get("trust") == "assumed"]
        unver_keys = [f"{k} ({meta[k].get('plausibility_note')})" for k in meta if meta[k].get("trust") == "unverified_live"]
        lines = [
            f"**{params.get('name', 'Object')}** (`{obj_type}`, mode: `{(state.get('fetch_mode') or 'live').upper()}`):",
            f"• **User-set ({c['user']}):** {', '.join(user_keys[:10]) or 'None'}",
            f"• **Verified Live ({c['verified']}):** {', '.join(live_keys[:12]) or 'None'}",
            f"• **Calculated ({c['calculated']}):** {c['calculated']} physics-derived fields",
            f"• **Assumed ({c['assumed']}):** {', '.join(assumed_keys[:10])}{'...' if len(assumed_keys) > 10 else ''}",
        ]
        if unver_keys:
            lines.append(f"• **⚠️ Unverified / Implausible ({len(unver_keys)}):** {'; '.join(unver_keys)}")
        return {"reply": "\n".join(lines), "state": state}

    # Normalize common typos
    norm_msg = re.sub(r"\bbalack\s*hole\b", "blackhole", msg, flags=re.I)
    norm_low = norm_msg.lower()

    # Detect explicit type mention anywhere
    explicit_type: Optional[str] = None
    if re.search(r"\b(?:blackhole|black\s*hole)\b", norm_low):
        explicit_type = "blackhole"
    elif re.search(r"\bmagnetar\b", norm_low):
        explicit_type = "magnetar"
    elif re.search(r"\b(?:pulsar|pulser|neutron\s*star)\b", norm_low):
        explicit_type = "pulsar"
    elif re.search(r"\b(?:gas\s*giant|ice\s*giant)\b", norm_low):
        explicit_type = "gas_giant"

    # 5. Imaginary Object / Imaginary System generation
    is_imaginary = any(w in norm_low for w in ("imaginary", "fictional", "procedural", "random", "custom system", "fake "))
    is_system_cmd = bool(re.search(r"\b(?:system|solar\s+system|earth-moon|planetary\s+system)\b", norm_low))
    is_orbit_sys_cmd = bool(
        re.search(
            r"\b(?:orbiting|revolving|each\s+other|ek\s+dusre|with\s+(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)\s+planets?|binary\s+(?:star|stars|black\s*hole|blackhole|pulsar|pulsars|magnetar|white\s+dwarf|planet|planets)|ke\s+(?:around|charo|chakar|saath))\b",
            norm_low,
        )
        or (re.search(r"\baround\b", norm_low) and len(norm_low.split()) >= 3)
    )
    if is_imaginary and (is_system_cmd or is_orbit_sys_cmd):
        sys_obj = generate_imaginary_system(norm_msg)
        b0 = sys_obj["bodies"][0]
        b0_state = {
            "object_type": b0["object_type"],
            "params": b0["params"],
            "meta": b0["meta"],
            "hidden_keys": HIDDEN_BY_TYPE.get(b0["object_type"], []),
            "plausibility_warnings": [],
            "fetch_mode": "default",
            "summary": sys_obj["description"],
        }
        notes = sys_obj.get("stability_notes") or []
        note_str = f"\nStability: {'; '.join(notes)}" if notes else "\nStability: All orbits satisfy Roche & Hill-spacing checks."
        return {
            "reply": (
                f"Generated imaginary system **{sys_obj['name']}** with **{len(sys_obj['bodies'])}** bodies "
                f"(primary: `{b0['params']['name']}`). All values are marked **ASSUMED**.{note_str}"
            ),
            "state": b0_state,
            "system": sys_obj,
        }

    if is_imaginary:
        new_state = generate_imaginary_object(norm_msg, object_type=explicit_type)
        return {
            "reply": (
                f"Generated scientifically consistent imaginary **{new_state['object_type']}**: "
                f"**{new_state['params']['name']}** (all generated fields marked **ASSUMED**)."
            ),
            "state": new_state,
        }

    # 6. Whole Real System / Natural-Language Multi-Body Orbit & Binary Builder
    if is_orbit_sys_cmd or is_system_cmd:
        if is_orbit_sys_cmd:
            sys_query = norm_msg
        else:
            sys_query = re.sub(
                r"\b(?:research|search|find|lookup|create|make|build|generate|load|banao|bana\s*do|banado|for|me|a|the|please)\b",
                " ",
                norm_msg,
                flags=re.I,
            )
            sys_query = re.sub(r"\s+", " ", sys_query).strip(" ,.-?!")

        if sys_query:
            sys_obj = research_system(sys_query)
            if is_orbit_sys_cmd and len(sys_obj.get("bodies") or []) < 2:
                return {
                    "reply": "I couldn't split those orbiting objects cleanly. Try phrasing like `Earth orbiting a black hole`, `Mars and Earth orbiting each other`, or `binary star with 3 planets`.",
                    "state": state,
                }
            b0 = sys_obj["bodies"][0]
            has_verified = any(m.get("trust") == "verified" for b in sys_obj["bodies"] for m in (b.get("meta") or {}).values())
            b0_state = {
                "object_type": b0["object_type"],
                "params": b0["params"],
                "meta": b0["meta"],
                "hidden_keys": HIDDEN_BY_TYPE.get(b0["object_type"], []),
                "plausibility_warnings": [],
                "fetch_mode": "live" if has_verified else "default",
                "summary": sys_obj["description"],
            }
            notes = sys_obj.get("stability_notes") or []
            note_str = f"\n⚠️ Stability notes: {'; '.join(notes[:2])}" if notes else "\n✅ Orbits checked (Roche & Hill stability)."
            return {
                "reply": (
                    f"Built system **{sys_obj['name']}** (**{len(sys_obj['bodies'])}** bodies). "
                    f"Opened **Whole System Builder** tab with primary body `{b0['params']['name']}`.{note_str}"
                ),
                "state": b0_state,
                "system": sys_obj,
            }

    # 7. Switch type
    m_type = re.match(r"^(?:type|switch\s+type|set\s+type(?:\s+to)?)\s+([a-z_ ]+)$", low)
    if m_type:
        t_raw = m_type.group(1).strip().replace(" ", "_")
        new_t = TYPE_ALIASES.get(t_raw, t_raw)
        if new_t in VALID_TYPES:
            new_state = recompute_state_preserving_trust(state, new_type=new_t)
            return {"reply": f"Switched object type to **{new_t}** and applied type-specific defaults.", "state": new_state}
        return {"reply": f"Unknown type `{t_raw}`. Valid types: {', '.join(sorted(VALID_TYPES))}.", "state": state}

    # 8. Explain parameter
    m_exp = re.match(r"^(?:explain|what\s+is|info)\s+(.+)$", low)
    if m_exp:
        q = m_exp.group(1).strip()
        key = PARAM_ALIASES.get(q, q)
        pdef = next((p for p in PARAM_DEFINITIONS if p["key"] == key or p["label"].lower() == q), None)
        if pdef:
            return {"reply": f"**{pdef['label']}** (`{pdef['unit']}`): {pdef['desc']}", "state": state}
        return {"reply": f"I don't have a parameter named `{q}`. Try `explain mass`, `explain eccentric`, or `explain degenerate`.", "state": state}

    # 9. Double / Half / Multiply
    m_scale = re.match(r"^(double|half|2x|0\.5x)\s+(.+)$", low)
    if m_scale:
        factor = 2.0 if m_scale.group(1) in ("double", "2x") else 0.5
        q = m_scale.group(2).strip()
        key = PARAM_ALIASES.get(q)
        if key and key in params and isinstance(params[key], (int, float)):
            new_val = float(params[key]) * factor
            new_state = recompute_state_preserving_trust(
                state, updates={key: new_val}, update_source="Chat Edit", update_trust="user"
            )
            return {"reply": f"Updated **{key}** by {factor}x -> `{new_state['params'][key]:.4g}` (priority: **USER**).", "state": new_state}

    # 10. Set parameter (English & Hinglish)
    m_set = re.match(r"^(?:set|change|update)\s+([a-z0-9 _-]+?)\s+(?:to|=)\s+(.+)$", msg, re.I)
    if not m_set:
        m_set = re.match(r"^([a-z _-]+?)\s+(.+?)\s+(?:karo|kar\s*do|kardo)$", msg, re.I)
    if m_set:
        raw_field = m_set.group(1).strip().lower()
        raw_val = m_set.group(2).strip()
        key = PARAM_ALIASES.get(raw_field, raw_field if any(p["key"] == raw_field for p in PARAM_DEFINITIONS) else None)
        if not key:
            return {"reply": f"Unknown parameter `{raw_field}`. Try `mass`, `radius`, `temp`, `rotation`, `luminosity`, `albedo`, `simulate radius`.", "state": state}

        pdef = next((p for p in PARAM_DEFINITIONS if p["key"] == key), None)
        if pdef and pdef["type"] == "toggle":
            bval = _parse_bool(raw_val)
            if bval is None:
                return {"reply": f"Please specify ON/OFF or true/false for `{key}`.", "state": state}
            new_state = recompute_state_preserving_trust(state, updates={key: bval}, update_source="Chat Edit", update_trust="user")
            return {"reply": f"Set **{key}** to `{'ON' if bval else 'OFF'}` (priority: **USER**).", "state": new_state}

        if key in ("name", "description", "color_hex"):
            new_state = recompute_state_preserving_trust(state, updates={key: raw_val}, update_source="Chat Edit", update_trust="user")
            return {"reply": f"Set **{key}** to `{raw_val}` (priority: **USER**).", "state": new_state}

        try:
            num = _parse_number(raw_val)
            if key in ("mass_kg", "atmosphere_mass_kg", "host_mass_kg"):
                num = _convert_mass(num, raw_val)
            elif key in ("radius_m", "semi_major_axis_m", "pos_x_m", "pos_y_m", "pos_z_m", "sea_level_m"):
                num = _convert_radius(num, raw_val)
            elif key in ("orbital_velocity_m_s", "vel_x_m_s", "vel_y_m_s", "vel_z_m_s"):
                num = _convert_velocity_m_s(num, raw_val)
            elif key in ("surface_temp_k", "avg_temp_k", "min_temp_k", "max_temp_k"):
                num = _convert_temp(num, raw_val)
            elif key == "luminosity_w":
                num = _convert_luminosity_w(num, raw_val)
            elif key == "rotation_period_hours":
                num = _convert_time_hours(num, raw_val)
            elif key == "orbital_period_days":
                num = _convert_time_days(num, raw_val)
            elif key == "age_years":
                num = _convert_age_years(num, raw_val)
            elif key == "density_kg_m3":
                num = _convert_density_kg_m3(num, raw_val)
            elif key == "magnetic_field_gauss":
                num = _convert_magnetic_gauss(num, raw_val)

            new_state = recompute_state_preserving_trust(state, updates={key: num}, update_source="Chat Edit", update_trust="user")
            return {"reply": f"Set **{key}** to `{new_state['params'][key]:.4g}` (priority: **USER**).", "state": new_state}
        except ValueError:
            return {"reply": f"Could not parse number from `{raw_val}`.", "state": state}

    # 11. Recalculate / Auto color
    if "recalc" in low or "estimate" in low or "auto color" in low or "reset color" in low:
        drops = ["color_hex"] if "color" in low else []
        new_state = recompute_state_preserving_trust(state, drop_keys=drops)
        return {"reply": "Recalculated physics-derived values while preserving user & verified live fields.", "state": new_state}

    if "hex" in low or "color" in low:
        return {
            "reply": "Color is automatically derived from Planckian blackbody temperature & surface physics. You can also run `set color to #FF6633` or `auto color`.",
            "state": state,
        }

    # 12. Research / Create object command (English & Hinglish)
    m_res = re.search(
        r"\b(?:research|search|find|lookup|create|make|build|generate|load|i\s+said|said|banao|bana\s*do|banado|banake|bana\s*ke|banani|banana|bana|bnado|bna)\b",
        norm_low,
    )
    if m_res:
        target = re.sub(
            r"\b(?:now|please|pls|hey|hi|bro|dude|no|actually|i\s+said|said|can\s+you|could\s+you|mujhe|mere\s*liye|hamare|humare|apne|ye|wo|ek|our|my|an|the|ka|ki|ke|ko|do|de|planet|star|blackhole|black\s*hole|pulsar|magnetar|object|simulation|research|search|find|lookup|create|make|build|generate|load|banao|bana\s*do|banado|banake|bana\s*ke|banani|banana|bana|bnado|bna|hai|for|me)\b|\ba\b(?!\*)",
            " ",
            norm_msg,
            flags=re.I,
        )
        target = re.sub(r"\s+", " ", target).strip(" ,.-?!")
        if target.lower() in ("earths moon", "earth's moon", "earth moon"):
            target = "Moon"
        if target:
            new_state = research_object(target, preferred_type=explicit_type)
            return {"reply": _format_research_reply(new_state, "Researched"), "state": new_state}
        if explicit_type and params:
            new_state = recompute_state_preserving_trust(state, new_type=explicit_type)
            return {"reply": f"Switched **{params.get('name', 'Object')}** to **{explicit_type}**.", "state": new_state}

    # 13. Bare object name auto-research (1-5 words)
    if len(msg.split()) <= 5 and not any(w in low for w in ("hello", "hi", "hey", "thanks", "thank")):
        new_state = research_object(msg, preferred_type=explicit_type or _detect_type_from_name(msg))
        return {"reply": _format_research_reply(new_state, "Researched"), "state": new_state}

    return {
        "reply": "I didn't catch that command. Try `help`, `Crab Pulsar banao`, `system TRAPPIST-1`, `imaginary ocean planet`, or `set mass to 3 earths`.",
        "state": state,
    }
