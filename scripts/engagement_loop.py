#!/usr/bin/env python3
"""
engagement_loop.py — Engagement & Evergreen Refresh loop.

Runs 1-2 times per day (via GitHub Actions schedule):
1. Fetches recent comments on the latest YouTube video via YouTube Data API v3 (youtube.force-ssl).
2. Generates natural English replies matching channel_bible.json, ignoring spam/sensitive comments.
3. Extracts recurring questions to add new rows to Google Sheet with status=proposed_by_audience, source_origin=comment_insight.
4. Performs Evergreen Refresh: suggests title/description updates for older declining videos.

All secrets MUST come from environment variables — never hard-code.
"""

import os
import json
import pathlib
import sys
import time
import requests

# ---------------------------------------------------------------------------
# Configuration (all secrets come from environment variables)
# ---------------------------------------------------------------------------
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
YOUTUBE_REFRESH_TOKEN = os.environ.get("YOUTUBE_REFRESH_TOKEN", "")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
SHEET_ID = os.environ.get("SHEET_ID", "")

# Optional: n8n webhook for notifications
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def load_channel_bible():
    """Load channel_bible.json for tone/voice guidelines."""
    bible_path = pathlib.Path(__file__).parent.parent / "memory" / "channel_bible.json"
    if bible_path.exists():
        try:
            return json.loads(bible_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    # Fallback defaults
    return {
        "tone": {
            "voice": "professional yet accessible",
            "style": "conversational with data-driven insights",
            "forbidden_claims": ["overly promotional hype", "misleading claims", "copyrighted material without permission"],
        },
        "default_privacy_status": "private",
    }


def get_latest_video_id():
    """Return the video ID of the most recent upload.

    In production, call YouTube Data API v3: videos().list(mine=True, order=date, maxResults=1)
    """
    # Placeholder - in real implementation, use YouTube API
    # For now, we'll try to read from a local file or env
    return os.environ.get("LATEST_VIDEO_ID", "")


def fetch_comments(video_id, max_results=50):
    """Fetch recent comments for a video using YouTube Data API v3.

    Requires youtube.force-ssl scope.
    Returns list of dicts: [{id, text, author, published_at, like_count}, ...]
    """
    if not video_id:
        print("No video ID provided; skipping comment fetch.")
        return []

    if not YOUTUBE_REFRESH_TOKEN:
        print("WARNING: No YouTube refresh token; cannot fetch comments.")
        return []

    try:
        from googleapiclient.discovery import build
        from google.oauth2.credentials import Credentials

        # Build credentials from refresh token
        creds = Credentials(
            token=None,
            refresh_token=YOUTUBE_REFRESH_TOKEN,
            client_id=GOOGLE_CLIENT_ID,
            client_secret=GOOGLE_CLIENT_SECRET,
            token_uri="https://oauth2.googleapis.com/token",
        )

        youtube = build("youtube", "v3", credentials=creds)

        # Fetch comment threads
        request = youtube.commentThreads().list(
            part="snippet",
            videoId=video_id,
            maxResults=max_results,
            order="time",  # newest first
            textFormat="plainText",
        )
        response = request.execute()

        comments = []
        for item in response.get("items", []):
            snippet = item["snippet"]["topLevelComment"]["snippet"]
            comments.append({
                "id": item["snippet"]["topLevelComment"]["id"],
                "text": snippet.get("textDisplay", ""),
                "author": snippet.get("authorDisplayName", ""),
                "published_at": snippet.get("publishedAt", ""),
                "like_count": snippet.get("likeCount", 0),
            })
        return comments
    except Exception as e:
        print(f"Error fetching comments: {e}")
        return []


def is_spam_or_sensitive(text):
    """Check if a comment is spam or sensitive (should not be replied to)."""
    text_lower = text.lower()
    spam_indicators = [
        "http://", "https://", "www.", ".com", ".net", ".org",
        "subscribe", "sub4sub", "check my channel", "check out my",
        "make money", "earn $", "crypto", "bitcoin", "investment",
        "telegram", "whatsapp", "discord", "join my",
    ]
    sensitive_topics = [
        "suicide", "kill myself", "self harm", "depression",
        "abuse", "violence", "illegal", "drugs",
    ]
    for indicator in spam_indicators:
        if indicator in text_lower:
            return True
    for topic in sensitive_topics:
        if topic in text_lower:
            return True
    return False


def generate_reply(comment_text, channel_bible):
    """Generate a natural English reply to a comment using Gemini.

    The reply should match the channel's tone/voice and be helpful.
    """
    tone = channel_bible.get("tone", {})
    voice = tone.get("voice", "professional yet accessible")
    style = tone.get("style", "conversational with data-driven insights")
    forbidden = tone.get("forbidden_claims", [])

    prompt = f"""
You are replying to a YouTube comment on behalf of a B2B AI & Automation channel.
Channel voice: {voice}
Channel style: {style}
Forbidden claims: {', '.join(forbidden)}

Comment: "{comment_text}"

Write a friendly, helpful, natural English reply (1-3 sentences) that:
- Acknowledges the comment
- Adds value or thanks the viewer
- Encourages further engagement (asks a question or invites opinion)
- Does NOT contain any forbidden claims
- Does NOT sound robotic or generic
- Matches the channel's professional yet accessible tone

Return ONLY the reply text, no extra formatting or quotes.
"""
    try:
        import requests
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={GEMINI_API_KEY}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.7},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        reply = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        return reply
    except Exception as e:
        print(f"Gemini error generating reply: {e}")
        return "Thanks for your comment! We appreciate your feedback."


def post_reply(video_id, comment_id, reply_text):
    """Post a reply to a comment using YouTube Data API v3.

    Requires youtube.force-ssl scope.
    """
    if not YOUTUBE_REFRESH_TOKEN:
        print("WARNING: No YouTube refresh token; cannot post reply.")
        return False

    try:
        from googleapiclient.discovery import build
        from google.oauth2.credentials import Credentials

        creds = Credentials(
            token=None,
            refresh_token=YOUTUBE_REFRESH_TOKEN,
            client_id=GOOGLE_CLIENT_ID,
            client_secret=GOOGLE_CLIENT_SECRET,
            token_uri="https://oauth2.googleapis.com/token",
        )

        youtube = build("youtube", "v3", credentials=creds)

        request = youtube.comments().insert(
            part="snippet",
            body={
                "snippet": {
                    "parentId": comment_id,
                    "textOriginal": reply_text,
                }
            },
        )
        request.execute()
        print(f"Posted reply to comment {comment_id}")
        return True
    except Exception as e:
        print(f"Error posting reply: {e}")
        return False


def extract_video_ideas(comments):
    """Extract new video ideas from comments (comment_insight).

    Looks for questions, requests, pain points, and suggestions.
    Returns list of dicts: [{topic, keyword, broll_query, source_origin, ...}, ...]
    """
    ideas = []
    question_keywords = [
        "how", "what", "why", "when", "where", "which", "who",
        "can you", "could you", "would you", "please",
        "tutorial", "guide", "explain", "compare", "vs", "versus",
        "alternative", "replacement", "better", "best",
    ]

    for c in comments:
        text = c["text"].lower()
        # Check if it's a question or request
        is_question = any(kw in text for kw in question_keywords)
        has_question_mark = "?" in c["text"]

        if is_question or has_question_mark:
            # Extract a potential topic from the comment
            # Simple heuristic: take the first sentence or the whole comment if short
            sentences = c["text"].split(". ")
            topic_candidate = sentences[0] if sentences else c["text"]
            topic_candidate = topic_candidate.strip()[:100]  # Limit length

            # Generate a keyword from the topic
            keyword = topic_candidate.lower().replace("?", "").replace("!", "")[:50]

            ideas.append({
                "topic": topic_candidate,
                "keyword": keyword,
                "broll_query": f"modern tech workspace {keyword}",
                "status": "proposed_by_audience",
                "format_type": "short",
                "hook_15s": "",
                "titles_pack": "",
                "thumbnail_concept": "",
                "chapters_qa": "",
                "transcript_path": "",
                "end_screen_target": "",
                "target_rpm_tier": "medium",
                "competition_score": "5",
                "virality_score": "50",
                "source_origin": "comment_insight",
                "reply_status": "pending",
            })

    # Deduplicate by topic
    seen = set()
    unique_ideas = []
    for idea in ideas:
        if idea["topic"] not in seen:
            seen.add(idea["topic"])
            unique_ideas.append(idea)

    return unique_ideas


def add_ideas_to_sheet(sheet_id, ideas):
    """Add new video ideas to the Google Sheet with status=proposed_by_audience."""
    if not ideas:
        return 0

    try:
        import gspread
        from oauth2client.service_account import ServiceAccountCredentials

        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        credentials = ServiceAccountCredentials.from_json_keyfile_dict(
            {
                "type": "service_account",
                "private_key": os.environ.get("GOOGLE_CLIENT_SECRET", ""),
                "client_email": os.environ.get("GOOGLE_CLIENT_ID", ""),
            },
            scope,
        )
        client = gspread.authorize(credentials)
        sheet = client.open_by_key(sheet_id).worksheet("Sheet1")

        added = 0
        for idea in ideas:
            row = [
                idea.get("topic", ""),
                idea.get("keyword", ""),
                idea.get("broll_query", ""),
                idea.get("format_type", "short"),
                idea.get("hook_15s", ""),
                idea.get("titles_pack", ""),
                idea.get("thumbnail_concept", ""),
                idea.get("chapters_qa", ""),
                idea.get("transcript_path", ""),
                idea.get("end_screen_target", ""),
                idea.get("target_rpm_tier", "medium"),
                idea.get("competition_score", "5"),
                idea.get("virality_score", "50"),
                idea.get("source_origin", "comment_insight"),
                idea.get("reply_status", "pending"),
                idea.get("status", "proposed_by_audience"),
            ]
            sheet.append_row(row)
            added += 1
            print(f"Added idea to sheet: {idea['topic'][:50]}")

        return added
    except ImportError:
        print("gspread not available; cannot add ideas to Google Sheet.")
        return 0
    except Exception as e:
        print(f"Error adding ideas to sheet: {e}")
        return 0


def evergreen_refresh(sheet_id):
    """Suggest title/description updates for older declining videos.

    In production:
    - Find videos older than 30 days with low views/CTR
    - Analyze their current metadata
    - Suggest updated title/description/tags
    - Add as new rows with status=proposed_by_audience, source_origin=refresh
    """
    print("Evergreen refresh: checking for older videos to refresh...")

    # Placeholder implementation
    # In a real implementation, you would:
    # 1. Query YouTube Analytics API for videos with declining metrics
    # 2. Use Gemini to suggest updated metadata
    # 3. Add to sheet as refresh candidates

    # For now, just log that it ran
    print("Evergreen refresh: no videos to refresh yet (placeholder).")
    return []


def notify_n8n(webhook_url, payload):
    """Send a callback to n8n (optional)."""
    if not webhook_url:
        return
    try:
        requests.post(webhook_url, json=payload, timeout=30)
    except Exception as e:
        print(f"Webhook warning: {e}")


def main():
    """Main entry point for the engagement loop."""
    print("Starting engagement loop...")

    # Load channel bible for tone guidelines
    channel_bible = load_channel_bible()

    # 1. Get latest video ID
    video_id = get_latest_video_id()
    if not video_id:
        print("No latest video ID found; skipping comment processing.")
        # Still run evergreen refresh
        evergreen_refresh(SHEET_ID)
        return

    print(f"Processing comments for video: {video_id}")

    # 2. Fetch recent comments
    comments = fetch_comments(video_id, max_results=50)
    print(f"Fetched {len(comments)} comments.")

    # 3. Generate and post replies (skip spam/sensitive)
    replies_posted = 0
    for c in comments:
        if is_spam_or_sensitive(c["text"]):
            print(f"Skipping spam/sensitive comment: {c['text'][:50]}")
            continue

        reply = generate_reply(c["text"], channel_bible)
        print(f"Generated reply: {reply[:80]}...")

        if post_reply(video_id, c["id"], reply):
            replies_posted += 1
            time.sleep(1)  # Rate limiting

    print(f"Posted {replies_posted} replies.")

    # 4. Extract video ideas from comments
    ideas = extract_video_ideas(comments)
    print(f"Extracted {len(ideas)} new video ideas from comments.")

    # 5. Add ideas to Google Sheet
    if ideas:
        added = add_ideas_to_sheet(SHEET_ID, ideas)
        print(f"Added {added} ideas to Google Sheet.")

    # 6. Evergreen refresh
    evergreen_refresh(SHEET_ID)

    # 7. Notify n8n (optional)
    notify_n8n(
        WEBHOOK_URL,
        {
            "status": "engagement_complete",
            "video_id": video_id,
            "comments_processed": len(comments),
            "replies_posted": replies_posted,
            "ideas_extracted": len(ideas),
        },
    )

    print("Engagement loop complete.")


if __name__ == "__main__":
    main()
