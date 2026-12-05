"""Flask web server for the JARVIS dashboard (listens on this computer only)."""
import os

import time

from flask import Flask, Response, jsonify, render_template, request

from dashboard.core import JarvisApp
from integrations.computer import sysinfo
from memory.store import CATEGORIES

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.getenv("DASHBOARD_PORT", "5000"))
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


def create_app():
    core = JarvisApp()
    app = Flask(__name__,
                static_folder=os.path.join(HERE, "static"),
                template_folder=os.path.join(HERE, "templates"))
    app.config["core"] = core

    @app.before_request
    def guard():
        # Only answer requests addressed to this computer (blocks DNS tricks).
        if request.host not in ALLOWED_HOSTS:
            return jsonify(ok=False, error="Forbidden host."), 403

    def body():
        data = request.get_json(silent=True)   # requires Content-Type: application/json
        return data if isinstance(data, dict) else None

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/state")
    def state():
        return jsonify(core.snapshot())

    @app.post("/api/chat")
    def chat():
        data = body()
        text = (data or {}).get("text", "")
        if not isinstance(text, str) or not text.strip():
            return jsonify(ok=False, error="Empty message."), 400
        if len(text) > 4000:
            return jsonify(ok=False, error="Message too long (max 4000 characters)."), 400
        core.chat_text(text)
        return jsonify(ok=True)

    @app.post("/api/voice/start")
    def voice_start():
        core.start_voice()
        return jsonify(ok=True)

    @app.post("/api/voice/stop")
    def voice_stop():
        core.stop_voice()
        return jsonify(ok=True)

    @app.post("/api/stop")
    def stop_all():
        core.stop_all()
        return jsonify(ok=True)

    @app.post("/api/reset")
    def reset():
        core.reset()
        return jsonify(ok=True)

    @app.get("/api/models")
    def models():
        return jsonify(core.models())

    @app.post("/api/model")
    def model():
        data = body() or {}
        try:
            core.set_model(data.get("mode"), data.get("model"))
        except Exception as e:
            core.state.notify("error", str(e))
            return jsonify(ok=False, error=str(e)), 400
        return jsonify(ok=True)

    @app.post("/api/settings")
    def settings():
        data = body()
        if data is None:
            return jsonify(ok=False, error="Bad request."), 400
        try:
            core.set_settings(data)
        except (ValueError, TypeError):
            return jsonify(ok=False, error="Bad value."), 400
        return jsonify(ok=True)

    # ---------- camera ----------
    @app.post("/api/camera/toggle")
    def camera_toggle():
        data = body()
        if data is None:
            return jsonify(ok=False, error="Bad request."), 400
        if data.get("on"):
            ok, msg = core.camera.start()
            if ok:
                core.camera.mark_baseline()
            else:
                core.state.notify("error", msg)
            return jsonify(ok=ok, message=msg)
        core.camera.stop()
        return jsonify(ok=True)

    @app.get("/api/camera/stream")
    def camera_stream():
        if request.headers.get("Sec-Fetch-Site", "same-origin") == "cross-site":
            return jsonify(ok=False, error="Forbidden."), 403
        if not core.camera.is_on:
            return jsonify(ok=False, error="Camera is off."), 409

        def frames():
            while core.camera.is_on:
                data = core.camera.jpeg()
                if data:
                    core.camera.touch()
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                           + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
                time.sleep(0.08)
        resp = Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.post("/api/camera/settings")
    def camera_settings():
        data = body()
        if data is None:
            return jsonify(ok=False, error="Bad request."), 400
        core.memory.set_setting("camera_cloud", bool(data.get("cloud")))
        core.state.notify("info", "Camera pictures " + ("MAY" if data.get("cloud") else "will NOT")
                          + " be sent to cloud AI.")
        return jsonify(ok=True)

    # ---------- computer ----------
    @app.get("/api/computer/system")
    def computer_system():
        return jsonify(sysinfo.stats())

    @app.get("/api/computer/permissions")
    def computer_permissions():
        return jsonify(core.computer.permissions_summary())

    @app.post("/api/computer/confirm")
    def computer_confirm():
        data = body() or {}
        try:
            pid = int(data.get("id"))
        except (TypeError, ValueError):
            return jsonify(ok=False, error="Bad id."), 400
        core.confirm_pending(pid, bool(data.get("approve")))
        return jsonify(ok=True)

    @app.post("/api/computer/enabled")
    def computer_enabled():
        data = body() or {}
        core.memory.set_setting("allow_computer", bool(data.get("enabled")))
        core.state.notify("info", "Computer actions " + ("enabled." if data.get("enabled") else "switched off."))
        return jsonify(ok=True)

    # ---------- memory ----------
    def mem_settings():
        return {"save_history": core.memory.get_setting("save_history"),
                "allow_commands": core.memory.get_setting("allow_commands")}

    @app.get("/api/memory")
    def memory_list():
        return jsonify(memories=core.memory.list_memories(), settings=mem_settings(),
                       categories=list(CATEGORIES))

    @app.post("/api/memory")
    def memory_add():
        data = body() or {}
        status, info = core.memory.add_memory(str(data.get("text", "")),
                                              str(data.get("category", "other")))
        if status == "saved":
            core.state.notify("ok", "Memory saved.")
            return jsonify(ok=True)
        return jsonify(ok=False, status=status, error=info), 400

    @app.post("/api/memory/update")
    def memory_update():
        data = body() or {}
        try:
            mem_id = int(data.get("id"))
        except (TypeError, ValueError):
            return jsonify(ok=False, error="Bad id."), 400
        status, info = core.memory.update_memory(mem_id, str(data.get("text", "")),
                                                 str(data.get("category", "other")))
        if status == "saved":
            return jsonify(ok=True)
        return jsonify(ok=False, status=status, error=info), 400

    @app.post("/api/memory/delete")
    def memory_delete():
        data = body() or {}
        try:
            mem_id = int(data.get("id"))
        except (TypeError, ValueError):
            return jsonify(ok=False, error="Bad id."), 400
        ok = core.memory.delete_memory(mem_id)
        if ok:
            core.state.notify("info", "Memory deleted.")
        return jsonify(ok=ok)

    @app.post("/api/memory/delete_all")
    def memory_delete_all():
        core.memory.delete_all_memories()
        core.state.notify("warn", "All memories deleted.")
        return jsonify(ok=True)

    @app.post("/api/memory/settings")
    def memory_settings():
        data = body() or {}
        for key in ("save_history", "allow_commands"):
            if key in data:
                core.memory.set_setting(key, bool(data[key]))
        return jsonify(ok=True, settings=mem_settings())

    @app.get("/api/memory/search")
    def memory_search():
        q = request.args.get("q", "")[:200]
        return jsonify(memories=core.memory.search_memories(q),
                       messages=core.memory.search_messages(q))

    @app.get("/api/history/sessions")
    def history_sessions():
        return jsonify(sessions=core.memory.list_sessions())

    @app.get("/api/history/session")
    def history_session():
        sid = request.args.get("id", "")[:40]
        return jsonify(messages=core.memory.get_session(sid))

    @app.post("/api/history/clear")
    def history_clear():
        core.memory.clear_history()
        core.state.notify("warn", "Saved conversation history deleted.")
        return jsonify(ok=True)

    return app
