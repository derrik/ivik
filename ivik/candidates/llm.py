"""Optional LLM candidate using an OpenAI-compatible endpoint via urllib."""

import json
import urllib.request

from .base import Candidate
from .common import read_corpus

DEFAULT_URL = "https://api.openai.com/v1/chat/completions"
MAX_CONTEXT_CHARS = 60000


class LlmCandidate(Candidate):
    name = "llm"
    role = "optional"
    reports_tokens = True

    def __init__(self, environ=None):
        super().__init__()
        import os
        env = os.environ if environ is None else environ
        self.key = env.get("IVIK_LLM_API_KEY")
        self.model = env.get("IVIK_LLM_MODEL")
        self.url = env.get("IVIK_LLM_URL") or DEFAULT_URL
        self.tokens = {"input": 0, "output": 0}

    @classmethod
    def unavailable(cls, environ):
        if not environ.get("IVIK_LLM_API_KEY"):
            return "IVIK_LLM_API_KEY not set"
        if not environ.get("IVIK_LLM_MODEL"):
            return "IVIK_LLM_MODEL not set"
        return None

    def ingest(self, corpus_dir, config):
        self.docs = read_corpus(corpus_dir)

    def answer(self, question):
        as_of = question["as_of"]
        parts = []
        for fname, (year, lines) in self.docs.items():
            if year <= as_of:
                parts.append("\n".join(lines))
        context = "\n\n".join(parts)[:MAX_CONTEXT_CHARS]
        body = {"model": self.model, "messages": [
            {"role": "system", "content":
             "Answer using only the documents. Reply briefly; reply 'unknown' "
             "if the documents do not contain the answer.\n\n" + context},
            {"role": "user", "content": question["question"]}]}
        req = urllib.request.Request(
            self.url, data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + self.key})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        usage = data.get("usage") or {}
        self.tokens["input"] += int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0)
        self.tokens["output"] += int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0)
        return data["choices"][0]["message"]["content"]
