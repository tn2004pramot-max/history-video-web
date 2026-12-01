import json
import os
import threading
import uuid
from functools import wraps
from flask import Flask, render_template, request, send_file, abort, session, redirect, jsonify
from generate_video import render

BASE = os.path.dirname(os.path.abspath(__file__))
JOBS = os.path.join(BASE, "jobs")
os.makedirs(JOBS, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024
app.secret_key = os.environ["SECRET_KEY"]
APP_PASSWORD = os.environ["APP_PASSWORD"]

jobs = {}


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("ok"):
            return redirect("/login")
        return fn(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("password") == APP_PASSWORD:
            session["ok"] = True
            return redirect("/")
        return render_template("login.html", error="รหัสผ่านไม่ถูกต้อง")
    return render_template("login.html", error=None)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.route("/")
@login_required
def index():
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
@login_required
def generate():
    config_file = request.files.get("config")
    if not config_file:
        return jsonify(error="ต้องอัปโหลด scenes.json"), 400

    config = json.load(config_file)
    job_id = uuid.uuid4().hex
    job_dir = os.path.join(JOBS, job_id)
    os.makedirs(job_dir)

        scenes = []
    for i, s in enumerate(config["scenes"]):
        files = request.files.getlist(f"image_{i}")
        if not files:
            return jsonify(error=f"ขาดภาพของฉากที่ {i + 1}"), 400
        img_paths = []
        for j, img in enumerate(files):
            ext = os.path.splitext(img.filename)[1].lower() or ".jpg"
            p = os.path.join(job_dir, f"scene_{i}_{j}{ext}")
            img.save(p)
            img_paths.append(p)
        scenes.append({
            "image_paths": img_paths,
            "narration": s["narration"],
            "subtitle": s["subtitle"],
        })

    out_path = os.path.join(job_dir, "history_video.mp4")
    jobs[job_id] = {"status": "running", "progress": 0, "total": len(scenes) + 1, "error": None, "path": out_path}

    def worker():
        def on_progress(done, total):
            jobs[job_id]["progress"] = done
            jobs[job_id]["total"] = total
        try:
            render(scenes, out_path, os.path.join(job_dir, "temp"), progress=on_progress)
            jobs[job_id]["status"] = "done"
        except Exception as e:
            jobs[job_id]["status"] = "error"
            jobs[job_id]["error"] = str(e)

    threading.Thread(target=worker, daemon=True).start()
    return jsonify(job_id=job_id)


@app.route("/status/<job_id>")
@login_required
def status(job_id):
    job = jobs.get(job_id)
    if not job:
        abort(404)
    return jsonify({k: job[k] for k in ("status", "progress", "total", "error")})


@app.route("/download/<job_id>")
@login_required
def download(job_id):
    job = jobs.get(job_id)
    if not job or job["status"] != "done":
        abort(404)
    return send_file(job["path"], as_attachment=True, download_name="history_video.mp4")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
