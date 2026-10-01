// スプレッドシート=DB。1タブ=1テーブル、1行目=ヘッダー。型: s文字列 n数値 b真偽 j(JSON/配列)
// 注意: シートはトランザクション/行ロック/RLSが無い。単一オーナー運用・書込みは直列化(下記Db実装)・上限(1セル5万字)に留意。
const t = (s: string) => s.split(/\s+/).filter(Boolean).map((c) => { const [name, ty = "s"] = c.split(":"); return { name, type: ty as "s" | "n" | "b" | "j" }; });
const base = "id created_at";

export const SCHEMA = {
  genres: t(`${base} slug name description enabled:b videos_per_day:n post_times:j voice_id bgm_id subtitle_style script_prompt deleted_at`),
  social_accounts: t(`${base} genre_id platform display_name post_mode post_times:j status api_audit_status access_token_enc refresh_token_enc token_expires_at deleted_at`),
  content_sources: t(`${base} genre_id name source_type url author license license_url enabled:b crawl_interval_min:n meta:j`),
  research_items: t(`${base} genre_id title summary theme_hash genre_meta:j scores:j status`),
  research_sources: t(`${base} research_item_id source_id source_url source_name source_author license license_url`),
  prompt_versions: t(`${base} agent_name genre_id version:n prompt active:b`),
  videos: t(`${base} genre_id research_item_id parent_video_id version:n title description duration_sec:n status storage_path width:n height:n contains_ai_generated_content:b script_structure_id visual_structure_id voice_id music_id effect_profile_id generation_log:j audio_path caption_style`),
  scripts: t(`${base} video_id version:n body originality_score:n fact_report:j`),
  script_versions: t(`${base} script_id version:n body note`),
  scenes: t(`${base} video_id idx:n narration duration_sec:n asset_id is_ai_generated:b ai_provider ai_model prompt generated_at fact_class used_kind`),
  assets: t(`${base} kind category file_path mime size_bytes:n ai_generated:b gen_meta:j`),
  asset_licenses: t(`${base} asset_id source source_url creator license license_url commercial_use attribution_required:b`),
  voices: t(`${base} name provider model voice license license_url commercial_use user_owned_rights_confirmed:b`),
  music: t(`${base} file genre license license_url commercial_use`),
  sound_effects: t(`${base} file genre license license_url commercial_use`),
  video_jobs: t(`${base} video_id kind status attempts:n max_attempts:n run_after error_what error_cause error_action payload:j updated_at`),
  posts: t(`${base} video_id account_id platform title description hashtags:j status scheduled_at idempotency_key publish_id post_id post_url published_at visibility is_aigc:b confirmed:b consent:j error_what error_cause error_action attempts:n`),
  post_metrics: t(`${base} post_id window views:n likes:n comments:n shares:n saves:n followers_gained:n fetched_at`),
  provider_settings: t(`${base} kind name enabled:b is_paid:b monthly_limit:n monthly_usage:n config_enc`),
  compliance_checks: t(`${base} video_id originality_status license_status source_status ai_status platform_status overall_status warnings:j`),
  system_logs: t(`${base} job_id provider operation status detail:j`),
  provider_usage: t(`${base} provider kind units:n month`),
  notifications: t(`${base} kind level message link read:b`),
  settings: t(`${base} key value`),
  improvement_proposals: t(`${base} genre_id axis current_value suggested_value evidence status`),
} as const;

export type TableName = keyof typeof SCHEMA;
export type Row = Record<string, unknown> & { id: string; created_at: string };
