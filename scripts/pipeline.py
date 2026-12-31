#!/usr/bin/env python3
"""
pipeline.py — Main orchestrator for the Zero-Cost YouTube Automation Engine.
"""
import json
import os
import random
import time
from typing import Any

import requests

DEFAULT_GEMINI_MODEL = "gemini-3.6-flash"
GEMINI_API_VERSION = "v1beta"

SHEET_ID = os.environ.get("SHEET_ID", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def call_gemini(
    prompt: str,
    *,
    model: str | None = None,
    api_key: str | None = None,
    response_json: bool = False,
    temperature: float = 0.4,
    timeout: int = 60,
    max_retries: int = 4,
) -> str:
    """
    Calls Gemini generateContent REST API using GEMINI_MODEL (default: gemini-3.6-flash)
    with retry/backoff on transient 429/5xx errors.
    """
    resolved_key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not resolved_key:
        raise RuntimeError("Missing GEMINI_API_KEY environment variable.")

    resolved_model = (
        model
        or os.getenv("GEMINI_MODEL")
        or DEFAULT_GEMINI_MODEL
    ).strip()
    if resolved_model.startswith("models/"):
        resolved_model = resolved_model.removeprefix("models/")

    url = (
        f"https://generativelanguage.googleapis.com/{GEMINI_API_VERSION}/"
        f"models/{resolved_model}:generateContent"
    )

    generation_config: dict[str, Any] = {"temperature": temperature}
    if response_json:
        generation_config["responseMimeType"] = "application/json"

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }

    delay = 1.5
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(
                url,
                params={"key": resolved_key},
                json=payload,
                timeout=timeout,
            )
            if resp.status_code == 429 or 500 <= resp.status_code < 600:
                if attempt == max_retries:
                    resp.raise_for_status()
                sleep_for = delay + random.uniform(0.0, 0.5)
                time.sleep(sleep_for)
                delay = min(30.0, delay * 2)
                continue

            resp.raise_for_status()
            data = resp.json()

            candidates = data.get("candidates") or []
            if not candidates:
                raise RuntimeError(f"Gemini returned no candidates: {data}")

            parts = (candidates[0].get("content") or {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
            if not text:
                raise RuntimeError(f"Gemini returned empty text: {data}")

            return _strip_json_fences(text) if response_json else text

        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
            if attempt == max_retries:
                raise
            time.sleep(delay + random.uniform(0.0, 0.5))
            delay = min(30.0, delay * 2)

    if last_error:
        raise last_error
    raise RuntimeError("Unexpected failure in call_gemini.")


def get_env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _get_gspread_client():
    import gspread
    from google.oauth2.service_account import Credentials

    sa_json = get_env("GCP_SA_JSON")
    if not sa_json:
        raise RuntimeError("Missing GCP_SA_JSON environment variable.")

    creds = Credentials.from_service_account_info(
        json.loads(sa_json),
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ],
    )
    return gspread.authorize(creds)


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


def ensure_sheet_headers(worksheet):
    existing = worksheet.row_values(1)
    if not existing:
        worksheet.insert_row(REQUIRED_SHEET_HEADERS + ["status"], 1)
        return
    missing = [h for h in REQUIRED_SHEET_HEADERS if h not in existing]
    if missing:
        headers = existing + missing + (["status"] if "status" not in existing else [])
        worksheet.update("A1", [headers])


def read_ready_row(sheet_id: str) -> dict | None:
    client = _get_gspread_client()
    sheet = client.open_by_key(sheet_id).worksheet("Sheet1")
    ensure_sheet_headers(sheet)
    rows = sheet.get_all_records()
    for row in rows:
        if row.get("reply_status") == "ready":
            return row
    return None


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
    raw = call_gemini(prompt, api_key=api_key, response_json=True)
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
    raw = call_gemini(prompt, api_key=api_key, response_json=True)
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
