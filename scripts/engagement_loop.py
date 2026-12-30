#!/usr/bin/env python3
"""
engagement_loop.py — Engagement & Evergreen Refresh loop.

Runs 1-2 times per day (via GitHub Actions schedule):
1. Fetches recent comments on the latest YouTube video.
2. Generates AI replies (via Gemini API) and posts them.
3. Extracts new video ideas from comments (comment_insight).
4. Performs an Evergreen Refresh: re-promotes older videos with updated metadata.
"""

import os
import json
import pathlib
import sys
import time

import requests

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import agents
import memory_manager

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
YOUTUBE_REFRESH_TOKEN = os.environ.get("YOUTUBE_REFRESH_TOKEN", "")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
SHEET_ID = os.environ.get("SHEET_ID", "")


def get_latest_video_id():
    """Return the video ID of the most recent upload (placeholder)."""
    # In production, call YouTube Data API v3: videos().list(mine=True)
    return "dQw4w9WgXcQ"  # placeholder


def fetch_comments(video_id):
    """Fetch recent comments for a video (placeholder)."""
    # In production, call YouTube Data API v3: commentThreads().list()
    return [
        {"id": "c1", "text": "Great video! Can you cover more free AI tools?"},
        {"id": "c2", "text": "What about automation for small businesses?"},
    ]


def generate_reply(comment_text, api_key):
    """Generate an AI reply to a comment using Gemini."""
    prompt = f"Write a friendly, helpful reply to this YouTube comment: '{comment_text}'"
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent"
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        print(f"Gemini error: {e}")
        return "Thanks for your comment! We appreciate your feedback."


def post_reply(video_id, comment_id, reply_text):
    """Post a reply to a comment (placeholder)."""
    # In production, call YouTube Data API v3: comments().insert()
    print(f"Would reply to comment {comment_id}: {reply_text[:50]}...")


def extract_video_ideas(comments):
    """Extract new video ideas from comments (comment_insight)."""
    ideas = []
    for c in comments:
        text = c["text"].lower()
        if "how" in text or "what" in text or "can you" in text:
            ideas.append({"source": "comment_insight", "text": c["text"]})
    return ideas


def evergreen_refresh(sheet_id):
    """Re-promote older videos with updated metadata (placeholder)."""
    # In production: find videos older than 30 days with low views,
    # update title/description/tags, and re-share.
    print("Evergreen refresh: no videos to refresh yet.")


def main():
    print("Starting engagement loop...")

    # 1. Get latest video
    video_id = get_latest_video_id()

    # 2. Fetch comments
    comments = fetch_comments(video_id)
    print(f"Fetched {len(comments)} comments.")

    # 3. Generate and post replies
    for c in comments:
        reply = generate_reply(c["text"], GEMINI_API_KEY)
        post_reply(video_id, c["id"], reply)
        time.sleep(1)  # rate limit

    # 4. Extract video ideas
    ideas = extract_video_ideas(comments)
    print(f"Extracted {len(ideas)} new video ideas.")
    for idea in ideas:
        print(f"  - {idea['text']}")

    # 5. Evergreen refresh
    evergreen_refresh(SHEET_ID)

    print("Engagement loop complete.")


if __name__ == "__main__":
    main()
