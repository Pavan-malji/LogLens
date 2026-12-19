import os

import requests
from dotenv import load_dotenv

load_dotenv()

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def explain(top_changes):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    model = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")

    lines = "\n".join(
        f"- {c['template']}: {c['count']} this minute (usual {c['mean']}, z-score {c['z']})"
        for c in top_changes
    )
    prompt = (
        "You are an on-call assistant. These log templates deviated most from "
        "normal in the last minute:\n"
        f"{lines}\n\n"
        "In 2 or 3 plain sentences, say what likely happened and what an "
        "engineer should check first. Use only the numbers above; do not invent facts."
    )
    try:
        r = requests.post(
            URL.format(model=model),
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=20,
        )
        if r.status_code != 200:
            print("explain failed:", r.status_code, r.text[:300])
            return None
        return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        print(f"explain failed: {e}")
        return None