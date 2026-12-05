"""Local HTTP server for the Universe Sandbox Object & Simulation Creator."""

import json
import os
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Tuple

from chat_assistant import handle_chat_message, recompute_state_preserving_trust
from researcher import (
    COMMON_SIM_SETTINGS,
    HIDDEN_BY_TYPE,
    PARAM_DEFINITIONS,
    _check_system_stability,
    fill_and_estimate,
    generate_imaginary_object,
    generate_imaginary_system,
    research_from_url,
    research_object,
    research_system,
)
from text_parser import parse_raw_text
from ubox_builder import (
    DEFAULT_OBJECTS_DIR,
    DEFAULT_SIMULATIONS_DIR,
    DEFAULT_USERDATA_DIR,
    build_object_ubox,
    build_object_ubox_bytes,
    build_simulation_ubox,
    build_simulation_ubox_bytes,
    build_system_simulation_ubox,
    build_system_simulation_ubox_bytes,
    check_userdata_paths,
    list_userdata_ubox,
    load_ubox_to_state,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")


class ToolHandler(BaseHTTPRequestHandler):
    """Serve static UI and JSON/binary API endpoints."""

    def log_message(self, format, *args):
        pass

    def _send_json(self, payload: dict, status: int = 200):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_download(self, raw: bytes, filename: str):
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        data = self.rfile.read(length)
        return json.loads(data.decode("utf-8"))

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/index.html"):
            index_path = os.path.join(STATIC_DIR, "index.html")
            with open(index_path, "rb") as f:
                content = f.read()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)
            return

        if self.path == "/api/init":
            paths = check_userdata_paths(DEFAULT_USERDATA_DIR)
            initial = fill_and_estimate(
                {"name": "New Planet"},
                {"name": "Default (Assumed)"},
                "planet",
                trust_overrides={"name": "assumed"},
                fetch_mode="default",
            )
            initial["summary"] = "Enter any astronomical object name or URL above to research live NASA, JPL, and Wikipedia data."
            self._send_json({
                "paths": paths,
                "schema": PARAM_DEFINITIONS,
                "hidden_by_type": HIDDEN_BY_TYPE,
                "state": initial,
            })
            return

        if self.path == "/api/check-paths":
            self._send_json(check_userdata_paths(DEFAULT_USERDATA_DIR))
            return

        if self.path == "/api/list-files":
            self._send_json(list_userdata_ubox(DEFAULT_USERDATA_DIR))
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json({"error": f"Invalid JSON: {exc}"}, status=400)
            return

        if self.path == "/api/research":
            name = (body.get("name") or "").strip()
            if not name:
                self._send_json({"error": "Please enter an object name or URL."}, status=400)
                return
            pref_type = body.get("object_type") or None
            user_locked: Dict[str, Tuple[Any, str]] = {}
            if body.get("preserve_user"):
                params = body.get("params") or {}
                meta = body.get("meta") or {}
                for k, v in params.items():
                    if k != "name" and (meta.get(k) or {}).get("trust") == "user":
                        user_locked[k] = (v, meta[k].get("source") or "User Edited")
            try:
                if name.lower().startswith(("http://", "https://")):
                    result = research_from_url(name, preferred_type=pref_type)
                else:
                    result = research_object(name, preferred_type=pref_type, user_locked=user_locked or None)
                self._send_json({"state": result})
            except Exception as exc:
                self._send_json({"error": f"Research failed: {exc}"}, status=500)
            return

        if self.path == "/api/research-system":
            name = (body.get("name") or "").strip()
            if not name:
                self._send_json({"error": "Please enter a system name (e.g. TRAPPIST-1, Solar System, Kepler-186)."}, status=400)
                return
            try:
                sys_obj = research_system(name)
                self._send_json({"system": sys_obj})
            except Exception as exc:
                self._send_json({"error": f"System research failed: {exc}"}, status=500)
            return

        if self.path == "/api/generate-imaginary":
            prompt = (body.get("prompt") or "").strip()
            mode = body.get("mode") or "object"
            pref_type = body.get("object_type") or None
            try:
                if mode == "system":
                    sys_obj = generate_imaginary_system(prompt)
                    self._send_json({"system": sys_obj})
                else:
                    state_obj = generate_imaginary_object(prompt, object_type=pref_type)
                    self._send_json({"state": state_obj})
            except Exception as exc:
                self._send_json({"error": f"Imaginary generator failed: {exc}"}, status=500)
            return

        if self.path == "/api/recheck-system":
            sys_in = body.get("system") or {}
            bodies_in = sys_in.get("bodies") or []
            if not bodies_in:
                self._send_json({"error": "System has no bodies."}, status=400)
                return
            by_id = {b["id"]: b for b in bodies_in if "id" in b}
            rebuilt_bodies = []
            for b in bodies_in:
                b_params = dict(b.get("params") or {})
                b_meta = dict(b.get("meta") or {})
                pid = b.get("parent_id")
                cb_ids = b.get("circumbinary_of")
                if cb_ids and len(cb_ids) >= 2 and all(cid in by_id for cid in cb_ids):
                    cb_mass = sum(float(by_id[cid].get("params", {}).get("mass_kg") or 0.0) for cid in cb_ids)
                    if cb_mass > 0:
                        b_params["host_mass_kg"] = cb_mass
                elif pid and pid in by_id:
                    pmass = float(by_id[pid].get("params", {}).get("mass_kg") or 0.0)
                    if pmass > 0:
                        b_params["host_mass_kg"] = pmass
                rebuilt = recompute_state_preserving_trust(
                    {"object_type": b.get("object_type", "planet"), "params": b_params, "meta": b_meta, "fetch_mode": "default"}
                )
                entry = {
                    "id": b["id"],
                    "parent_id": pid,
                    "object_type": rebuilt["object_type"],
                    "params": rebuilt["params"],
                    "meta": rebuilt["meta"],
                }
                if cb_ids:
                    entry["circumbinary_of"] = cb_ids
                rebuilt_bodies.append(entry)
            out_sys = {
                "name": sys_in.get("name") or "Custom System",
                "description": sys_in.get("description") or "",
                "sim_settings": sys_in.get("sim_settings") or dict(COMMON_SIM_SETTINGS),
                "bodies": rebuilt_bodies,
                "stability_notes": _check_system_stability(rebuilt_bodies),
            }
            self._send_json({"system": out_sys})
            return

        if self.path == "/api/load-file":
            folder = body.get("folder") or "objects"
            filename = os.path.basename(body.get("filename") or "")
            base_dir = DEFAULT_SIMULATIONS_DIR if folder == "simulations" else DEFAULT_OBJECTS_DIR
            target_path = os.path.join(base_dir, filename)
            try:
                result = load_ubox_to_state(target_path)
                self._send_json({"state": result, "system": result.get("system")})
            except Exception as exc:
                self._send_json({"error": f"Load failed: {exc}"}, status=400)
            return

        if self.path == "/api/parse":
            raw_text = body.get("text") or ""
            obj_type = body.get("object_type") or "planet"
            parsed, _ = parse_raw_text(raw_text)
            base_state = {
                "object_type": obj_type,
                "params": body.get("params") or {} if body.get("merge", True) else {},
                "meta": body.get("meta") or {} if body.get("merge", True) else {},
                "fetch_mode": "user",
            }
            result = recompute_state_preserving_trust(
                base_state,
                new_type=obj_type,
                updates=parsed,
                update_source="Pasted Text",
                update_trust="user",
            )
            self._send_json({"state": result, "parsed_count": len(parsed)})
            return

        if self.path in ("/api/switch-type", "/api/recalc"):
            obj_type = body.get("object_type") or "planet"
            cur_state = body.get("state") or {
                "object_type": body.get("prev_type") or obj_type,
                "params": body.get("params") or {},
                "meta": body.get("meta") or {},
                "fetch_mode": body.get("fetch_mode") or "live",
            }
            result = recompute_state_preserving_trust(cur_state, new_type=obj_type)
            self._send_json({"state": result})
            return

        if self.path == "/api/chat":
            msg = body.get("message") or ""
            state = body.get("state") or {}
            res = handle_chat_message(msg, state)
            self._send_json(res)
            return

        if self.path == "/api/save":
            mode = body.get("mode") or "object"
            params = body.get("params") or {}
            obj_type = body.get("object_type") or "planet"
            filename_stem = (body.get("filename") or "").strip() or None
            overwrite = bool(body.get("overwrite", False))
            custom_dir = (body.get("target_dir") or "").strip()
            try:
                if mode == "simulation":
                    out_dir = custom_dir or DEFAULT_SIMULATIONS_DIR
                    out_path = build_simulation_ubox(params, obj_type, out_dir, filename_stem, overwrite=overwrite)
                else:
                    out_dir = custom_dir or DEFAULT_OBJECTS_DIR
                    out_path = build_object_ubox(params, obj_type, out_dir, filename_stem, overwrite=overwrite)
                self._send_json({"ok": True, "path": out_path, "filename": os.path.basename(out_path)})
            except FileNotFoundError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=400)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Save failed: {exc}"}, status=500)
            return

        if self.path == "/api/download":
            mode = body.get("mode") or "object"
            params = body.get("params") or {}
            obj_type = body.get("object_type") or "planet"
            filename_stem = (body.get("filename") or "").strip() or None
            try:
                if mode == "simulation":
                    raw, fname = build_simulation_ubox_bytes(params, obj_type, filename_stem=filename_stem)
                else:
                    raw, fname = build_object_ubox_bytes(params, obj_type, filename_stem=filename_stem)
                self._send_download(raw, fname)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Download failed: {exc}"}, status=500)
            return

        if self.path == "/api/save-system":
            system = body.get("system") or {}
            filename_stem = (body.get("filename") or "").strip() or None
            overwrite = bool(body.get("overwrite", False))
            custom_dir = (body.get("target_dir") or "").strip()
            try:
                out_dir = custom_dir or DEFAULT_SIMULATIONS_DIR
                out_path = build_system_simulation_ubox(system, out_dir, filename_stem=filename_stem, overwrite=overwrite)
                self._send_json({"ok": True, "path": out_path, "filename": os.path.basename(out_path)})
            except FileNotFoundError as exc:
                self._send_json({"ok": False, "error": str(exc)}, status=400)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Save system failed: {exc}"}, status=500)
            return

        if self.path == "/api/download-system":
            system = body.get("system") or {}
            filename_stem = (body.get("filename") or "").strip() or None
            try:
                raw, fname = build_system_simulation_ubox_bytes(system, filename_stem=filename_stem)
                self._send_download(raw, fname)
            except Exception as exc:
                self._send_json({"ok": False, "error": f"Download system failed: {exc}"}, status=500)
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def main():
    port = int(os.environ.get("US_TOOL_PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), ToolHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"Universe Sandbox Object & Simulation Creator running at {url}")
    print("Press Ctrl+C to stop.")
    if os.environ.get("US_TOOL_NO_BROWSER") != "1":
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
