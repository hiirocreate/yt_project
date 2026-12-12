from __future__ import annotations
import os, datetime as dt
from dataclasses import dataclass, field

JST = dt.timezone(dt.timedelta(hours=9))

def month_key(now: dt.datetime | None = None) -> str:
    return (now or dt.datetime.now(JST)).astimezone(JST).strftime("%Y-%m")

@dataclass
class Env:
    """環境変数（Secret）。ログに出さない。"""
    database_url: str = ""
    gemini_key: str = ""            # 無料枠プロジェクト（テキスト）
    gemini_paid_key: str = ""       # 有料プロジェクト（Omni動画/グラウンディング）。予算で制限
    groq_key: str = ""
    pexels_key: str = ""; pixabay_key: str = ""; firecrawl_key: str = ""; freesound_key: str = ""
    voicevox_url: str = "http://127.0.0.1:50021"
    google_client_id: str = ""; google_client_secret: str = ""; google_refresh_token: str = ""
    drive_root_id: str = ""
    tiktok_client_key: str = ""; tiktok_client_secret: str = ""
    token_key: str = ""             # base64 32byte (AES-GCM)
    github_token: str = ""; github_repo: str = ""
    pull_base_url: str = ""         # TikTok PULL_FROM_URL用（検証済みドメイン）
    pull_secret: str = ""
    work_dir: str = "/tmp/svf"

    @classmethod
    def load(cls) -> "Env":
        g = os.environ.get
        return cls(database_url=g("DATABASE_URL", ""), gemini_key=g("GEMINI_API_KEY", ""), gemini_paid_key=g("GEMINI_PAID_API_KEY", ""),
                   groq_key=g("GROQ_API_KEY", ""), pexels_key=g("PEXELS_API_KEY", ""), pixabay_key=g("PIXABAY_API_KEY", ""), firecrawl_key=g("FIRECRAWL_API_KEY", ""), freesound_key=g("FREESOUND_API_KEY", ""), voicevox_url=g("VOICEVOX_URL", "http://127.0.0.1:50021"),
                   google_client_id=g("GOOGLE_CLIENT_ID", ""), google_client_secret=g("GOOGLE_CLIENT_SECRET", ""), google_refresh_token=g("GOOGLE_REFRESH_TOKEN", ""),
                   drive_root_id=g("DRIVE_ROOT_FOLDER_ID", ""), tiktok_client_key=g("TIKTOK_CLIENT_KEY", ""), tiktok_client_secret=g("TIKTOK_CLIENT_SECRET", ""),
                   token_key=g("TOKEN_ENCRYPTION_KEY", ""), github_token=g("GITHUB_TOKEN", ""), github_repo=g("GITHUB_REPOSITORY", ""),
                   pull_base_url=g("TIKTOK_PULL_BASE_URL", ""), pull_secret=g("PULL_URL_SECRET", ""), work_dir=g("WORK_DIR", "/tmp/svf"))

DEFAULT_SETTINGS = {
    "ai_budget": {"total": 20, "base": 16.8, "regen": 1.2, "reserve": 2.0, "billing_adjustment_usd": 0},
    "video": {"min_sec": 70, "max_sec": 90, "fps": 30, "width": 1080, "height": 1920},
    "ai_video": {"model": "gemini-omni-1.2-flash", "resolution": "720p", "seconds_per_video": 8, "max_clips_per_video": 1, "min_sec": 3, "max_sec": 15, "draft_resolution": "360p",
                 # 公式料金(2026-11確認): 出力 $12/100万tok、720p=5,792tok/s(≒$0.07/s)。請求額と必ず照合すること
                 "rate_per_sec": {"360p": 0.0232, "720p": 0.07, "1080p": 0.1043}, "input_usd_per_mtok": 1.5, "output_usd_per_mtok": 12.0,
                 "tokens_per_sec": {"360p": 1931, "720p": 5792, "1080p": 8688}},
    "models": {"text": "gemini-3.6-flash", "grounded": "gemini-3.5-flash-lite", "groq": "openai/gpt-oss-120b"},
    "quality": {"min_lufs": -20, "max_lufs": -10, "max_black_sec": 1.5, "max_silence_sec": 2.5, "similarity_block": 0.55, "asr_min_ratio": 0.85},
    "storage": {"min_free_gb": 2},
    "ai_image": {"model": "gemini-3.1-flash-lite-image", "usd_per_image": 0.034, "auto_variants": True, "vision_model": ""},     # キャラ差分の自動生成(画像編集AI)
    "growth": {"comment_reply": True, "reply_max_per_day": 40, "reply_days": 30, "first_comment": True, "playlists": True, "desc_links": True,
               "ab_titles": True, "ab_thumbnail": True, "ab_after_days": 3, "ab_eval_days": 3, "ab_threshold": 0.6, "use_insights": True, "cross_promo": True},
    "automation": {"paused": False, "auto_publish_youtube": True, "youtube_visibility": "private", "publish_per_day": 2, "exclusive_ratio": 0.3},
}
