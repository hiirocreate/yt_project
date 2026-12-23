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

def recent_news(grounded, genre: dict, now, n: int = 6) -> list[dict]:
    """直近7日のニュース(Google検索つきのAIで確認)。ジャンルの視聴者が興味を持ちそうなもの・テーマと絡められそうなもの。
    戻り値 [{date, headline, summary, sources:[{url,title}]}]。取れなければ空(その回は時事なしで作る)。"""
    if not grounded: return []
    try:
        r = grounded.complete(f"""今日は{now:%Y-%m-%d}です。日本で直近7日以内に報道された、実在するニュース・話題を最大{n}件、Google検索で確認して挙げてください。
ジャンル「{genre['name']}」(コンセプト: {genre.get('concept','')} / テーマ例: {', '.join(genre.get('themes') or [])})の視聴者が興味を持ちそうなもの、またはそのジャンルの話題と自然に絡められるものを優先。
除外: 事件・事故・災害の被害、訃報、特定の個人を揶揄できるもの、政治的に一方へ偏るもの、真偽が確認できないもの。
出力は1行1件で「YYYY-MM-DD｜見出し(30字以内)｜要点(60字以内)」のみ。前置き・番号・説明は書かない。""", grounded=True, temperature=0.3)
    except Exception: return []
    srcs = [{"url": s["url"], "title": s.get("title", "")} for s in (r.get("sources") or [])][:4]; out = []
    for line in (r.get("text") or "").splitlines():
        parts = [x.strip(" ・-*") for x in line.replace("|", "｜").split("｜")]
        if len(parts) >= 3 and len(parts[0]) >= 8 and parts[1]: out.append({"date": parts[0][:10], "headline": parts[1][:40], "summary": parts[2][:80], "sources": srcs})
    return out[:n]

NEWS_MODE = {"theme": "各企画は必ず上のニュースのどれかを題材にし、news_ref にその番号を入れる。ニュースを入口に、このジャンルらしい切り口(背景・豆知識・なぜそうなる?)で掘り下げる。報道の内容を超える断定はしない。",
             "weave": "企画のテーマ自体はこのジャンルのいつもの題材にする。その題材と自然に関係するニュースがあれば news_ref に番号を入れる(動画の冒頭か締めで一言触れる程度)。無理なこじつけは禁止。関係するものが無ければ null。"}

def plan_topic(db: Repo, llm, genre: dict, count: int = 6, news: list[dict] | None = None, news_mode: str | None = None, trends: list[dict] | None = None) -> dict:
    """候補を生成→禁止テーマ除外→過去との類似度で重複除外→スコア順に最良を返す。全滅時は ValueError。"""
    past = _past(db, genre["id"]); recent = [p["title"] for p in past[:40] if p["title"]]
    from .growth import prompt_hint
    hint = prompt_hint(db, genre["id"])                       # 再生データから: 伸びた/伸びなかった傾向
    news = news if news_mode in NEWS_MODE else None
    from .trends import prompt_block
    trend_block = prompt_block(trends or [])                                    # 類似ジャンルで伸びている動画(需要の参考)
    news_block = ("\n【直近のニュース(時事ネタ)】\n" + "\n".join(f"{i + 1}. {x['date']} {x['headline']}: {x['summary']}" for i, x in enumerate(news)) + f"\n{NEWS_MODE[news_mode]}") if news else ""
    prompt = f"""あなたはショート動画(70〜90秒)の企画担当です。次のジャンルの企画案を{count}件、JSONで出力してください。
ジャンル: {genre['name']} / チャンネル: {genre.get('channel_name','')} / コンセプト: {genre.get('concept','')} / 想定視聴者: {genre.get('audience','')}
扱うテーマ例: {', '.join(genre.get('themes') or []) or '自由'} / 禁止テーマ: {', '.join(genre.get('banned_topics') or []) or 'なし'}
条件: 視聴者の興味・話題性・検索されやすさ・70〜90秒で説明できる・独自の切り口が作れる・事実確認が可能であること。
最近作ったタイトル(これらと似た企画は禁止): {recent}{hint}{news_block}{trend_block}
出力: {{"topics":[{{"title":"","angle":"独自の切り口","keywords":["",""],"theme":"大分類","hook_idea":"",{'"news_ref":番号またはnull,' if news_block else ''}{'"trend_ref":番号またはnull,"why_trending":"",' if trend_block else ''}"interest":1-10,"search_demand":1-10,"originality":1-10,"feasibility":1-10}}]}}"""
    from . import lang as L
    code = L.of(genre)
    if code != "ja":                                                          # 外国語チャンネル: その国の視聴者向けの企画。管理用に日本語訳も
        prompt += (f"\n【言語】このチャンネルは{L.llm_name(code)}圏の視聴者向け。title・angle・keywords・hook_idea は{L.llm_name(code)}で書き、その国で関心が高い題材・その国の例を選ぶ。"
                   "各案に \"title_ja\"(タイトルの日本語訳) も付ける。")
    data, _ = llm.json(prompt, system="日本語で回答(外国語チャンネルの企画は指定の言語で)。架空の統計や出来事を企画に含めない。", temperature=0.9)
    cands = (data.get("topics") or next((v for v in data.values() if isinstance(v, list)), [])) if isinstance(data, dict) else data
    from .scriptgen import _txt
    cands = [{**t, "title": _txt(t.get("title"))[:80], "angle": _txt(t.get("angle")), "keywords": [_txt(k) for k in (t.get("keywords") or []) if _txt(k)] if isinstance(t.get("keywords"), list) else [],
              "hook_idea": _txt(t.get("hook_idea"))} for t in (cands if isinstance(cands, list) else []) if isinstance(t, dict) and _txt(t.get("title"))]     # 形が崩れた案は捨てる
    thr = db.setting("quality")["similarity_block"]; ok = []
    for t in cands:
        if banned(t, genre.get("banned_topics") or []): continue
        sim = max_similarity({"title": t["title"], "text": t.get("angle", ""), "keywords": t.get("keywords", []), "theme": None}, past)
        if sim["score"] >= thr: continue
        def num(k):
            try: return float(t.get(k, 5))
            except (TypeError, ValueError): return 5.0
        score = sum(num(k) for k in ("interest", "search_demand", "originality", "feasibility")) / 4 - sim["score"] * 3
        tr = t.get("trend_ref"); titem = trends[int(tr) - 1] if trends and str(tr).isdigit() and 1 <= int(tr) <= len(trends) else None
        if titem:                                                               # 伸びている需要に乗った案を優先(元動画の伸びが大きいほど少し強く)
            score += 1.5 + min(titem.get("per_day", 0) / 200000, 1.0); t["trend"] = {"title": titem["title"], "per_day": titem["per_day"], "url": titem["url"], "why": _txt(t.get("why_trending"))[:80]}
        ref = t.get("news_ref"); item = news[int(ref) - 1] if news and isinstance(ref, (int, float, str)) and str(ref).isdigit() and 1 <= int(ref) <= len(news) else None
        if news_mode == "theme" and news and not item: score -= 5                       # 時事回なのにニュースを使っていない案は後回し
        ok.append({**t, "similarity": sim, "score": round(score, 2), **({"news": {**item, "mode": news_mode}} if item else {})})
    if not ok: raise ValueError("no non-duplicate topic")
    best = max(ok, key=lambda x: x["score"]); [best.pop(k, None) for k in ("news_ref", "trend_ref", "why_trending")]; return best
