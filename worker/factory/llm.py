"""テキスト生成: Gemini(無料枠プロジェクト) → Groq の順にフォールバック。無料枠の可用性は保証されない前提。"""
from __future__ import annotations
import json, re
from .http import Http
from .errors import RateLimited, PermanentError, FactoryError

GEMINI = "https://generativelanguage.googleapis.com/v1beta"

def _close_json(t: str) -> str:
    """途中で切れたJSONを閉じる: 開いている文字列・配列・オブジェクトを閉じ、最後の不完全な要素を落とす。"""
    stack, out, ins, esc = [], [], False, False
    for ch in t:
        out.append(ch)
        if ins:
            if esc: esc = False
            elif ch == "\\": esc = True
            elif ch == '"': ins = False
            continue
        if ch == '"': ins = True
        elif ch in "{[": stack.append("}" if ch == "{" else "]")
        elif ch in "}]" and stack: stack.pop()
    r = "".join(out)
    if ins: r += '"'
    r = re.sub(r",\s*$", "", r.rstrip())
    r = re.sub(r'[,{]\s*"[^"]*"\s*:?\s*$', lambda m: "{" if m.group(0).lstrip().startswith("{") else "", r)   # 値の無いキーで終わっている
    return r + "".join(reversed(stack))

def extract_json(text: str):
    """LLMの出力からJSONを取り出す。よくある崩れを順に直して読む:
    コードブロック / 前後の説明文 / 文字列中の改行・制御文字 / 後ろに続く余計な文(Extra data) / 末尾のカンマ / コメント / 途中で切れた出力。"""
    t = (text or "").strip().lstrip("\ufeff")
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m: t = m.group(1).strip()
    dec = json.JSONDecoder(strict=False)
    try: return dec.decode(t)
    except json.JSONDecodeError: pass
    starts = [i for i in (t.find("{"), t.find("[")) if i >= 0]
    if not starts: raise json.JSONDecodeError("no JSON object", t, 0)
    t = t[min(starts):]
    try: return dec.raw_decode(t)[0]                                            # 後ろに余計な文がある
    except json.JSONDecodeError: pass
    u = re.sub(r"(?m)^\s*//.*$", "", t)                                       # コメント
    u = re.sub(r",(\s*[}\]])", r"\1", u)                                      # 末尾のカンマ
    u = re.sub(r"(?<=[}\]\"0-9el])\s*\n\s*(?=\")", ",\n", u)                   # 要素の間のカンマ抜け(改行で区切られている)
    for cand in (u, _close_json(u)):
        try: return dec.raw_decode(cand)[0]
        except json.JSONDecodeError: continue
    e = max(u.rfind("}"), u.rfind("]"))
    return dec.decode(_close_json(u[:e + 1]) if e > 0 else u)

def thinking_config(model: str, think: str | None) -> dict | None:
    """考える量(速さと質の釣り合い)。low: 確認・修正など(速い) / medium: 台本・企画(既定) / high: 使わない。
    Gemini 3 系は thinkingLevel、2.5 系は thinkingBudget。分からないモデルには付けない(既定のまま)。"""
    if not think: return None
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", model or "")
    v = float(m.group(1)) if m else 0
    if v >= 3: return {"thinkingLevel": think}
    if 2.5 <= v < 3: return {"thinkingBudget": {"minimal": 0 if "lite" in model else 512, "low": 1024, "medium": 4096, "high": 12288}.get(think, 1024)}
    return None

_EXHAUSTED: set = set()          # (キーの末尾, モデル): 今日の枠を使い切ったもの(この実行中は使わない)

class GeminiText:
    """free: 1日の無料枠を使い切ったら、同じキーで使える別のFlash系モデル(枠は別)へ順に切り替える。
    guard: 有料キーで使う前に呼ぶ(AI予算の残りが無ければ例外)。"""
    def __init__(self, key: str, model: str, http: Http | None = None, paid: bool = False, guard=None):
        self.key, self.model, self.http, self.paid, self.guard = key, model, http or Http(), paid, guard; self.name = f"gemini:{model}"

    def complete(self, prompt: str, **kw) -> dict:
        if self.guard: self.guard()
        tried = 0
        while True:
            if (self.key[-6:], self.model) in _EXHAUSTED and not self._next_model(): raise RateLimited(f"gemini quota exhausted (all models): {self.model}")
            try: return self._complete(prompt, **kw)
            except RateLimited as e:
                if "quota exhausted" not in str(e) or self.paid: raise
                _EXHAUSTED.add((self.key[-6:], self.model)); tried += 1
                if tried > 4 or not self._next_model(): raise

    def _next_model(self) -> bool:
        try:
            from .character.vision import vision_candidates
            alt = [m for m in vision_candidates([self.key], []) if (self.key[-6:], m) not in _EXHAUSTED and "pro" not in m]
        except Exception: alt = []
        if not alt: return False
        self.model = alt[0]; self.name = f"gemini:{self.model}"; return True

    def _complete(self, prompt: str, system: str = "", json_mode: bool = False, grounded: bool = False, temperature: float = 0.8, think: str | None = None) -> dict:
        body: dict = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": {"temperature": temperature}}
        tc = thinking_config(self.model, think)
        if tc: body["generationConfig"]["thinkingConfig"] = tc
        if system: body["systemInstruction"] = {"parts": [{"text": system}]}
        if json_mode and not grounded: body["generationConfig"]["responseMimeType"] = "application/json"
        body["generationConfig"].setdefault("maxOutputTokens", 16384)              # 長い台本が途中で切れないように
        if grounded: body["tools"] = [{"google_search": {}}]
        try: r = self.http.json("POST", f"{GEMINI}/models/{self.model}:generateContent", headers={"x-goog-api-key": self.key}, json=body, service="gemini")
        except PermanentError as e:                 # モデルの廃止・新規利用停止(404): このキーで使える Flash 系へ自動で切り替えて再送
            if "404" not in str(e) or getattr(self, "_switched", False): raise
            from .character.vision import vision_candidates
            alt = [m for m in vision_candidates([self.key], []) if m != self.model]
            if not alt: raise
            self.model = alt[0]; self.name = f"gemini:{self.model}"; self._switched = True
            r = self.http.json("POST", f"{GEMINI}/models/{self.model}:generateContent", headers={"x-goog-api-key": self.key}, json=body, service="gemini")
        cand = (r.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
        if not text: raise RateLimited(f"empty response ({cand.get('finishReason')})")
        gm = cand.get("groundingMetadata", {}); u = r.get("usageMetadata", {})
        sources = [{"url": c["web"]["uri"], "title": c["web"].get("title", "")} for c in gm.get("groundingChunks", []) if "web" in c]
        return {"text": text, "sources": sources, "tokens_in": u.get("promptTokenCount", 0), "tokens_out": u.get("candidatesTokenCount", 0), "provider": self.name}

GROQ_FALLBACK = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "llama-3.1-8b-instant"]   # 2026-12 GroqCloudの提供モデル

def shrink_prompt(prompt: str, remove: int) -> str:
    """長すぎるプロンプトを短くする。削るのは資料(【調査資料】〜【情報源】の間)だけ。指示文・出力JSONの形式は絶対に削らない
    (指示を削ると、AIが形式を無視した短い台本を返す)。資料の目印が無ければ、指示を含まない一番長い段落から削る。"""
    import re as _re
    m = _re.search(r"(【調査資料[^】]*】\n)(.*?)(\n【情報源】)", prompt, _re.S)
    if m and len(m.group(2)) > 300:
        body = m.group(2); cut = min(remove, len(body) - 300)
        return prompt[:m.start(2)] + body[:len(body) - cut] + "…（以下略）" + prompt[m.end(2):]
    paras = prompt.split("\n\n"); keep = ("出力JSON", "【テンポ", "【冒頭フック", "【口調", "【タイトル")
    for _ in range(len(paras)):
        if remove <= 0: break
        cand = [k for k in range(len(paras)) if not any(w in paras[k] for w in keep)]
        if not cand: break
        i = max(cand, key=lambda k: len(paras[k]))
        if len(paras[i]) < 400: break
        cut = min(remove, len(paras[i]) - 300); paras[i] = paras[i][:len(paras[i]) - cut] + "…（以下略）"; remove -= cut
    return "\n\n".join(paras)

class GroqText:
    """指定モデルが廃止・未提供(404/model_not_found)なら、提供中のモデルへ自動で切り替える。"""
    def __init__(self, key: str, model: str, http: Http | None = None):
        self.key, self.http = key, http or Http(); self.models = list(dict.fromkeys([model, *GROQ_FALLBACK])); self.model = self.models[0]; self.name = f"groq:{self.model}"

    def complete(self, prompt: str, system: str = "", json_mode: bool = False, grounded: bool = False, temperature: float = 0.8, think: str | None = None) -> dict:
        if grounded: raise PermanentError("groq has no grounding")
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        shrinks = 0; json_off = False
        while True:
            body = {"model": self.model, "messages": msgs, "temperature": temperature}
            if json_mode and not json_off: body["response_format"] = {"type": "json_object"}
            body.setdefault("max_tokens", 8192)                                    # 長い台本が途中で切れないように
            try:
                r = self.http.json("POST", "https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {self.key}"}, json=body, service="groq"); break
            except FactoryError as e:
                msg = str(e)
                m = re.search(r"Limit (\d+), Requested (\d+)", msg)
                if ("413" in msg or "too large" in msg.lower()) and m and shrinks < 3:        # 無料枠のTPM超過: 資料を削って再送
                    lim, req = int(m.group(1)), int(m.group(2)); text = msgs[-1]["content"]
                    msgs[-1]["content"] = shrink_prompt(text, int(len(text) * (1 - lim * 0.85 / req)) + 200); shrinks += 1; continue
                if "json_validate_failed" in msg:                                  # JSONモードの検証に落ちた(空の出力など): JSONモードを外して送り直し、だめなら次のモデル
                    if not json_off: json_off = True; continue
                    if self.model != self.models[-1]: self.model = self.models[self.models.index(self.model) + 1]; self.name = f"groq:{self.model}"; json_off = False; continue
                if ("model_not_found" in msg or "decommissioned" in msg or "404" in msg) and self.model != self.models[-1]:
                    self.model = self.models[self.models.index(self.model) + 1]; self.name = f"groq:{self.model}"; continue
                if isinstance(e, RateLimited) and ("429" in msg or "quota" in msg or "rate limit" in msg.lower()) and self.model != self.models[-1]:   # 枠切れ: モデルごとに枠が別なので次のモデルへ
                    self.model = self.models[self.models.index(self.model) + 1]; self.name = f"groq:{self.model}"; json_off = False; continue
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
        """JSONを返す。壊れたJSONは自動で直して読む。直せなければ同じAIに1回だけ頼み直し、それでもだめなら別のAIで(同じAIの崩れを繰り返さない)。"""
        last = None; order = list(self.providers); bad: dict = {}
        for k in range(4):
            r = self.complete(prompt, json_mode=True, **kw)
            try: return extract_json(r["text"]), r
            except Exception as e:
                last = e; name = r.get("provider"); bad[name] = bad.get(name, 0) + 1
                prompt = prompt.split("\n\n【出力の注意】")[0] + "\n\n【出力の注意】JSONだけを出力してください。説明文・コードブロック・コメントは付けない。文字列の中の改行は \\n と書く。最後まで閉じる。"
                if bad[name] >= 2 and len(self.providers) > 1:                    # このAIは2回続けて崩れた: 後回しにして別のAIへ
                    self.providers = [p for p in self.providers if getattr(p, "name", None) != name] + [p for p in self.providers if getattr(p, "name", None) == name]
        self.providers = order
        raise RateLimited(f"invalid JSON from LLM: {last}")
