#!/usr/bin/env python3
"""
media_engine.py — FOSS Media Engine for the Zero-Cost YouTube Automation Engine.

Functions:
- generate_tts_and_srt(text, out_mp3, out_srt, voice='en-US-ChristopherNeural')
- fetch_visuals(prompts, out_dir)  # Pollinations.ai (no API key) with fallback to 02_assets_reusable
- render_video(images, audio_path, srt_path, out_mp4, format_type='short')
- Dry-run support via DRY_RUN env var to avoid heavy resource consumption.
"""

import os
import pathlib
import subprocess
import urllib.parse
import requests

# Dry-run mode: set DRY_RUN=1 to skip heavy operations
DRY_RUN = os.environ.get("DRY_RUN", "0") in ("1", "true", "True", "yes")

# Fallback assets directory (02_assets_reusable)
FALLBACK_ASSETS_DIR = os.environ.get("FALLBACK_ASSETS_DIR", "02_assets_reusable")

# Output dimensions per format type
FORMAT_DIMENSIONS = {
    "short": (1080, 1920),
    "long_8_20m": (1920, 1080),
    "comparison": (1920, 1080),
}


def generate_tts_and_srt(text, out_mp3, out_srt, voice="en-US-ChristopherNeural"):
    """Generate MP3 narration and SRT subtitles using edge-tts."""
    out_mp3 = pathlib.Path(out_mp3)
    out_srt = pathlib.Path(out_srt)
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    out_srt.parent.mkdir(parents=True, exist_ok=True)

    if DRY_RUN:
        # Write placeholder files for dry-run
        out_mp3.write_bytes(b"")
        out_srt.write_text(
            "1\n00:00:00,000 --> 00:00:05,000\n[dry-run placeholder]\n",
            encoding="utf-8",
        )
        print(f"[DRY-RUN] TTS/SRT skipped; placeholders written: {out_mp3}, {out_srt}")
        return {"mp3": str(out_mp3), "srt": str(out_srt), "dry_run": True}

    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice)
    submaker = edge_tts.SubMaker()
    with open(out_mp3, "wb") as f:
        for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)

    srt_content = submaker.get_srt()
    if not srt_content.strip():
        # Fallback: simple timed SRT
        lines = [s.strip() for s in text.split(". ") if s.strip()]
        srt_lines = []
        for i, line in enumerate(lines):
            start = i * 5
            end = start + 5
            srt_lines.append(
                f"{i+1}\n00:00:{start:02d},000 --> 00:00:{end:02d},000\n{line}\n"
            )
        srt_content = "\n".join(srt_lines)

    out_srt.write_text(srt_content, encoding="utf-8")
    return {"mp3": str(out_mp3), "srt": str(out_srt), "dry_run": False}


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


def _fallback_visuals(out_dir, count):
    """Return local fallback images from 02_assets_reusable."""
    out_dir = pathlib.Path(out_dir)
    fallback_dir = pathlib.Path(FALLBACK_ASSETS_DIR)
    candidates = []
    if fallback_dir.exists():
        for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
            candidates.extend(sorted(fallback_dir.glob(ext)))
    if not candidates:
        # Create a simple placeholder image using FFmpeg color source
        placeholder = out_dir / "fallback_placeholder.jpg"
        if not placeholder.exists():
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi",
                    "-i", "color=c=0x1a1a2e:s=1080x1920:d=1",
                    "-frames:v", "1", str(placeholder),
                ],
                check=False,
                capture_output=True,
            )
        candidates = [placeholder]
    # Cycle through candidates to reach count
    result = []
    for i in range(count):
        result.append(str(candidates[i % len(candidates)].resolve()))
    return result


def fetch_visuals(prompts, out_dir):
    """Fetch images from Pollinations.ai (no API key) with safe fallback."""
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if DRY_RUN:
        print(f"[DRY-RUN] fetch_visuals skipped for {len(prompts)} prompts")
        return _fallback_visuals(out_dir, max(1, len(prompts)))

    images = []
    for idx, prompt in enumerate(prompts, start=1):
        encoded = urllib.parse.quote(
            f"{prompt} vertical 9:16, high contrast, crisp, no text"
        )
        url = (
            f"https://image.pollinations.ai/prompt/{encoded}"
            f"?width=1080&height=1920&nologo=true"
        )
        out_file = out_dir / f"img_{idx}.jpg"
        try:
            resp = requests.get(url, timeout=90)
            resp.raise_for_status()
            out_file.write_bytes(resp.content)
            images.append(str(out_file.resolve()))
        except Exception as e:
            print(f"Pollinations download failed for prompt {idx}: {e}")

    if not images:
        print("All Pollinations downloads failed; using fallback assets.")
        images = _fallback_visuals(out_dir, max(1, len(prompts)))

    return images


def render_video(images, audio_path, srt_path, out_mp4, format_type="short"):
    """Render the final MP4 using FFmpeg with scene changes every 3-5s and burned SRT."""
    out_mp4 = pathlib.Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    width, height = FORMAT_DIMENSIONS.get(format_type, FORMAT_DIMENSIONS["short"])

    if DRY_RUN:
        print(
            f"[DRY-RUN] render_video skipped: {len(images)} images, "
            f"format={format_type}, {width}x{height}"
        )
        out_mp4.write_bytes(b"")
        return {"mp4": str(out_mp4), "dry_run": True, "width": width, "height": height}

    if not images:
        raise ValueError("No images provided for render_video")

    # Build concat file with scene change every 3-5 seconds
    concat_path = out_mp4.parent / "concat.txt"
    duration = get_audio_duration(audio_path)
    n = len(images)
    per_image = max(3.0, min(5.0, duration / max(1, n)))
    lines = []
    for img in images:
        lines.append(f"file '{img}'")
        lines.append(f"duration {per_image:.3f}")
    lines.append(f"file '{images[0]}'")
    concat_path.write_text("\n".join(lines), encoding="utf-8")

    vf_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        f"subtitles={srt_path}:force_style='Alignment=2,FontSize=18,"
        f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,MarginV=90'"
    )

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_path),
        "-i", str(audio_path),
        "-vf", vf_filter,
        "-c:v", "libx264",
        "-preset", "fast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return {"mp4": str(out_mp4), "dry_run": False, "width": width, "height": height}


if __name__ == "__main__":
    # Simple self-test / dry-run
    print("media_engine.py self-test")
    print("DRY_RUN =", DRY_RUN)
    print("Formats:", list(FORMAT_DIMENSIONS.keys()))
