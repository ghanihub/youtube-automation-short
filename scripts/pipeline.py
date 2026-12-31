#!/usr/bin/env python3
"""
pipeline.py — Main orchestrator for the Zero-Cost YouTube Automation Engine.
"""

import json
import os
import pathlib
import subprocess
import urllib.parse
import requests

SHEET_ID = os.environ.get("SHEET_ID", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
YOUTUBE_REFRESH_TOKEN = os.environ.get("YOUTUBE_REFRESH_TOKEN", "")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")
DRIVE_FOLDER_WORKING_ID = os.environ.get("DRIVE_FOLDER_WORKING_ID", "")

REQUIRED_SHEET_HEADERS = [
    "topic",
    "keyword",
    "format_type",
    "hook_15s",
    "titles_pack",
    "thumbnail_concept",
    "chapters_qa",
    "transcript_path",
    "end_screen_target",
    "target_rpm_tier",
    "competition_score",
    "virality_score",
    "source_origin",
    "reply_status",
]


def get_env(name, default=""):
    return os.environ.get(name, default)


def _get_gspread_client():
    import gspread
    from oauth2client.service_account import ServiceAccountCredentials

    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive",
    ]
    private_key = os.environ.get("GOOGLE_CLIENT_SECRET", "").replace("\\n", "\n")
    credentials = ServiceAccountCredentials.from_json_keyfile_dict(
        {
            "type": "service_account",
            "private_key": private_key,
            "client_email": os.environ.get("GOOGLE_CLIENT_ID", ""),
        },
        scope,
    )
    return gspread.authorize(credentials)


def ensure_sheet_headers(worksheet):
    """Ensure the 14 required strategy columns exist in row 1 of the worksheet."""
    existing = worksheet.row_values(1)
    if not existing:
        worksheet.append_row(REQUIRED_SHEET_HEADERS)
        return REQUIRED_SHEET_HEADERS

    updated = list(existing)
    changed = False
    for col in REQUIRED_SHEET_HEADERS:
        if col not in updated:
            updated.append(col)
            changed = True

    if changed:
        for idx, header in enumerate(updated, start=1):
            if idx > len(existing) or existing[idx - 1] != header:
                worksheet.update_cell(1, idx, header)
    return updated


def read_ready_row(sheet_id):
    try:
        client = _get_gspread_client()
        sheet = client.open_by_key(sheet_id).worksheet("Sheet1")
        ensure_sheet_headers(sheet)
        rows = sheet.get_all_records()
        for row in rows:
            if str(row.get("status", "")).lower() == "ready":
                return dict(row)
        return {}
    except ImportError:
        return {
            "topic": get_env(
                "FALLBACK_TOPIC",
                "3 Free AI Tools That Replace Paid Subscriptions in 2027",
            ),
            "keyword": get_env("FALLBACK_KEYWORD", "free ai tools 2027"),
            "broll_query": get_env(
                "FALLBACK_BROLL", "modern laptop ai workspace dark aesthetic"
            ),
            "status": "ready",
            "format_type": get_env("FALLBACK_FORMAT", "short"),
        }


def call_gemini(prompt, api_key):
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-1.5-flash:generateContent?key={api_key}"
    )
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.7,
            "responseMimeType": "application/json",
        },
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    candidates = data.get("candidates") or []
    parts = (candidates[0].get("content") or {}).get("parts") if candidates else None
    if not parts:
        raise RuntimeError("Unexpected Gemini response structure")
    return parts[0]["text"]


def notify_n8n(webhook_url, payload):
    if not webhook_url:
        return
    try:
        requests.post(webhook_url, json=payload, timeout=30)
    except Exception as e:
        print(f"Webhook warning: {e}")


def virality_critic_gate(topic, keyword, api_key, threshold=80):
    prompt = (
        "You are the Virality Critic Gate for a B2B YouTube automation channel.\n"
        f"Topic: {topic}\nKeyword: {keyword}\n"
        'Return ONLY JSON: {"score": 0, "decision": "pass|needs_review|stop", "rationale": ""}'
    )
    raw = call_gemini(prompt, api_key)
    try:
        result = json.loads(raw)
        score = int(result.get("score", 0))
        decision = result.get("decision", "stop")
        rationale = result.get("rationale", "")
    except Exception:
        score = 50
        decision = "stop"
        rationale = "Failed to parse Gemini response; conservative stop."
    return decision, score, rationale


def strategist_and_script_agent(topic, keyword, format_type, api_key):
    schema_template = json.dumps(
        {
            "title": "...",
            "hook_15s": "...",
            "titles_pack": ["...", "...", "..."],
            "thumbnail_concept": "...",
            "chapters_qa": ["...", "..."],
            "transcript_path": "...",
            "end_screen_target": "...",
            "target_rpm_tier": "high",
            "competition_score": "3",
            "virality_score": "85",
            "source_origin": "trend_scout",
            "reply_status": "pending",
            "summary_bullets": ["...", "..."],
            "narration": "...",
            "prompts": ["prompt1", "prompt2", "prompt3", "prompt4"],
            "description_250w": "...",
            "tags": ["...", "..."],
        },
        indent=2,
    )
    prompt = (
        "You are a YouTube growth strategist for a B2B channel. "
        "Generate a complete video package in STRICT JSON format.\n"
        f"Topic: {topic}\n"
        f"Keyword: {keyword}\n"
        f"Format type: {format_type}\n"
        "Return STRICT JSON matching this schema with no extra prose:\n"
        f"{schema_template}"
    )
    raw = call_gemini(prompt, api_key)
    data = json.loads(raw)
    expected = {
        "title",
        "hook_15s",
        "titles_pack",
        "thumbnail_concept",
        "chapters_qa",
        "transcript_path",
        "end_screen_target",
        "target_rpm_tier",
        "competition_score",
        "virality_score",
        "source_origin",
        "reply_status",
        "summary_bullets",
        "narration",
        "prompts",
        "description_250w",
        "tags",
    }
    missing = expected - set(data.keys())
    if missing:
        raise ValueError(f"Missing keys from Gemini: {missing}")
    return data


def update_sheet_row(sheet_id, row_data, status="published"):
    try:
        client = _get_gspread_client()
        sheet = client.open_by_key(sheet_id).worksheet("Sheet1")
        ensure_sheet_headers(sheet)
        rows = sheet.get_all_records()
        for i, row in enumerate(rows, start=2):
            if row.get("topic") == row_data.get("topic"):
                status_cell = sheet.find("status")
                if status_cell:
                    sheet.update_cell(i, status_cell.col, status)
                return True
        sheet.append_row(
            [row_data.get(k, "") for k in REQUIRED_SHEET_HEADERS] + [status]
        )
        return True
    except ImportError:
        print("gspread not available; cannot update Google Sheet.")
        return False


def main(dry_run=False):
    row = read_ready_row(SHEET_ID)
    if not row:
        print("No row with status 'ready' found in the Google Sheet.")
        return
    topic = row.get("topic", "Untitled")
    keyword = row.get("keyword", "")
    format_type = row.get("format_type", "short")
    decision, score, rationale = virality_critic_gate(topic, keyword, GEMINI_API_KEY)
    if decision != "pass":
        update_sheet_row(SHEET_ID, {"topic": topic}, status="needs_review")
        return
    package = strategist_and_script_agent(topic, keyword, format_type, GEMINI_API_KEY)
    notify_n8n(
        WEBHOOK_URL,
        {
            "status": "prepared",
            "title": package.get("title", topic),
            "format_type": format_type,
            "dry_run": dry_run,
        },
    )


if __name__ == "__main__":
    dry = "--dry-run" in os.sys.argv or os.environ.get("DRY_RUN", "").lower() in (
        "1",
        "true",
        "yes",
    )
    main(dry_run=dry)
