"""Asks an OpenAI-compatible model server and reads its one-word answer."""

import time

import httpx


class ModelUnavailable(Exception):
    """No answer. This says nothing about the prompt, so it must not count for or against it."""


class Model:
    def __init__(self, client: httpx.Client, attempts: int = 3, pause: float = 2.0):
        self.client = client
        self.attempts = attempts
        self.pause = pause

    def ask(self, prompt: str, alert: str) -> str:
        body = {
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Alert: {alert}"},
            ],
            "temperature": 0,
            "seed": 1,
            "max_tokens": 12,
        }
        problem = ""
        for attempt in range(self.attempts):
            if attempt:
                time.sleep(self.pause)
            try:
                reply = self.client.post("/v1/chat/completions", json=body)
                reply.raise_for_status()
                return reply.json()["choices"][0]["message"]["content"] or ""
            except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
                problem = f"{type(error).__name__}: {error}"
        raise ModelUnavailable(problem)


def label(answer: str) -> str:
    """The program that uses the answer needs one word, so a sentence is a wrong answer."""
    return answer.strip().rstrip(".").lower()
