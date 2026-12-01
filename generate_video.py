from PIL import Image as _I
if not hasattr(_I, "ANTIALIAS"):
    _I.ANTIALIAS = _I.LANCZOS

import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from gtts import gTTS
from moviepy.editor import ImageClip, AudioFileClip, CompositeVideoClip, concatenate_videoclips

WIDTH, HEIGHT = 1280, 720
FPS = 12
FONT_PATH = os.environ.get("THAI_FONT", "fonts/Sarabun-Bold.ttf")


def prepare_image(src, dst):
    """ย่อภาพให้ไม่เกิน 1280 px และบันทึกเป็น JPG ขนาดเล็ก"""
    img = Image.open(src).convert("RGB")
    img.thumbnail((WIDTH, HEIGHT))
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    canvas.paste(img, ((WIDTH - img.width) // 2, (HEIGHT - img.height) // 2))
    canvas.save(dst, "JPEG", quality=85)
    return dst


def subtitle_image(text, font_size=40):
    font = ImageFont.truetype(FONT_PATH, font_size)
    tmp = Image.new("RGBA", (1, 1))
    bbox = ImageDraw.Draw(tmp).textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0] + 40, bbox[3] - bbox[1] + 30
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((20, 15), text, font=font, fill="white",
                             stroke_width=2, stroke_fill="black")
    return np.array(img)


import subprocess

def build_scene(scene, index, work_dir):
    mp3_path = os.path.join(work_dir, f"narration_{index}.mp3")
    wav_path = os.path.join(work_dir, f"narration_{index}.wav")
    gTTS(text=scene["narration"], lang="th").save(mp3_path)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3_path,
                    "-ar", "44100", "-ac", "2", wav_path], check=True)
    narration = AudioFileClip(wav_path)
    duration = narration.duration

    paths = scene["image_paths"]
    slot = duration / len(paths)
    slides = []
    for j, p in enumerate(paths):
        img = prepare_image(p, os.path.join(work_dir, f"img_{index}_{j}.jpg"))
        slides.append(ImageClip(img).set_duration(slot))
    background = concatenate_videoclips(slides, method="compose").set_duration(duration)

    sub = ImageClip(subtitle_image(scene["subtitle"])).set_duration(duration)
    sub = sub.set_position(("center", HEIGHT - 100))

    return (
        CompositeVideoClip([background, sub], size=(WIDTH, HEIGHT))
        .set_audio(narration)
        .set_duration(duration)
    )


def render(scenes, out_path, work_dir, progress=None):
    os.makedirs(work_dir, exist_ok=True)
    total = len(scenes) + 1
    clips_files = []
    for i, s in enumerate(scenes):
        clip = build_scene(s, i, work_dir)
        part = os.path.join(work_dir, f"part_{i}.mp4")
        clip.write_videofile(part, fps=FPS, codec="libx264", audio_codec="aac",
                             preset="ultrafast", logger=None)
        clip.close()
        clips_files.append(part)
        if progress:
            progress(i + 1, total)

    from moviepy.editor import VideoFileClip
    parts = [VideoFileClip(p) for p in clips_files]
    final = concatenate_videoclips(parts, method="compose")
    final.write_videofile(out_path, fps=FPS, codec="libx264", audio_codec="aac",
                          preset="ultrafast", logger=None)
    for p in parts:
        p.close()
    if progress:
        progress(total, total)
    return out_path
