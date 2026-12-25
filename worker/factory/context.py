from __future__ import annotations
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from .config import Env
from .db import Repo
from .errors import RateLimited

@dataclass
class Ctx:
    """ジョブ実行に必要な依存。テストでは偽物を注入する。"""
    db: Repo; env: Env; drive: object; llm: object; grounded: object | None = None; omni: object | None = None
    pexels: object | None = None; voicevox: object | None = None; wiki: object | None = None; asr: object | None = None; web: object | None = None; tts: object | None = None
    youtube_factory: object | None = None; tiktok_factory: object | None = None
    work: Path = field(default_factory=lambda: Path("/tmp/svf")); now: callable = lambda: dt.datetime.now(dt.timezone.utc)  # type: ignore[assignment]
    fontsdir: str | None = None

    def tmp(self, name: str) -> Path:
        p = self.work / name; p.mkdir(parents=True, exist_ok=True); return p

def build(env: Env | None = None) -> Ctx:
    from .db import connect
    from .http import Http
    from .llm import GeminiText, GroqText, LLMRouter
    from .drive import Drive
    from .omni import Omni
    from .stock import Pexels, Pixabay
    from .voice import Voicevox
    from .sources import Wikipedia, Firecrawl
    from .publish_youtube import YouTube
    from .publish_tiktok import TikTok
    env = env or Env.load(); db = connect(env.database_url); http = Http(); models = db.setting("models")
    def usage(p, r):   # テキスト利用ログ（無料枠は0ドル。有料キーで台本などを作った時は概算の料金をAI予算に計上）
        from . import budget
        paid = getattr(p, "paid", False); cost = 0.0
        if paid and getattr(p, "guard", None):
            pr = db.setting("models").get("paid_text_price") or {"in": 0.10, "out": 0.40}       # 1Mトークンあたり(USD)の目安。設定で変えられる
            cost = round((r.get("tokens_in") or 0) * pr["in"] / 1e6 + (r.get("tokens_out") or 0) * pr["out"] / 1e6, 5)
            try: budget.commit(db, budget.ensure_month(db), "reserve", 0.0, cost)
            except Exception: pass
        budget.log_usage(db, provider=p.name.split(":")[0], model=p.name, kind="text", units=r.get("tokens_in", 0) + r.get("tokens_out", 0), unit_label="tokens", cost_usd=cost, billed=paid,
                         tokens_in=r.get("tokens_in"), tokens_out=r.get("tokens_out"), category="reserve")
    def paid_guard():   # 無料のAIが全部枠切れの時だけ、有料キーでテキストを作る(AI予算の残りが少なければ使わない)
        from . import budget
        if not db.setting("models").get("paid_text_fallback", True): raise RateLimited("paid text fallback disabled")
        if budget.status(db)["remaining"] < 0.5: raise RateLimited("AI予算の残りが少ないため有料キーは使いません")
    llm = LLMRouter([GeminiText(env.gemini_key, models["text"], http) if env.gemini_key else None, GroqText(env.groq_key, models["groq"], http) if env.groq_key else None,
                     GeminiText(env.gemini_paid_key, models.get("text_paid") or models.get("grounded") or "gemini-3.5-flash-lite", http, paid=True, guard=paid_guard) if env.gemini_paid_key else None], on_usage=usage)
    grounded = LLMRouter([GeminiText(env.gemini_paid_key, models["grounded"], http, paid=True)], on_usage=usage) if env.gemini_paid_key else None
    work = Path(env.work_dir); work.mkdir(parents=True, exist_ok=True)
    def yt(refresh): return YouTube(env.google_client_id, env.google_client_secret, refresh, http)
    def tt(refresh): return TikTok(env.tiktok_client_key, env.tiktok_client_secret, refresh, http)
    asr = None
    try:                                           # faster-whisper(CPU)が導入されていれば、生成音声の再認識検査を有効化（モデルは1回だけ読み込む）
        from faster_whisper import WhisperModel
        from .asr import transcribe
        _model = WhisperModel("small", device="cpu", compute_type="int8"); asr = lambda wav: transcribe(wav, model=_model)   # noqa: E731
    except Exception: asr = None
    refresh, root = [], env.drive_root_id                # 管理画面で再接続した(暗号化)トークンを優先し、環境変数のトークンは予備にする
    row = db.one("select value from system_settings where key='drive_auth'"); cfg = db.one("select value from system_settings where key='drive'")
    if row and env.token_key:
        try:
            from .crypto import decrypt_json; refresh.append(decrypt_json(row["value"]["token_enc"], env.token_key)["refresh_token"])
        except Exception: pass
    if env.google_refresh_token and env.google_refresh_token not in refresh: refresh.append(env.google_refresh_token)
    if cfg and not root: root = cfg["value"].get("root_id", "")
    return Ctx(db=db, env=env, drive=Drive(env.google_client_id, env.google_client_secret, refresh, root, http), llm=llm, grounded=grounded,
               omni=Omni(env.gemini_paid_key, db, http) if env.gemini_paid_key else None, pexels=(Pixabay(env.pixabay_key, http) if env.pixabay_key and not env.pexels_key else Pexels(env.pexels_key, http)), voicevox=Voicevox(env.voicevox_url, http), wiki=Wikipedia(http), web=Firecrawl(env.firecrawl_key, http) if env.firecrawl_key else None,
               youtube_factory=yt, tiktok_factory=tt, work=work, fontsdir=str(Path(__file__).resolve().parent.parent / "assets" / "fonts"), asr=asr)
