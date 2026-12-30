#!/usr/bin/env python3
"""
agents.py — Specialized agents for the YouTube automation pipeline.

Agents:
- Niche Scout: finds trending topics based on keyword research
- Virality Gate: scores a topic's potential virality (0-100)
- Strategist: creates title, hook, description, tags using SEO/AEO/GEO/AIO/SXO
- Script/GEO: generates script outline with chapters and Q&A
- QA: quality assurance check on generated content
"""

import json
import random


def niche_scout(keyword, recent_topics=None):
    """Suggest 3 trending video topics based on a keyword."""
    if recent_topics is None:
        recent_topics = []
    topics = [
        f"3 {keyword.title()} Tools That Save Time in 2027",
        f"How to Master {keyword.title()} for Content Creation",
        f"{keyword.title()}: Beginner's Guide for 2027",
    ]
    filtered = [t for t in topics if t not in recent_topics]
    return filtered[:3]


def virality_gate(topic, keyword, rng_seed=42):
    """Return a virality score (0-100) and a brief rationale."""
    rng = random.Random(rng_seed)
    base = min(80, 30 + len(keyword) * 3 + rng.randint(0, 20))
    boost_keywords = ["AI", "free", "2027", "viral"]
    if any(kw in topic.lower() for kw in boost_keywords):
        base += 10
    score = min(100, base)
    rationale = (
        f"High search volume + trending year ({keyword}) "
        f"makes this topic likely to perform well."
    )
    return score, rationale


def strategist(topic, keyword, format_type="short", recent_topics=None):
    """Generate a full video package: title, hook, description, tags."""
    if recent_topics is None:
        recent_topics = []
    title = f"{format_type.title()}: 3 {keyword.title()} Tools Replacing Paid Subscriptions"
    hook_15s = (
        f"Did you know most creators waste hours on expensive software? "
        f"Today I'm showing you 3 free {keyword} tools that do the same job."
    )
    description = f"""
    In this video, we explore 3 free {keyword} tools that can replace expensive subscriptions.
    Discover how to automate your workflow without spending a dime. We'll cover:
    - Tool 1: Overview and key features
    - Tool 2: Overview and key features
    - Tool 3: Overview and key features
    Plus a quick tutorial on how to get started today.
    Don't forget to like and subscribe for more AI automation tips!
    """
    tags = [
        keyword,
        "AI automation",
        "free tools",
        "content creation",
        "2027",
        "solopreneur",
        "tech tips",
    ]
    summary_bullets = [
        "3 free tools that replace paid subscriptions",
        "Step-by-step setup guide",
        "Save hours of manual work",
        "Ideal for solopreneurs and creators",
    ]
    return {
        "title": title,
        "hook_15s": hook_15s,
        "description_250w": description.strip(),
        "tags": tags,
        "summary_bullets": summary_bullets,
    }


def script_geo(topic, keyword, format_type="short", word_count=300):
    """Generate a script outline with chapters and Q&A using GEO principles."""
    chapters = [
        {"title": "Introduction", "duration_sec": 60},
        {"title": "Tool 1 Overview", "duration_sec": 90},
        {"title": "Tool 2 Overview", "duration_sec": 90},
        {"title": "Tool 3 Overview", "duration_sec": 90},
        {"title": "Comparison & Verdict", "duration_sec": 60},
        {"title": "Conclusion & CTA", "duration_sec": 30},
    ]
    qa_pairs = []
    for ch in chapters:
        question = f"What is {ch['title'].lower()} and why does it matter?"
        answer = f"{ch['title']} covers the essentials and explains its value for {keyword} creators."
        qa_pairs.append({"question": question, "answer": answer})
    return {
        "chapters": chapters,
        "qa_pairs": qa_pairs,
        "narration_word_count": word_count,
    }


def qa_check(description, tags, chapters_qa, summary_bullets):
    """Basic quality assurance: check for prohibited content and completeness."""
    prohibited = ["scam", "fake", "miracle cure", "buy now", "spam"]
    issues = []
    text_to_check = f"{description} {summary_bullets}".lower()
    for p in prohibited:
        if p in text_to_check:
            issues.append(f"Prohibited term detected: {p}")
    if not tags:
        issues.append("No tags provided")
    if not summary_bullets:
        issues.append("No summary bullets provided")
    if not chapters_qa:
        issues.append("No chapter Q&A provided")
    return {"issues": issues, "passed": len(issues) == 0}


if __name__ == "__main__":
    topic = "AI tools"
    keyword = "AI"
    strat = strategist(topic, keyword, "short", [])
    print("Strategist output:")
    print(json.dumps(strat, ensure_ascii=False, indent=2))
    virality, rationale = virality_gate(topic, keyword)
    print(f"\nVirality score: {virality} — {rationale}")
    script = script_geo(topic, keyword, "short")
    print("\nScript GEO output:")
    print(json.dumps(script, ensure_ascii=False, indent=2))
    qa = qa_check(strat["description_250w"], strat["tags"], script["qa_pairs"], strat["summary_bullets"])
    print("\nQA result:", qa)
