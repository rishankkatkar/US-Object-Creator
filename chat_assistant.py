"""100% free built-in real-time Smart Chat assistant for modifying and researching objects."""

import re
from typing import Any, Dict

from researcher import (
    PARAM_DEFINITIONS,
    fill_and_estimate,
    research_from_url,
    research_object,
)
from text_parser import (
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
    parse_raw_text,
)

PARAM_ALIASES = {
    "name": "name",
    "description": "description",
    "desc": "description",
    "color": "color_hex",
    "mass": "mass_kg",
    "radius": "radius_m",
    "size": "radius_m",
    "density": "density_kg_m3",
    "age": "age_years",
    "rotation": "rotation_period_hours",
    "rotation period": "rotation_period_hours",
    "day": "rotation_period_hours",
    "temp": "surface_temp_k",
    "temperature": "surface_temp_k",
    "surface temperature": "surface_temp_k",
    "albedo": "albedo",
    "luminosity": "luminosity_w",
    "brightness": "luminosity_w",
    "atmosphere": "atmosphere_mass_kg",
    "atmosphere mass": "atmosphere_mass_kg",
    "emissivity": "emissivity_ir",
    "magnetic": "magnetic_field_gauss",
    "magnetic field": "magnetic_field_gauss",
    "distance": "semi_major_axis_m",
    "orbit": "semi_major_axis_m",
    "velocity": "orbital_velocity_m_s",
    "iron": "comp_iron_pct",
    "silicate": "comp_silicate_pct",
    "rock": "comp_silicate_pct",
    "water": "comp_water_pct",
    "hydrogen": "comp_gas_pct",
    "gas": "comp_gas_pct",
}


def handle_chat_message(message: str, state: Dict[str, Any]) -> Dict[str, Any]:
    """Process a user chat message and return {reply, state}."""
    msg = (message or "").strip()
    if not msg:
        return {"reply": "Type a command or question (e.g. `help`, `research TRAPPIST-1e`, `set mass to 2 earths`).", "state": state}

    low = msg.lower()
    params = dict(state.get("params") or {})
    meta = dict(state.get("meta") or {})
    obj_type = state.get("object_type") or "planet"

    # 1. Help
    if low in ("help", "?", "commands"):
        return {
            "reply": (
                "Here is what I can do in real time:\n"
                "• **Create / Research:** `Kepler-22b banao`, `earth ka moon bana`, `Sagittarius A* banao`\n"
                "• **Fetch Link:** Paste any `https://...` URL (Wikipedia, etc.)\n"
                "• **Paste Data:** Paste multi-line stats (e.g. `Mass: 4.3 million Suns\\nTemp: 5000 K`)\n"
                "• **Edit:** `set mass to 2.5 earths`, `double radius`, `type blackhole`\n"
                "• **Check Fake/Estimated:** `show estimated` or `status`"
            ),
            "state": state,
        }

    # 1b. URL fetch directly in chat
    m_url = re.search(r"(https?://\S+)", msg)
    if m_url:
        url = m_url.group(1)
        try:
            new_state = research_from_url(url)
            real_count = sum(1 for v in new_state["meta"].values() if not v.get("estimated"))
            est_count = sum(1 for v in new_state["meta"].values() if v.get("estimated"))
            return {
                "reply": (
                    f"Fetched URL for **{new_state['params']['name']}** (`{new_state['object_type']}`).\n"
                    f"Real fields: **{real_count}** | Estimated (not real, marked `*`): **{est_count}**."
                ),
                "state": new_state,
            }
        except Exception as exc:
            return {"reply": f"Could not fetch URL: {exc}", "state": state}

    # 1c. Multi-line or key:value pasted data directly in chat
    if "\n" in msg or (":" in msg and not low.startswith(("http", "set ", "explain "))):
        parsed, p_sources = parse_raw_text(msg)
        if parsed:
            merged = {k: v for k, v in params.items() if not meta.get(k, {}).get("estimated", True)}
            src_map = {k: meta[k]["source"] for k in merged if k in meta}
            for k, v in parsed.items():
                merged[k] = v
                src_map[k] = p_sources.get(k, "Chat Paste")
            new_state = fill_and_estimate(merged, src_map, obj_type)
            return {
                "reply": (
                    f"Parsed **{len(parsed)}** parameter(s) from your pasted data ({', '.join(parsed.keys())}).\n"
                    f"Remaining missing fields are estimated and marked with `*`."
                ),
                "state": new_state,
            }

    # 1d. Show which fields are real vs estimated/fake
    if any(w in low for w in ("show estimated", "show fake", "which are fake", "which are real", "status")):
        real_keys = [k for k, v in meta.items() if not v.get("estimated")]
        est_count = sum(1 for v in meta.values() if v.get("estimated"))
        return {
            "reply": (
                f"**{params.get('name', 'Object')}** (`{obj_type}`):\n"
                f"• **Real / User-set ({len(real_keys)}):** {', '.join(real_keys) or 'None'}\n"
                f"• **Estimated / Not Real (`*`) ({est_count}):** Marked with `*` in the table."
            ),
            "state": state,
        }

    # Normalize common typos
    norm_msg = re.sub(r"\bbalack\s*hole\b", "blackhole", msg, flags=re.I)
    norm_low = norm_msg.lower()

    # Detect explicit type mention anywhere (e.g. "i said Sagittarius A* blackhole!")
    explicit_type = None
    if re.search(r"\b(?:blackhole|black\s*hole)\b", norm_low):
        explicit_type = "blackhole"
    elif re.search(r"\b(?:magnetar)\b", norm_low):
        explicit_type = "magnetar"
    elif re.search(r"\b(?:pulsar|pulser|neutron\s*star)\b", norm_low):
        explicit_type = "pulsar"

    # 2. Research / Create command (English & Hinglish, anywhere in sentence)
    m_res = re.search(r"\b(?:research|search|find|lookup|create|make|build|generate|load|i\s+said|said|banao|bana\s*do|banado|banake|bana\s*ke|banani|banana|bana|bnado|bna)\b", norm_low)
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
            real_count = sum(1 for v in new_state["meta"].values() if not v.get("estimated"))
            est_count = sum(1 for v in new_state["meta"].values() if v.get("estimated"))
            return {
                "reply": (
                    f"Researched **{new_state['params']['name']}** (auto-detected: `{new_state['object_type']}`).\n"
                    f"Found **{real_count}** real fields and filled **{est_count}** estimated fields (marked with `*`)."
                ),
                "state": new_state,
            }
        elif explicit_type and params:
            real_only = {k: v for k, v in params.items() if not meta.get(k, {}).get("estimated", True)}
            src_only = {k: meta[k]["source"] for k in real_only if k in meta}
            new_state = fill_and_estimate(real_only, src_only, explicit_type)
            return {"reply": f"Switched **{params.get('name', 'Object')}** to **{explicit_type}** and updated estimated values.", "state": new_state}

    # 3. Switch type
    m_type = re.match(r"^(?:type|switch\s+type|set\s+type(?:\s+to)?)\s+([a-z_ ]+)$", low)
    if m_type:
        t_raw = m_type.group(1).strip().replace(" ", "_")
        aliases = {"gas": "gas_giant", "black_hole": "blackhole", "asteroid": "sso", "dwarf_planet": "sso", "neutron_star": "pulsar"}
        new_t = aliases.get(t_raw, t_raw)
        valid = {"planet", "gas_giant", "star", "pulsar", "magnetar", "moon", "sso", "comet", "blackhole", "hso"}
        if new_t in valid:
            real_only = {k: v for k, v in params.items() if not meta.get(k, {}).get("estimated", True)}
            src_only = {k: meta[k]["source"] for k in real_only if k in meta}
            new_state = fill_and_estimate(real_only, src_only, new_t)
            return {"reply": f"Switched object type to **{new_t}** and updated estimated defaults.", "state": new_state}
        return {"reply": f"Unknown type `{t_raw}`. Valid types: planet, gas_giant, star, moon, sso, comet, blackhole, hso.", "state": state}

    # 4. Explain parameter
    m_exp = re.match(r"^(?:explain|what\s+is|info)\s+(.+)$", low)
    if m_exp:
        q = m_exp.group(1).strip()
        key = PARAM_ALIASES.get(q, q)
        pdef = next((p for p in PARAM_DEFINITIONS if p["key"] == key or p["label"].lower() == q), None)
        if pdef:
            return {"reply": f"**{pdef['label']}** (`{pdef['unit']}`): {pdef['desc']}", "state": state}
        return {"reply": f"I don't have a parameter named `{q}`. Try `explain mass`, `explain albedo`, or `explain luminosity`.", "state": state}

    # 5. Double / Half / Multiply
    m_scale = re.match(r"^(double|half|2x|0\.5x)\s+(.+)$", low)
    if m_scale:
        factor = 2.0 if m_scale.group(1) in ("double", "2x") else 0.5
        q = m_scale.group(2).strip()
        key = PARAM_ALIASES.get(q)
        if key and key in params and isinstance(params[key], (int, float)):
            params[key] = float(params[key]) * factor
            meta[key] = {"estimated": False, "source": "Chat Edit"}
            new_state = {"object_type": obj_type, "params": params, "meta": meta}
            return {"reply": f"Updated **{key}** by {factor}x -> `{params[key]:.4g}`.", "state": new_state}

    # 6. Set parameter (English & Hinglish: "set mass to 2 earths" or "mass 2 earths karo")
    m_set = re.match(r"^(?:set|change|update)\s+([a-z _]+?)\s+(?:to|=)\s+(.+)$", msg, re.I)
    if not m_set:
        m_set = re.match(r"^([a-z _]+?)\s+(.+?)\s+(?:karo|kar\s*do|kardo)$", msg, re.I)
    if m_set:
        raw_field = m_set.group(1).strip().lower()
        raw_val = m_set.group(2).strip()
        key = PARAM_ALIASES.get(raw_field)
        if not key:
            return {"reply": f"Unknown parameter `{raw_field}`. Try `mass`, `radius`, `temp`, `luminosity`, `albedo`, `name`.", "state": state}
        if key in ("name", "description", "color_hex"):
            params[key] = raw_val
            meta[key] = {"estimated": False, "source": "Chat Edit"}
            return {"reply": f"Set **{key}** to `{raw_val}`.", "state": {"object_type": obj_type, "params": params, "meta": meta}}
        try:
            num = _parse_number(raw_val)
            if key in ("mass_kg", "atmosphere_mass_kg"):
                num = _convert_mass(num, raw_val)
            elif key in ("radius_m", "semi_major_axis_m"):
                num = _convert_radius(num, raw_val)
            elif key == "surface_temp_k":
                num = _convert_temp(num, raw_val)
            elif key == "luminosity_w" and any(u in raw_val.lower() for u in ("sun", "l", "solar")):
                num *= SOLAR_LUM_W
            elif key == "rotation_period_hours" and "day" in raw_val.lower():
                num *= 24.0
            elif key == "age_years" and ("gyr" in raw_val.lower() or "billion" in raw_val.lower()):
                num *= 1e9
            params[key] = num
            meta[key] = {"estimated": False, "source": "Chat Edit"}
            return {"reply": f"Set **{key}** to `{num:.4g}`.", "state": {"object_type": obj_type, "params": params, "meta": meta}}
        except ValueError:
            return {"reply": f"Could not parse number from `{raw_val}`.", "state": state}

    # 7. Recalculate / Auto color
    if "recalc" in low or "estimate" in low or "auto color" in low or "reset color" in low:
        real_only = {k: v for k, v in params.items() if not meta.get(k, {}).get("estimated", True)}
        if "color" in low:
            real_only.pop("color_hex", None)
        src_only = {k: meta[k]["source"] for k in real_only if k in meta}
        new_state = fill_and_estimate(real_only, src_only, obj_type)
        return {"reply": "Recalculated physics-derived values (including color from temperature & composition).", "state": new_state}

    if "hex" in low or "color" in low:
        return {
            "reply": "Color is now auto-calculated from temperature, water %, and atmosphere (e.g. hot = lava orange, cold = icy blue, Betelgeuse = red star). You can still edit it anytime or type `auto color` to recalculate.",
            "state": state,
        }

    # 8. If user just types an object name (1-4 words, not a known verb), auto-research it
    if len(msg.split()) <= 4 and not any(w in low for w in ("hello", "hi", "hey", "thanks", "thank")):
        new_state = research_object(msg)
        real_count = sum(1 for v in new_state["meta"].values() if not v.get("estimated"))
        est_count = sum(1 for v in new_state["meta"].values() if v.get("estimated"))
        if real_count > 1:
            return {
                "reply": (
                    f"Researched **{new_state['params']['name']}** (auto-detected: `{new_state['object_type']}`).\n"
                    f"Found **{real_count}** real fields online and filled **{est_count}** estimated fields (marked with `*`)."
                ),
                "state": new_state,
            }

    return {
        "reply": "I didn't catch that command. Try `help`, `Kepler-22b banao`, `set mass to 3 earths`, or `explain albedo`.",
        "state": state,
    }
