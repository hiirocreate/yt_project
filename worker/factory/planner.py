"""企画生成 + 重複検知。同じテーマを短期間に繰り返さない。"""
from __future__ import annotations
from .db import Repo
from .similarity import max_similarity

def _past(db: Repo, genre_id: str) -> list[dict]:
    rows = db.q("""select p.id, p.title, p.topic, s.narration from video_projects p left join lateral
                   (select narration from video_scripts where project_id=p.id order by version desc limit 1) s on true
                   where p.genre_id=%s and p.status <> 'cancelled' order by p.created_at desc limit 300""", [genre_id])
    return [{"id": str(r["id"]), "title": r["title"] or (r["topic"] or {}).get("title", ""), "text": r["narration"] or "", "keywords": (r["topic"] or {}).get("keywords", []), "theme": (r["topic"] or {}).get("theme")} for r in rows]

def banned(topic: dict, banned_words: list[str]) -> str | None:
    blob = f"{topic.get('title','')} {topic.get('angle','')} {' '.join(topic.get('keywords', []))}"
    return next((b for b in banned_words if b and b in blob), None)

def plan_topic(db: Repo, llm, genre: dict, count: int = 6) -> dict:
    """候補を生成→禁止テーマ除外→過去との類似度で重複除外→スコア順に最良を返す。全滅時は ValueError。"""
    past = _past(db, genre["id"]); recent = [p["title"] for p in past[:40] if p["title"]]
    from .growth import prompt_hint
    hint = prompt_hint(db, genre["id"])                       # 再生データから: 伸びた/伸びなかった傾向
    prompt = f"""あなたはショート動画(70〜90秒)の企画担当です。次のジャンルの企画案を{count}件、JSONで出力してください。
ジャンル: {genre['name']} / チャンネル: {genre.get('channel_name','')} / コンセプト: {genre.get('concept','')} / 想定視聴者: {genre.get('audience','')}
扱うテーマ例: {', '.join(genre.get('themes') or []) or '自由'} / 禁止テーマ: {', '.join(genre.get('banned_topics') or []) or 'なし'}
条件: 視聴者の興味・話題性・検索されやすさ・70〜90秒で説明できる・独自の切り口が作れる・事実確認が可能であること。
最近作ったタイトル(これらと似た企画は禁止): {recent}{hint}
出力: {{"topics":[{{"title":"","angle":"独自の切り口","keywords":["",""],"theme":"大分類","hook_idea":"","interest":1-10,"search_demand":1-10,"originality":1-10,"feasibility":1-10}}]}}"""
    data, _ = llm.json(prompt, system="日本語で回答。架空の統計や出来事を企画に含めない。", temperature=0.9)
    cands = data["topics"] if isinstance(data, dict) else data
    thr = db.setting("quality")["similarity_block"]; ok = []
    for t in cands:
        if banned(t, genre.get("banned_topics") or []): continue
        sim = max_similarity({"title": t["title"], "text": t.get("angle", ""), "keywords": t.get("keywords", []), "theme": None}, past)
        if sim["score"] >= thr: continue
        score = sum(float(t.get(k, 5)) for k in ("interest", "search_demand", "originality", "feasibility")) / 4 - sim["score"] * 3
        ok.append({**t, "similarity": sim, "score": round(score, 2)})
    if not ok: raise ValueError("no non-duplicate topic")
    return max(ok, key=lambda x: x["score"])
