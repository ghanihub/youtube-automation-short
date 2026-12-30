#!/usr/bin/env python3
"""
media_engine.py — Media generation using edge-tts, Pollinations, and FFmpeg.
"""

import pathlib
import subprocess
import urllib.parse

import requests


def generate_tts_and_subtitles(script, voice, audio_path, srt_path):
    """Generate MP3 narration and SRT subtitles using edge-tts."""
    import edge_tts

    communicate = edge_tts.Communicate(text=script, voice=voice)
    with open(audio_path, "wb") as f:
        for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])

    submaker = edge_tts.SubMaker()
    communicate2 = edge_tts.Communicate(text=script, voice=voice)
    for chunk in communicate2.stream():
        if chunk["type"] in ("WordBoundary", "SentenceBoundary"):
            submaker.feed(chunk)

    srt_content = submaker.get_srt()
    if not srt_content.strip():
        lines = script.split(". ")
        srt_lines = []
        for i, line in enumerate(lines):
            if line.strip():
                srt_lines.append(f"{i+1}\n00:00:00,000 --> 00:00:{15*(i+1):02d},000\n{line.strip()}\n")
        srt_content = "\n".join(srt_lines)

    srt_path.write_text(srt_content, encoding="utf-8")


def get_audio_duration(audio_path):
    """Return the duration of an audio file in seconds using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return max(float(result.stdout.strip()), 4.0)


def download_pollinations_images(prompts, work_dir):
    """Download vertical (9:16) images from Pollinations AI."""
    work_dir = pathlib.Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    images = []
    safe_prompts = prompts[:6]
    for idx, prompt in enumerate(safe_prompts, start=1):
        encoded = urllib.parse.quote(f"{prompt} vertical 9:16, high contrast, crisp&width=1080&height=1920&nologo=true")
        url = f"https://image.pollinations.ai/prompt/{encoded}"
        out_file = work_dir / f"img_{idx}.jpg"
        try:
            resp = requests.get(url, timeout=90)
            resp.raise_for_status()
            out_file.write_bytes(resp.content)
            images.append(str(out_file.resolve()))
        except Exception as e:
            print(f"Failed to download image {idx}: {e}")
    return images


def build_concat_file(image_paths, duration, concat_path):
    """Build the FFmpeg concat text file from image paths."""
    concat_path = pathlib.Path(concat_path)
    concat_path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    per_image = duration / len(image_paths) if image_paths else duration
    for img in image_paths:
        lines.append(f"file '{img}'")
        lines.append(f"duration {per_image:.3f}")
    lines.append(f"file '{image_paths[0]}'")
    lines.append("")
    concat_path.write_text("\n".join(lines), encoding="utf-8")


def render_video(concat_file, audio_path, srt_file, output_path):
    """Render the final MP4 video using FFmpeg."""
    concat_file = pathlib.Path(concat_file)
    audio_path = pathlib.Path(audio_path)
    srt_file = pathlib.Path(srt_file)
    output_path = pathlib.Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    vf_filter = (
        f"scale=1080:1920:force_original_aspect_ratio=increase,"
        f"crop=1080:1920,"
        f"subtitles={srt_file}:force_style='Alignment=2,FontSize=18,"
        f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,MarginV=90'"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_file),
        "-i", str(audio_path),
        "-vf", vf_filter,
        "-c:v", "libx264",
        "-preset", "fast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(output_path),
    ]
    subprocess.run(cmd, check=True)
