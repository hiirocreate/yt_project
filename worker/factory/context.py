from __future__ import annotations
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from .config import Env
from .db import Repo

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
    def usage(p, r):   # テキスト利用ログ（無料枠は0ドル）
        from . import budget
        budget.log_usage(db, provider=p.name.split(":")[0], model=p.name, kind="text", units=r.get("tokens_in", 0) + r.get("tokens_out", 0), unit_label="tokens", cost_usd=0.0, billed=getattr(p, "paid", False),
                         tokens_in=r.get("tokens_in"), tokens_out=r.get("tokens_out"), category="reserve")
    llm = LLMRouter([GeminiText(env.gemini_key, models["text"], http) if env.gemini_key else None, GroqText(env.groq_key, models["groq"], http) if env.groq_key else None], on_usage=usage)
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
    refresh, root = env.google_refresh_token, env.drive_root_id
    if not (refresh and root):                       # 管理画面のOAuth接続で保存された(暗号化)認証情報とルートフォルダを使用
        row = db.one("select value from system_settings where key='drive_auth'"); cfg = db.one("select value from system_settings where key='drive'")
        if row and not refresh and env.token_key:
            from .crypto import decrypt_json; refresh = decrypt_json(row["value"]["token_enc"], env.token_key)["refresh_token"]
        if cfg and not root: root = cfg["value"].get("root_id", "")
    return Ctx(db=db, env=env, drive=Drive(env.google_client_id, env.google_client_secret, refresh, root, http), llm=llm, grounded=grounded,
               omni=Omni(env.gemini_paid_key, db, http) if env.gemini_paid_key else None, pexels=(Pixabay(env.pixabay_key, http) if env.pixabay_key and not env.pexels_key else Pexels(env.pexels_key, http)), voicevox=Voicevox(env.voicevox_url, http), wiki=Wikipedia(http), web=Firecrawl(env.firecrawl_key, http) if env.firecrawl_key else None,
               youtube_factory=yt, tiktok_factory=tt, work=work, fontsdir=str(Path(__file__).resolve().parent.parent / "assets" / "fonts"), asr=asr)
