"""Local HTTP server for the Universe Sandbox Object & Simulation Creator."""

import json
import os
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from chat_assistant import handle_chat_message
from researcher import (
    PARAM_DEFINITIONS,
    fill_and_estimate,
    research_from_url,
    research_object,
)
from text_parser import parse_raw_text
from ubox_builder import (
    DEFAULT_OBJECTS_DIR,
    DEFAULT_SIMULATIONS_DIR,
    DEFAULT_USERDATA_DIR,
    build_object_ubox,
    build_simulation_ubox,
    check_userdata_paths,
    list_userdata_ubox,
    load_ubox_to_state,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")


class ToolHandler(BaseHTTPRequestHandler):
    """Serve static UI and JSON API endpoints."""

    def log_message(self, format, *args):
        # Keep console clean
        pass

    def _send_json(self, payload: dict, status: int = 200):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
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
            self.end_headers()
            self.wfile.write(content)
            return

        if self.path == "/api/init":
            paths = check_userdata_paths(DEFAULT_USERDATA_DIR)
            initial = fill_and_estimate({"name": "New Planet"}, {"name": "Default"}, "planet")
            self._send_json({
                "paths": paths,
                "schema": PARAM_DEFINITIONS,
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
            try:
                if name.lower().startswith(("http://", "https://")):
                    result = research_from_url(name, preferred_type=pref_type)
                else:
                    result = research_object(name, preferred_type=pref_type)
                self._send_json({"state": result})
            except Exception as exc:
                self._send_json({"error": f"Research failed: {exc}"}, status=500)
            return

        if self.path == "/api/load-file":
            folder = body.get("folder") or "objects"
            filename = os.path.basename(body.get("filename") or "")
            base_dir = DEFAULT_SIMULATIONS_DIR if folder == "simulations" else DEFAULT_OBJECTS_DIR
            target_path = os.path.join(base_dir, filename)
            try:
                result = load_ubox_to_state(target_path)
                self._send_json({"state": result})
            except Exception as exc:
                self._send_json({"error": f"Load failed: {exc}"}, status=400)
            return

        if self.path == "/api/parse":
            raw_text = body.get("text") or ""
            obj_type = body.get("object_type") or "planet"
            parsed, sources = parse_raw_text(raw_text)
            result = fill_and_estimate(parsed, sources, obj_type)
            self._send_json({"state": result, "parsed_count": len(parsed)})
            return

        if self.path == "/api/switch-type":
            obj_type = body.get("object_type") or "planet"
            params = body.get("params") or {}
            meta = body.get("meta") or {}
            real_only = {k: v for k, v in params.items() if not meta.get(k, {}).get("estimated", True)}
            src_only = {k: meta[k]["source"] for k in real_only if k in meta}
            result = fill_and_estimate(real_only, src_only, obj_type)
            self._send_json({"state": result})
            return

        if self.path == "/api/chat":
            msg = body.get("message") or ""
            state = body.get("state") or {}
            res = handle_chat_message(msg, state)
            self._send_json(res)
            return

        if self.path == "/api/save":
            mode = body.get("mode") or "object"  # "object" or "simulation"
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
