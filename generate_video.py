from PIL import Image as _I
if not hasattr(_I, "ANTIALIAS"):
    _I.ANTIALIAS = _I.LANCZOS

import os
import numpy as np
from PIL import ImageDraw, ImageFont
from gtts import gTTS
from moviepy.editor import ImageClip, AudioFileClip, CompositeVideoClip, concatenate_videoclips

WIDTH, HEIGHT = 1920, 1080
FPS = 24
FONT_PATH = os.environ.get("THAI_FONT", "fonts/Sarabun-Bold.ttf")


def make_narration(text, path):
    gTTS(text=text, lang="th").save(path)
    clip = AudioFileClip(path)
    # ป้องกันปัญหาการอ่านความยาวที่คลาดเคลื่อนของ MP3
    clip = clip.set_duration(clip.duration)
    return clip


def subtitle_image(text, font_size=56):
    font = ImageFont.truetype(FONT_PATH, font_size)
    tmp = _I.new("RGBA", (1, 1))
    bbox = ImageDraw.Draw(tmp).textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0] + 40, bbox[3] - bbox[1] + 30
    img = _I.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((20, 15), text, font=font, fill="white",
                             stroke_width=3, stroke_fill="black")
    return np.array(img)


def ken_burns(image_path, duration):
    clip = ImageClip(image_path).resize(height=HEIGHT)
    if clip.w < WIDTH:
        clip = clip.resize(width=WIDTH)
    clip = clip.set_duration(duration)
    return clip.resize(lambda t: 1 + 0.05 * t / duration).set_position("center")


def build_scene(scene, index, work_dir):
    audio_path = os.path.join(work_dir, f"narration_{index}.mp3")
    narration = make_narration(scene["narration"], audio_path)
    audio_len = narration.duration
    duration = audio_len + 0.5

    # ตัดเสียงให้สั้นกว่าเฟรมภาพเล็กน้อยเพื่อกันการอ่านเกินขอบไฟล์
    audio = narration.subclip(0, audio_len - 0.05)

    background = ken_burns(scene["image_path"], duration).resize(newsize=(WIDTH, HEIGHT))
    sub = ImageClip(subtitle_image(scene["subtitle"])).set_duration(duration)
    sub = sub.set_position(("center", HEIGHT - 150))

    return (
        CompositeVideoClip([background, sub], size=(WIDTH, HEIGHT))
        .set_audio(audio)
        .set_duration(duration)
    )


def render(scenes, out_path, work_dir, progress=None):
    """progress(i, total) เรียกทุกครั้งที่เสร็จหนึ่งฉาก"""
    os.makedirs(work_dir, exist_ok=True)
    clips = []
    for i, s in enumerate(scenes):
        clips.append(build_scene(s, i, work_dir))
        if progress:
            progress(i + 1, len(scenes) + 1)
    final = concatenate_videoclips(clips, method="compose")
    final.write_videofile(out_path, fps=FPS, codec="libx264", audio_codec="aac", logger=None)
    for c in clips:
        c.close()
    if progress:
        progress(len(scenes) + 1, len(scenes) + 1)
    return out_path
