"""テキスト生成: Gemini(無料枠プロジェクト) → Groq の順にフォールバック。無料枠の可用性は保証されない前提。"""
from __future__ import annotations
import json, re
from .http import Http
from .errors import RateLimited, PermanentError, FactoryError

GEMINI = "https://generativelanguage.googleapis.com/v1beta"

def extract_json(text: str):
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m: t = m.group(1).strip()
    try: return json.loads(t)
    except json.JSONDecodeError:
        s, e = min([i for i in (t.find("{"), t.find("[")) if i >= 0] or [0]), max(t.rfind("}"), t.rfind("]"))
        return json.loads(t[s:e + 1])

class GeminiText:
    def __init__(self, key: str, model: str, http: Http | None = None, paid: bool = False):
        self.key, self.model, self.http, self.paid = key, model, http or Http(), paid; self.name = f"gemini:{model}"

    def complete(self, prompt: str, system: str = "", json_mode: bool = False, grounded: bool = False, temperature: float = 0.8) -> dict:
        body: dict = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"temperature": temperature}}
        if system: body["systemInstruction"] = {"parts": [{"text": system}]}
        if json_mode and not grounded: body["generationConfig"]["responseMimeType"] = "application/json"
        if grounded: body["tools"] = [{"google_search": {}}]
        r = self.http.json("POST", f"{GEMINI}/models/{self.model}:generateContent", headers={"x-goog-api-key": self.key}, json=body, service="gemini")
        cand = (r.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
        if not text: raise RateLimited(f"empty response ({cand.get('finishReason')})")
        gm = cand.get("groundingMetadata", {}); u = r.get("usageMetadata", {})
        sources = [{"url": c["web"]["uri"], "title": c["web"].get("title", "")} for c in gm.get("groundingChunks", []) if "web" in c]
        return {"text": text, "sources": sources, "tokens_in": u.get("promptTokenCount", 0), "tokens_out": u.get("candidatesTokenCount", 0), "provider": self.name}

GROQ_FALLBACK = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "llama-3.1-8b-instant"]   # 2026-12 GroqCloudの提供モデル

class GroqText:
    """指定モデルが廃止・未提供(404/model_not_found)なら、提供中のモデルへ自動で切り替える。"""
    def __init__(self, key: str, model: str, http: Http | None = None):
        self.key, self.http = key, http or Http(); self.models = list(dict.fromkeys([model, *GROQ_FALLBACK])); self.model = self.models[0]; self.name = f"groq:{self.model}"

    def complete(self, prompt: str, system: str = "", json_mode: bool = False, grounded: bool = False, temperature: float = 0.8) -> dict:
        if grounded: raise PermanentError("groq has no grounding")
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        while True:
            body = {"model": self.model, "messages": msgs, "temperature": temperature}
            if json_mode: body["response_format"] = {"type": "json_object"}
            try:
                r = self.http.json("POST", "https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {self.key}"}, json=body, service="groq"); break
            except FactoryError as e:
                msg = str(e)
                if ("model_not_found" in msg or "decommissioned" in msg or "404" in msg) and self.model != self.models[-1]:
                    self.model = self.models[self.models.index(self.model) + 1]; self.name = f"groq:{self.model}"; continue
                raise
        u = r.get("usage", {})
        return {"text": r["choices"][0]["message"]["content"], "sources": [], "tokens_in": u.get("prompt_tokens", 0), "tokens_out": u.get("completion_tokens", 0), "provider": self.name}

class LLMRouter:
    """providersの順に試す。レート制限・一時障害は次へ。全滅時は RateLimited（ジョブは再試行）。"""
    def __init__(self, providers: list, on_usage=None):
        self.providers, self.on_usage = [p for p in providers if p], on_usage

    def complete(self, prompt: str, **kw) -> dict:
        errs = []
        for p in self.providers:
            if kw.get("grounded") and not getattr(p, "paid", False) and isinstance(p, GroqText): continue
            try:
                r = p.complete(prompt, **kw)
                if self.on_usage: self.on_usage(p, r)
                return r
            except FactoryError as e: errs.append(f"{p.name}: {e}")
            except Exception as e: errs.append(f"{p.name}: {type(e).__name__}")
        raise RateLimited("; ".join(errs) or "no LLM providers configured")

    def json(self, prompt: str, **kw):
        last = None
        for _ in range(2):
            r = self.complete(prompt, json_mode=True, **kw)
            try: return extract_json(r["text"]), r
            except Exception as e: last = e; prompt += "\n\n必ず有効なJSONのみを出力してください。"
        raise RateLimited(f"invalid JSON from LLM: {last}")
