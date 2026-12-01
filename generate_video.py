from PIL import Image as _I
if not hasattr(_I, "ANTIALIAS"):
    _I.ANTIALIAS = _I.LANCZOS

import base64
import io
import os
import subprocess

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont
from gtts import gTTS
from moviepy.editor import (ImageClip, AudioFileClip, CompositeVideoClip,
                            concatenate_videoclips, VideoFileClip)

WIDTH, HEIGHT = 1080, 1920
FPS = 12
FONT_PATH = os.environ.get("THAI_FONT", "fonts/Sarabun-Bold.ttf")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
CARTOON_STYLE = ("Convert this image into a clean 2D cartoon illustration, "
                 "flat colors, bold outlines, webtoon style. Keep the composition. "
                 "Do not add any text or watermark.")

VOICES = {
    "normal": {"tld": "co.th", "slow": False},
    "slow":   {"tld": "co.th", "slow": True},
    "alt":    {"tld": "com",   "slow": False},
}


GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-2.5-flash-image"  # ตรวจชื่อโมเดลล่าสุดใน ai.google.dev


def cartoonize(src, dst):
    """แปลงเป็นการ์ตูนด้วย Gemini ถ้าล้มเหลวจะใช้ภาพเดิม"""
    if not GEMINI_API_KEY:
        return src
    try:
        with open(src, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode()
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
            headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
            json={
                "contents": [{"parts": [
                    {"text": CARTOON_STYLE},
                    {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}},
                ]}],
                "generationConfig": {"responseModalities": ["IMAGE"]},
            },
            timeout=300,
        )
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        img_data = next(p["inline_data"]["data"] for p in parts if "inline_data" in p)
        Image.open(io.BytesIO(base64.b64decode(img_data))).convert("RGB").save(dst, "JPEG", quality=88)
        return dst
    except Exception as e:
        print(f"cartoonize fallback: {e}", flush=True)
        return src


def prepare_image(src, dst):
    """ปรับภาพเป็นแนวตั้ง 1080x1920 โดยครอบกลาง"""
    img = Image.open(src).convert("RGB")
    scale = max(WIDTH / img.width, HEIGHT / img.height)
    img = img.resize((int(img.width * scale), int(img.height * scale)))
    left = (img.width - WIDTH) // 2
    top = (img.height - HEIGHT) // 2
    img = img.crop((left, top, left + WIDTH, top + HEIGHT))
    img.save(dst, "JPEG", quality=88)
    return dst


def subtitle_box(text, font_size=56):
    """กล่องข้อความแบบการ์ตูน พื้นขาวขอบดำ"""
    font = ImageFont.truetype(FONT_PATH, font_size)
    tmp = Image.new("RGBA", (1, 1))
    bbox = ImageDraw.Draw(tmp).textbbox((0, 0), text, font=font, spacing=10)
    w = min(bbox[2] - bbox[0] + 60, WIDTH - 80)
    h = bbox[3] - bbox[1] + 40
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=24, fill="white", outline="black", width=5)
    d.text((30, 14), text, font=font, fill="black", spacing=10)
    return np.array(img)


def build_scene(scene, index, work_dir, voice="normal"):
    mp3_path = os.path.join(work_dir, f"narration_{index}.mp3")
    wav_path = os.path.join(work_dir, f"narration_{index}.wav")
    v = VOICES.get(voice, VOICES["normal"])
    gTTS(text=scene["narration"], lang="th", tld=v["tld"], slow=v["slow"]).save(mp3_path)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3_path,
                    "-ar", "44100", "-ac", "2", wav_path], check=True)
    narration = AudioFileClip(wav_path)
    duration = narration.duration

    paths = scene["image_paths"]
    slot = duration / len(paths)
    slides = []
    for j, p in enumerate(paths):
        src = cartoonize(p, os.path.join(work_dir, f"cart_{index}_{j}.jpg"))
        img = prepare_image(src, os.path.join(work_dir, f"img_{index}_{j}.jpg"))
        slides.append(ImageClip(img).set_duration(slot))
    background = concatenate_videoclips(slides, method="compose").set_duration(duration)

    box = ImageClip(subtitle_box(scene["subtitle"])).set_duration(duration)
    box = box.set_position(("center", HEIGHT - box.h - 120))

    return (
        CompositeVideoClip([background, box], size=(WIDTH, HEIGHT))
        .set_audio(narration)
        .set_duration(duration)
    )


def render(scenes, out_path, work_dir, progress=None, voice="normal"):
    os.makedirs(work_dir, exist_ok=True)
    total = len(scenes) + 1
    parts = []
    for i, s in enumerate(scenes):
        clip = build_scene(s, i, work_dir, voice)
        part = os.path.join(work_dir, f"part_{i}.mp4")
        clip.write_videofile(part, fps=FPS, codec="libx264", audio_codec="aac",
                             preset="ultrafast", logger=None)
        clip.close()
        parts.append(part)
        if progress:
            progress(i + 1, total)

    clips = [VideoFileClip(p) for p in parts]
    final = concatenate_videoclips(clips, method="compose")
    final.write_videofile(out_path, fps=FPS, codec="libx264", audio_codec="aac",
                          preset="ultrafast", logger=None)
    for c in clips:
        c.close()
    if progress:
        progress(total, total)
    return out_path
