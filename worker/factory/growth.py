"""動画を伸ばす機能(1日1回まとめて実行: cli growth-daily)。
- コメント: 未返信のコメントにAIが短く返信(荒らし・スパム・誹謗中傷などは返信しない)。※YouTube APIにはコメントへの「いいね/ハート」が無い
- 再生データ: YouTube Analytics(無ければ videos.list の統計)を毎日保存
- タイトル/サムネのA/B: 伸びていない動画のタイトル(とサムネ)を別案に差し替え、数日後に比べて悪ければ戻す
- 分析の反映: ジャンルごとに伸びた/伸びなかったタイトル・構成・時間帯を集計し、企画と台本に渡す(growth_insights)
投稿時の処理(再生リスト追加・最初のコメント・説明欄の関連動画)は publishing から on_published / enrich_description を呼ぶ。"""
from __future__ import annotations
import datetime as dt, statistics
from psycopg.types.json import Jsonb
from .config import JST
from .crypto import decrypt_json

GROWTH_SCOPES_NOTE = "コメント返信・再生データ・タイトル変更には追加の権限が必要です。設定 → 「YouTubeを連携」からもう一度連携してください"

def _yt(ctx, ch):
    if not ch.get("token_enc"): return None
    return ctx.youtube_factory(decrypt_json(ch["token_enc"], ctx.env.token_key)["refresh_token"])

def _perm_note(e: Exception) -> str | None:
    """本当に設定の見直しが必要なエラーだけ、管理画面に出す文を返す。1日の上限・コメント無効の動画などの一時的/個別のエラーは None(出さない)。"""
    t = str(e).lower()
    if "accessnotconfigured" in t or "has not been used in project" in t or "it is disabled" in t:
        return "Google CloudでYouTube Analytics API(またはYouTube Data API v3)が有効になっていません。Google Cloud Console →「APIとサービス」→「ライブラリ」で有効にしてください"
    if "insufficientpermissions" in t or "insufficient authentication scopes" in t or "access_token_scope_insufficient" in t or "insufficient permission" in t: return GROWTH_SCOPES_NOTE
    if "invalid_grant" in t or type(e).__name__ == "AuthExpired":
        return "YouTubeの認証が切れています。Google Cloudの「OAuth同意画面」が「テスト」のままだと7日で切れます(「本番環境」に変更してください)。設定から連携し直してください"
    return None

def _perm(e: Exception) -> bool: return _perm_note(e) is not None

def _videos(db, ch_id, days: int | None = None) -> list[dict]:
    q = """select pj.external_id video_id, pj.project_id, pj.published_at, p.genre_id, p.title, p.thumbnail_drive_file_id, p.final_drive_file_id from publishing_jobs pj
           join video_projects p on p.id = pj.project_id where pj.channel_id=%s and pj.platform='youtube' and pj.status='published' and pj.external_id is not null"""
    args: list = [ch_id]
    if days: q += " and pj.published_at > now() - (%s || ' days')::interval"; args.append(str(days))
    return db.q(q + " order by pj.published_at desc", args)

# ------------------------------------------------------------------ 再生データ
def collect_stats(ctx, ch, yt) -> int:
    db = ctx.db; vids = _videos(db, ch["id"]); today = ctx.now().astimezone(JST).date()
    if not vids: return 0
    ids = [v["video_id"] for v in vids]; by = {v["video_id"]: v for v in vids}; rows = {}
    try:
        start = min(v["published_at"] for v in vids).astimezone(JST).date().isoformat()
        for r in yt.analytics(ids, start, today.isoformat()):
            rows[r["video"]] = {"views": int(r.get("views") or 0), "likes": int(r.get("likes") or 0), "comments": int(r.get("comments") or 0),
                                "avg_view_pct": r.get("averageViewPercentage"), "avg_view_sec": r.get("averageViewDuration"), "subs_gained": int(r.get("subscribersGained") or 0)}
    except Exception as e:
        if _perm(e): db.update("channels", ch["id"], {"growth_note": _perm_note(e)})
    for vid in ids:                                   # Analyticsに出ない(公開直後など)ものは videos.list の統計で補う
        if vid in rows: continue
        try: st = (yt.video_snippet(vid).get("statistics") or {})
        except Exception: continue
        rows[vid] = {"views": int(st.get("viewCount") or 0), "likes": int(st.get("likeCount") or 0), "comments": int(st.get("commentCount") or 0), "avg_view_pct": None, "avg_view_sec": None, "subs_gained": 0}
    for vid, r in rows.items():
        db.q("""insert into video_stats(video_id, day, project_id, channel_id, views, likes, comments, avg_view_pct, avg_view_sec, subs_gained) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                on conflict (video_id, day) do update set views=excluded.views, likes=excluded.likes, comments=excluded.comments, avg_view_pct=coalesce(excluded.avg_view_pct, video_stats.avg_view_pct),
                avg_view_sec=coalesce(excluded.avg_view_sec, video_stats.avg_view_sec), subs_gained=excluded.subs_gained""",
             [vid, today, by[vid]["project_id"], ch["id"], r["views"], r["likes"], r["comments"], r["avg_view_pct"], r["avg_view_sec"], r["subs_gained"]])
    return len(rows)

def _latest_views(db, vid) -> int:
    r = db.one("select views from video_stats where video_id=%s order by day desc limit 1", [vid]); return int(r["views"]) if r else 0

def _rate(views: int, since: dt.datetime, now: dt.datetime) -> float:
    return views / max((now - since).total_seconds() / 86400, 0.5)

# ------------------------------------------------------------------ コメント返信
REPLY_RULES = """あなたはYouTubeチャンネルの運営者として、視聴者コメントに返信します。各コメントについて返信するか判断してください。
返信しない(skip): スパム・宣伝・リンク付き・荒らし・誹謗中傷・差別・性的・個人情報・政治や宗教の論争・意味不明・絵文字だけ・他の視聴者への攻撃。
返信する場合: 40字以内で短く自然に。感謝・共感・ちょっとした一言。質問には動画の内容の範囲で簡潔に答え、分からないことは断定しない。
宣伝・リンク・「チャンネル登録して」等のお願い・同じ文の使い回しは禁止。コメントの言語で返す。"""

def reply_comments(ctx, ch, yt, cfg: dict, budget_left: int) -> dict:
    db = ctx.db; got = {"found": 0, "replied": 0, "skipped": 0}
    vids = _videos(db, ch["id"], int(cfg.get("reply_days", 30)))
    own = (ch.get("external_id") or "").strip()
    for v in vids:
        try: threads = yt.comment_threads(v["video_id"])
        except Exception as e:
            if _perm(e): db.update("channels", ch["id"], {"growth_note": _perm_note(e)}); return got
            continue
        for t in threads:
            top = t["snippet"]["topLevelComment"]; sn = top["snippet"]; author = (sn.get("authorChannelId") or {}).get("value", "")
            if t["id"] in _seen(db) or (own and author == own) or author == t["snippet"].get("channelId"): continue
            replied = any(((r.get("snippet") or {}).get("authorChannelId") or {}).get("value") in (own, t["snippet"].get("channelId")) for r in (t.get("replies") or {}).get("comments", []))
            db.q("insert into yt_comments(id, channel_id, project_id, video_id, author, text, published_at, status) values(%s,%s,%s,%s,%s,%s,%s,%s) on conflict (id) do nothing",
                 [t["id"], ch["id"], v["project_id"], v["video_id"], sn.get("authorDisplayName"), sn.get("textDisplay") or sn.get("textOriginal"), sn.get("publishedAt"), "replied" if replied else "new"])
            got["found"] += 1
    _seen.cache = None
    pend = db.q("""select c.*, p.title, coalesce(ch.name, '') chara, coalesce(ch.personality, '') personality from yt_comments c left join video_projects p on p.id = c.project_id
                   left join characters ch on ch.id = p.character_id where c.channel_id=%s and c.status='new' order by c.published_at limit %s""", [ch["id"], max(budget_left, 0)])
    for i in range(0, len(pend), 10):
        batch = pend[i:i + 10]
        persona = next((f"返信の口調: キャラクター「{b['chara']}」({b['personality'] or '親しみやすい'})として。" for b in batch if b["chara"]), "返信の口調: 親しみやすく丁寧に。")
        items = [{"id": b["id"], "video": b["title"], "comment": (b["text"] or "")[:300]} for b in batch]
        try: res, _ = ctx.llm.json(f"{REPLY_RULES}\n{persona}\nコメント: {items}\n出力JSON: {{\"items\":[{{\"id\":\"\",\"action\":\"reply|skip\",\"reason\":\"\",\"reply\":\"\"}}]}}", temperature=0.6)
        except Exception: break
        dec = {x.get("id"): x for x in (res.get("items") or []) if isinstance(x, dict)}
        for b in batch:
            d = dec.get(b["id"]) or {}; text = (d.get("reply") or "").strip()
            if d.get("action") != "reply" or not text or "http" in text:
                db.q("update yt_comments set status='skipped', skip_reason=%s, handled_at=now() where id=%s", [d.get("reason") or "判断できず", b["id"]]); got["skipped"] += 1; continue
            try: rid = yt.reply(b["id"], text[:120])
            except Exception as e:
                if _perm(e): db.update("channels", ch["id"], {"growth_note": _perm_note(e)}); return got
                db.q("update yt_comments set status='failed', skip_reason=%s, handled_at=now() where id=%s", [str(e)[:200], b["id"]]); continue
            db.q("update yt_comments set status='replied', reply_text=%s, reply_id=%s, handled_at=now() where id=%s", [text[:120], rid, b["id"]]); got["replied"] += 1
    return got

def _seen(db) -> set:
    if getattr(_seen, "cache", None) is None: _seen.cache = {r["id"] for r in db.q("select id from yt_comments where created_at > now() - interval '90 days'")}
    return _seen.cache
_seen.cache = None

# ------------------------------------------------------------------ タイトル/サムネのA/B
def _genre_rates(db, genre_id, now) -> list[float]:
    rows = db.q("""select distinct on (s.video_id) s.views, pj.published_at from video_stats s join publishing_jobs pj on pj.external_id = s.video_id join video_projects p on p.id = pj.project_id
                   where p.genre_id=%s order by s.video_id, s.day desc""", [genre_id])
    return [_rate(r["views"], r["published_at"], now) for r in rows if r["published_at"]]

def _new_title(ctx, v: dict, insights: dict) -> dict:
    top = (insights.get(str(v["genre_id"])) or {}).get("top_titles") or []
    r, _ = ctx.llm.json(f"""YouTubeショートのタイトルを、クリックされやすい別案に書き直してください。
今のタイトル: {v['title']}
このジャンルで伸びたタイトル(参考。真似しすぎない): {top[:5]}
条件: 40字以内(外国語なら70文字以内)・内容は変えない(誇張・嘘・釣りの禁止)・冒頭に強い言葉・数字や疑問形の活用・今のタイトルと明確に違う切り口。
タイトルは今のタイトルと同じ言語で書く。
出力JSON: {{"title":""}}""", temperature=0.9)
    t = (r.get("title") or "").strip(); return {"title": t} if t and t != v["title"] and len(t) <= 100 else {}

def _thumb(ctx, yt, v: dict, title: str, genre: dict) -> bool | None:
    """新タイトルでサムネを作り直してアップロード。失敗/電話認証なしは None。"""
    from . import cards, render
    if not v.get("final_drive_file_id"): return None
    work = ctx.tmp(f"ab_{v['video_id']}")
    try:
        mp4 = ctx.drive.download(v["final_drive_file_id"], work / "v.mp4"); fr = render.extract_frame(mp4, 1.5, work / "f.png")
        th = cards.thumbnail(fr, title, genre.get("style") or {}, work / "t.jpg"); return yt.set_thumbnail(v["video_id"], th)
    except Exception: return None

def ab_titles(ctx, ch, yt, cfg: dict, insights: dict) -> dict:
    db = ctx.db; now = ctx.now(); out = {"started": 0, "kept": 0, "reverted": 0}
    after, ev = int(cfg.get("ab_after_days", 3)), int(cfg.get("ab_eval_days", 3))
    for t in db.q("select * from title_tests where channel_id=%s and status='running' and started_at < now() - (%s || ' days')::interval", [ch["id"], str(ev)]):   # 判定
        views = _latest_views(db, t["video_id"]); after_rate = _rate(views - t["views_at_start"], t["started_at"], now)
        keep = after_rate >= (t["rate_before"] or 0) * 0.7               # 公開直後より伸びは自然に落ちるため7割以上なら改善とみなす
        if not keep:
            try:
                yt.update_snippet(t["video_id"], t["old_title"], t["old_description"])
                if t["thumb_changed"]:
                    v = db.one("select p.thumbnail_drive_file_id from video_projects p where p.id=%s", [t["project_id"]])
                    if v and v["thumbnail_drive_file_id"]: w = ctx.tmp(f"abr_{t['video_id']}"); yt.set_thumbnail(t["video_id"], ctx.drive.download(v["thumbnail_drive_file_id"], w / "t.jpg"))
            except Exception: continue
        db.q("update title_tests set status=%s, rate_after=%s, decided_at=now() where id=%s", ["kept" if keep else "reverted", after_rate, t["id"]]); out["kept" if keep else "reverted"] += 1
        if keep and t["project_id"]: db.q("update video_projects set title=%s where id=%s", [t["new_title"], t["project_id"]])
    tested = {r["video_id"] for r in db.q("select video_id from title_tests where channel_id=%s", [ch["id"]])}
    for v in _videos(db, ch["id"], 30):
        if v["video_id"] in tested or not v["published_at"] or v["published_at"] > now - dt.timedelta(days=after): continue
        peers = _genre_rates(db, v["genre_id"], now)
        if len(peers) < 4: continue                                       # 比べる動画が少ないうちはしない
        views = _latest_views(db, v["video_id"]); rate = _rate(views, v["published_at"], now)
        if rate >= statistics.median(peers) * float(cfg.get("ab_threshold", 0.6)): continue
        try:
            new = _new_title(ctx, v, insights)
            if not new: continue
            cur = (yt.video_snippet(v["video_id"]).get("snippet") or {}); yt.update_snippet(v["video_id"], new["title"])
        except Exception as e:
            if _perm(e): db.update("channels", ch["id"], {"growth_note": _perm_note(e)}); return out
            continue
        thumb = bool(cfg.get("ab_thumbnail", True) and _thumb(ctx, yt, v, new["title"], db.get("genres", v["genre_id"]) or {}))
        db.insert("title_tests", {"video_id": v["video_id"], "project_id": v["project_id"], "channel_id": ch["id"], "old_title": cur.get("title") or v["title"], "new_title": new["title"],
                                  "old_description": cur.get("description"), "views_at_start": views, "rate_before": rate, "thumb_changed": thumb}); out["started"] += 1
    return out

# ------------------------------------------------------------------ 分析の集計(企画・台本へ反映)
def insights(db, now: dt.datetime) -> dict:
    rows = db.q("""select distinct on (s.video_id) s.video_id, s.views, s.avg_view_pct, pj.published_at, p.genre_id, p.title, vs.structure, bg.mood bgm_mood
                   from video_stats s join publishing_jobs pj on pj.external_id = s.video_id join video_projects p on p.id = pj.project_id
                   left join lateral (select structure from video_scripts where project_id = p.id order by version desc limit 1) vs on true
                   left join lateral (select a.mood from asset_usages u join assets a on a.id = u.asset_id where u.project_id = p.id and u.scene_idx = -1 limit 1) bg on true
                   order by s.video_id, s.day desc""")
    out: dict = {}
    for gid in {str(r["genre_id"]) for r in rows}:
        g = [{**r, "rate": _rate(r["views"], r["published_at"], now)} for r in rows if str(r["genre_id"]) == gid and r["published_at"]]
        if len(g) < 3: continue
        g.sort(key=lambda r: r["rate"], reverse=True); n = max(len(g) // 4, 1)
        st: dict = {}
        for r in g:
            if r["structure"]: st.setdefault(r["structure"], []).append(r["rate"])
        med = statistics.median(r["rate"] for r in g) or 1
        bm: dict = {}
        for r in g:
            if r.get("bgm_mood"): bm.setdefault(r["bgm_mood"], []).append(r["rate"])
        hours: dict = {}
        for r in g: hours.setdefault(r["published_at"].astimezone(JST).hour, []).append(r["rate"])
        ret = [r["avg_view_pct"] for r in g if r["avg_view_pct"] is not None]
        out[gid] = {"videos": len(g), "top_titles": [r["title"] for r in g[:n * 2] if r["title"]][:8], "low_titles": [r["title"] for r in g[-n:] if r["title"]][:5],
                    "structure_score": {k: round(statistics.mean(v) / med, 2) for k, v in st.items()},
                    "bgm_score": {k: round(statistics.mean(v) / med, 2) for k, v in bm.items() if len(v) >= 2}, "best_hours": [h for h, _ in sorted(hours.items(), key=lambda kv: -statistics.mean(kv[1]))[:3]],
                    "avg_view_pct": round(statistics.mean(ret), 1) if ret else None, "updated_at": now.isoformat()}
    for gid, rv in retention_insights(db).items(): out.setdefault(gid, {"videos": rv["videos"], "updated_at": now.isoformat()})["retention"] = rv
    db.set_setting("growth_insights", out); return out

def prompt_hint(db, genre_id) -> str:
    """企画・台本のプロンプトに足す一文(伸びた傾向)。データが無ければ空。"""
    if not db.setting("growth").get("use_insights", True): return ""
    g = (db.setting("growth_insights") or {}).get(str(genre_id)) or {}
    rv = g.get("retention") or {}; rh = ""
    if rv:                                                                          # 視聴維持: どの場面で見続けられ、どこで離脱したか(過去の動画の実データ)
        if rv.get("hook_keep") is not None: rh += f"\n【視聴維持の実績】冒頭3秒の時点で残っている視聴者は平均{rv['hook_keep']}%。" + ("冒頭で離脱が多いので、最初の一言をさらに強く・短く。" if rv["hook_keep"] < 70 else "")
        if rv.get("strong"): rh += f"\n見続けられた場面の例(こういう展開を増やす。真似しすぎない): {rv['strong'][:3]}" + (f" 傾向: {rv.get('strong_kinds')}" if rv.get("strong_kinds") else "")
        if rv.get("weak"): rh += f"\n離脱が多かった場面の例(こういう流れは短くするか避ける): {rv['weak'][:3]}" + (f" 傾向: {rv.get('weak_kinds')}" if rv.get("weak_kinds") else "")
    if not g.get("top_titles"): return rh
    s = f"\n【このチャンネルで伸びた動画のタイトル(傾向を参考に。真似しない)】{g['top_titles'][:5]}"
    if g.get("low_titles"): s += f"\n【伸びなかったタイトル(この方向は避ける)】{g['low_titles'][:3]}"
    if g.get("avg_view_pct") is not None and g["avg_view_pct"] < 60: s += "\n平均視聴率が低めなので、冒頭の引きと途中の離脱対策を特に強くする。"
    bs = g.get("bgm_score") or {}
    if len(bs) >= 2:
        best = max(bs, key=bs.get); worst = min(bs, key=bs.get)
        if bs[best] >= bs[worst] * 1.2: s += f"\nBGMは「{best}」の動画が伸びやすい(「{worst}」は伸びにくい)。内容に合う範囲で bgm_mood は {best} を優先する。"
    return s + rh

# ------------------------------------------------------------------ 投稿時
PL_LABEL = {"short": "ショート", "short_compilation": "ショート総集編", "long": "横長", "long_compilation": "横長総集編"}

def playlist_kind(project: dict) -> str:
    """動画の種類ごとに再生リストを分ける: ショート / ショート総集編 / 横長(通常動画) / 横長総集編。"""
    f = project.get("format") or "short"
    if f == "compilation": return "long_compilation" if (project.get("topic") or {}).get("compilation") == "long" else "short_compilation"
    return "long" if f == "long" else "short"

def playlist_key(project: dict) -> str:
    k = playlist_kind(project); g = str(project["genre_id"])
    return g if k == "short" else f"{g}:{k}"                                   # ショートは以前からのキー(既存の再生リストをそのまま使う)

def _playlist_on(db, genre_id) -> bool:
    """ジャンル設定の「再生リストにまとめる」(列が無い古いDBでは常にオン)。"""
    g = db.get("genres", genre_id) or {}
    return g.get("playlist", True) is not False

def enrich_description(db, ch: dict, project: dict, desc: str) -> str:
    """説明欄に関連動画・再生リストへの導線を足す(同じチャンネル・同じジャンルの新しい動画2本)。"""
    if not db.setting("growth").get("desc_links", True): return desc
    rel = db.q("""select p.title, pj.external_id from publishing_jobs pj join video_projects p on p.id = pj.project_id where pj.channel_id=%s and pj.platform='youtube'
                  and pj.status='published' and p.genre_id=%s and pj.project_id<>%s and pj.external_id is not null order by pj.published_at desc limit 2""", [ch["id"], project["genre_id"], project["id"]])
    from . import lang as L
    code = L.of(db.get("genres", project["genre_id"]) if project.get("genre_id") else None)
    lines = [f"▶ {r['title']}\nhttps://www.youtube.com/shorts/{r['external_id']}" for r in rel]
    pl = (ch.get("playlists") or {}).get(playlist_key(project))
    if pl and _playlist_on(db, project["genre_id"]): lines.append(f"{L.t(code, 'series')}\nhttps://www.youtube.com/playlist?list={pl}")
    rl = L.t(code, "related"); rl = rl if rl.startswith("【") else f"[{rl}]"
    return (desc + f"\n\n{rl}\n" + "\n".join(lines)).strip() if lines else desc

def on_published(ctx, ch: dict, project: dict, yt, video_id: str, script: dict | None) -> dict:
    """投稿直後: ジャンルの再生リストに追加、最初のコメント(問いかけ)を投稿。失敗しても投稿は成功のまま。"""
    db = ctx.db; cfg = db.setting("growth"); out = {}
    if cfg.get("playlists", True) and _playlist_on(db, project["genre_id"]):
        try:
            g = db.get("genres", project["genre_id"]); pls = dict(ch.get("playlists") or {}); key = playlist_key(project); kind = playlist_kind(project)
            name = g.get("name") or "シリーズ"; title = name if kind == "short" and pls.get(key) else f"{name}｜{PL_LABEL[kind]}"
            pid = yt.ensure_playlist(title, pls.get(key))
            if pls.get(key) != pid: pls[key] = pid; db.update("channels", ch["id"], {"playlists": pls}); ch["playlists"] = pls
            yt.add_to_playlist(pid, video_id); out["playlist"] = pid
        except Exception as e:
            if _perm(e): db.update("channels", ch["id"], {"growth_note": _perm_note(e)})
    if cfg.get("first_comment", True):
        try:
            r, _ = ctx.llm.json(f"""YouTubeショート動画の投稿者として、動画の下に最初のコメントを1つ書いてください。視聴者が答えたくなる問いかけ(二択・体験・予想など)を40字以内で。
宣伝・リンク・「チャンネル登録して」は書かない。動画タイトル: {project.get('title')} / 内容: {((script or {}).get('hook') or '')[:100]}
コメントは動画タイトルと同じ言語で書く(外国語の動画なら、その言語で自然に。文字数はその言語で短く)。
出力JSON: {{"comment":""}}""", temperature=0.8)
            c = (r.get("comment") or "").strip()
            if c and "http" not in c: out["comment_id"] = yt.post_comment(video_id, c[:120])
        except Exception as e:
            if _perm(e): db.update("channels", ch["id"], {"growth_note": _perm_note(e)})
    return out

# ------------------------------------------------------------------ 1日1回
# ------------------------------------------------------------------ 視聴維持(どの場面で見続けられたか)
def _keep_at(curve: list, r: float) -> float:
    """経過割合 r の時点の視聴維持率(前後の点で補間)。"""
    if not curve: return 0.0
    if r <= curve[0][0]: return curve[0][1]
    for (a, ka, _), (b, kb, _) in zip(curve, curve[1:]):
        if a <= r <= b: return ka + (kb - ka) * ((r - a) / (b - a) if b > a else 0)
    return curve[-1][1]

def scene_retention(curve: list, scenes: list[dict], durs: list[float], total: float) -> list[dict]:
    """視聴維持率のグラフを台本のシーンに重ねる: シーンの始め/終わりに残っていた割合、1秒あたりの離脱、同じ長さの動画と比べた良さ。"""
    out, t = [], 0.0
    for i, (sc, d) in enumerate(zip(scenes, durs)):
        a, b = t / total, min((t + d) / total, 1.0); t += d
        ka, kb = _keep_at(curve, a), _keep_at(curve, b); rel = [x[2] for x in curve if a <= x[0] <= b]
        on = sc.get("on_screen") or {}; post = on.get("post") or {}
        kind = ("冒頭" if i == 0 else "終盤" if i >= len(scenes) - 2 else "中盤") + (f"・{sc.get('emotion')}" if sc.get("emotion") not in (None, "neutral") else "") + \
               ("・数字" if on.get("number") else "") + ("・オチ" if post.get("ochi") in ("small", "big") else "") + ("・相づち" if post.get("kind") == "aizuchi" else "")
        out.append({"idx": i, "start": round(a * total, 2), "end": round(b * total, 2), "keep_start": round(ka, 3), "keep_end": round(kb, 3),
                    "drop_per_sec": round((ka - kb) / max(d, 0.5), 4), "rel": round(sum(rel) / len(rel), 3) if rel else None, "text": (sc.get("narration") or "")[:60], "kind": kind})
    return out

def analyse_retention(ctx, ch: dict, yt, limit: int = 10) -> int:
    """投稿から2日以上たった動画の視聴維持率を取り、シーンごとに「見続けられた/離脱した」を記録(1週間ごとに更新、投稿後30日まで)。"""
    db = ctx.db; n = 0
    if not hasattr(yt, "retention"): return 0
    rows = db.q("""select pj.external_id vid, pj.project_id, pj.published_at, p.duration_sec from publishing_jobs pj join video_projects p on p.id = pj.project_id
                   where pj.channel_id=%s and pj.platform='youtube' and pj.status='published' and pj.external_id is not null
                   and pj.published_at < %s and pj.published_at > %s
                   and not exists (select 1 from video_retention r where r.video_id = pj.external_id and r.analysed_at > %s)
                   order by pj.published_at desc limit %s""", [ch["id"], ctx.now() - dt.timedelta(days=2), ctx.now() - dt.timedelta(days=30), ctx.now() - dt.timedelta(days=7), limit])
    for r in rows:
        try: curve = yt.retention(r["vid"], r["published_at"].astimezone(JST).date().isoformat(), ctx.now().astimezone(JST).date().isoformat())
        except Exception as e:
            if _perm(e): db.update("channels", ch["id"], {"growth_note": _perm_note(e)})
            continue
        if len(curve) < 10: continue
        nar = db.one("select meta from generated_files where project_id=%s and kind='narration' order by created_at desc limit 1", [r["project_id"]])
        scenes = sorted(db.where("video_scenes", project_id=r["project_id"]), key=lambda x: x["idx"]); durs = ((nar or {}).get("meta") or {}).get("scene_durs") or []
        total = float(r["duration_sec"] or 0) or sum(durs)
        if not scenes or len(durs) != len(scenes) or total <= 0: continue
        per = scene_retention(curve, [dict(s) for s in scenes], durs, total)
        db.q("""insert into video_retention(video_id, project_id, curve, scenes, hook_keep, analysed_at) values(%s,%s,%s,%s,%s,now())
                on conflict (video_id) do update set curve=excluded.curve, scenes=excluded.scenes, hook_keep=excluded.hook_keep, analysed_at=now()""",
             [r["vid"], r["project_id"], Jsonb([list(x) for x in curve]), Jsonb(per), _keep_at(curve, min(3.0 / total, 1.0))]); n += 1
    return n

def retention_insights(db) -> dict:
    """ジャンルごと: 冒頭3秒で残る割合・見続けられた場面/離脱が多かった場面の例(台本づくりに反映する)。"""
    try: rows = db.q("""select p.genre_id, r.scenes, r.hook_keep from video_retention r join video_projects p on p.id = r.project_id order by r.analysed_at desc limit 300""")
    except Exception: return {}
    out: dict = {}
    for gid in {str(r["genre_id"]) for r in rows}:
        rs = [r for r in rows if str(r["genre_id"]) == gid]
        sc = [s for r in rs for s in (r["scenes"] or []) if s.get("idx", 0) > 0 and s.get("text")]
        if len(rs) < 2 or len(sc) < 6: continue
        sc.sort(key=lambda s: s["drop_per_sec"]); k = max(len(sc) // 8, 2)
        kinds_good = [s["kind"] for s in sc[:k]]; kinds_bad = [s["kind"] for s in sc[-k:]]
        out[gid] = {"videos": len(rs), "hook_keep": round(statistics.mean(r["hook_keep"] for r in rs if r["hook_keep"] is not None) * 100) if any(r["hook_keep"] is not None for r in rs) else None,
                    "strong": [s["text"] for s in sc[:k]][:4], "weak": [s["text"] for s in sc[-k:]][::-1][:4],
                    "strong_kinds": [x for x, _ in __import__("collections").Counter(kinds_good).most_common(3)], "weak_kinds": [x for x, _ in __import__("collections").Counter(kinds_bad).most_common(3)]}
    return out

def daily(ctx) -> dict:
    db = ctx.db; cfg = db.setting("growth"); report = {}
    chans = db.q("select * from channels where platform='youtube' and archived_at is null and status in ('connected','expiring') and token_enc is not null")
    for ch in chans:
        if ch.get("growth_note"): db.update("channels", ch["id"], {"growth_note": None}); ch["growth_note"] = None   # 直っていれば消える(また失敗した時だけ出し直す)
        yt = _yt(ctx, ch); collect_stats(ctx, ch, yt)
        if cfg.get("retention", True):
            try: report.setdefault("retention", 0); report["retention"] += analyse_retention(ctx, ch, yt)
            except Exception: pass
    ins = insights(db, ctx.now())
    left = int(cfg.get("reply_max_per_day", 40))
    for ch in chans:
        yt = _yt(ctx, ch); r = {}
        if cfg.get("comment_reply", True):
            r["comments"] = reply_comments(ctx, ch, yt, cfg, left); left -= r["comments"]["replied"]
        if cfg.get("ab_titles", True): r["ab"] = ab_titles(ctx, ch, yt, cfg, ins)
        report[ch["display_name"]] = r
    report["insights_genres"] = len(ins); return report
