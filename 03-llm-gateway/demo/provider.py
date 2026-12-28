"""A stand-in for a model provider. It has no model: it answers at once and counts words."""

import os

from fastapi import FastAPI

NAME = os.environ.get("PROVIDER_NAME", "demo")
app = FastAPI()


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/v1/chat/completions")
async def chat(body: dict):
    used = min(20, body["max_tokens"])
    prompt = sum(len(m["content"].split()) for m in body["messages"])
    return {
        "object": "chat.completion",
        "model": body["model"],
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": f"Hello from {NAME}"},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": used,
            "total_tokens": prompt + used,
        },
    }
