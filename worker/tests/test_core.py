import datetime as dt, pytest
from factory import budget, reading, similarity, subtitles, licensing, metadata, factcheck
from factory.crypto import encrypt_json, decrypt_json
from factory.errors import BudgetExceeded, HoldForReview
import base64, os

def test_migration_applies_and_seeds(db):
    assert {g["slug"] for g in db.where("genres")} == {"genre-a", "genre-b"}
    assert db.setting("ai_budget")["base"] == 16.8 and db.setting("ai_video")["model"] == "gemini-omni-1.2-flash"
    assert db.one("select count(*) c from information_schema.tables where table_schema='public'")["c"] == 28   # 仕様の20テーブル + キャラクター4テーブル + 伸ばす機能3テーブル + 視聴維持1テーブル

def test_job_idempotency_and_claim(db):
    a = db.enqueue("plan", None, {}, idem="k1"); b = db.enqueue("plan", None, {}, idem="k1")
    assert a["id"] == b["id"]
    j = db.claim(["plan"], "w1"); assert j["status"] == "RUNNING" and j["attempts"] == 1
    assert db.claim(["plan"], "w2") is None                      # 二重取得しない
    db.fail_job(j, "boom", True); assert db.get("video_jobs", j["id"])["status"] == "RETRYING"

def test_budget_enforced_before_api_call(db):
    ai = db.setting("ai_video"); cost = budget.video_cost(ai, 8, "720p"); assert cost == 0.56
    for _ in range(30): budget.reserve(db, cost, "base")           # 30本×$0.56 = $16.80 ちょうど
    with pytest.raises(BudgetExceeded): budget.reserve(db, cost, "base")
    assert budget.affordable_seconds(db, ai, 8) == 0
    assert budget.status(db)["remaining"] > 3 - 1e-6              # regen+reserve枠は残る

def test_total_cap_is_20(db):
    budget.reserve(db, 16.8, "base"); budget.reserve(db, 1.2, "regen"); budget.reserve(db, 2.0, "reserve")
    with pytest.raises(BudgetExceeded): budget.reserve(db, 0.01, "reserve")
    assert budget.status(db)["remaining"] == 0

def test_budget_reconcile_blocks_when_invoice_higher(db):
    budget.ensure_month(db); budget.commit(db, budget.ensure_month(db), "base", 0, 10.0)
    r = budget.reconcile(db, 18.0); assert r["adjustment"] == 8.0
    with pytest.raises(BudgetExceeded): budget.reserve(db, 3.0, "base")     # 請求額ベースだと残り$2
    budget.reserve(db, 1.5, "base")

def test_affordable_seconds_scales_down(db):
    ai = db.setting("ai_video"); m = budget.ensure_month(db); budget.commit(db, m, "base", 0, 16.0)
    assert budget.affordable_seconds(db, ai, 8) == 8 - 0 if 0.8 / 0.07 >= 8 else True
    assert budget.affordable_seconds(db, ai, 15) == 11.0                 # 残$0.8 → 11秒まで
    budget.commit(db, m, "base", 0, 0.7); assert budget.affordable_seconds(db, ai, 8) == 0   # 3秒(0.21)未満の余地

def test_reading_and_subtitles():
    assert reading.normalize("高さは3776mです") == "高さは三千七百七十六メートルです"
    lines = subtitles.split_caption_lines("日本で一番高い山として知られています。"); assert all(len(l) <= 16 for l in lines)
    ass = subtitles.to_ass(subtitles.timeline([{"text": "富士山は日本一の山です。", "start": 0.3, "dur": 2.0}]), "pop", ["日本一"], mode="karaoke"); assert "\\kf" in ass and "日本一" in ass
    mix = subtitles.to_ass(subtitles.timeline([{"text": "これは驚きだ！", "start": 0, "dur": 1.0}, {"text": "なぜでしょうか？", "start": 1.2, "dur": 1.0}, {"text": "富士山は日本一の山です。", "start": 2.4, "dur": 2.0}]), "pop", ["日本一"]); assert "Impact" in mix and "\\alpha&HFF&" in mix

def test_similarity_blocks_dupes():
    s = similarity.max_similarity({"title": "富士山の高さの秘密", "text": "", "keywords": ["富士山"], "theme": None}, [{"id": "1", "title": "富士山の高さの秘密とは", "text": "", "keywords": ["富士山"], "theme": None}])
    assert s["score"] > 0.55 and s["against"] == "1"

def test_factcheck_flags_fabricated_numbers_and_missing_sources():
    sc = {"scenes": [{"narration": "利用者の87%が満足しています。標高は3776メートル。", "on_screen": {}}]}
    assert factcheck.unverified_numbers(sc, "標高は3776メートル", {"title": "", "angle": ""}) == ["87"]
    class L:
        def json(self, *a, **k): return {"claims": []}, {}
    with pytest.raises(HoldForReview): factcheck.check(L(), sc, "", [], {"title": ""}, {"source_policy": {"requires_sources": True}})
    with pytest.raises(HoldForReview): factcheck.check(L(), sc, "標高は3776メートル", [{"url": "https://www.gsi.go.jp/x", "rank": "gov", "title": "t"}], {"title": "", "angle": ""}, {})

def test_license_gate():
    ok = {"commercial_ok": True, "youtube_ok": True, "tiktok_ok": True, "expires_at": None}
    assert licensing.usable(ok)[0]
    assert not licensing.usable({**ok, "tiktok_ok": None})[0]                      # 未確認は使用不可
    assert not licensing.usable({**ok, "expires_at": dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)})[0]
    assert not licensing.usable(None)[0]

def test_schedule_respects_per_day():
    now = dt.datetime(2026, 12, 1, 8, 0, tzinfo=metadata.JST); s = metadata.schedule_times(["12:00", "19:00", "21:00"], 2, set(), now, days=2)
    assert len(s) == 4 and s[0].hour == 12 and s[1].hour == 19

def test_token_crypto_roundtrip():
    k = base64.b64encode(os.urandom(32)).decode(); blob = encrypt_json({"refresh_token": "abc"}, k)
    assert "abc" not in blob and decrypt_json(blob, k) == {"refresh_token": "abc"}

def test_pixabay_search_parses_hits_and_is_optional():
    from factory.stock import Pixabay, Pexels
    class H:
        def json(self, m, u, **kw): assert kw["params"]["key"] == "K"; return {"hits": [{"id": 1, "pageURL": "https://pixabay.com/videos/x-1/", "user": "u", "duration": 9, "videos": {"large": {"url": "https://cdn.pixabay.com/a.mp4", "width": 1920, "height": 1080}}}, {"id": 2, "videos": {}}]}
    r = Pixabay("K", H()).search("mountain"); assert len(r) == 1 and r[0]["creator"] == "u" and r[0]["url"].startswith("https://")
    assert Pixabay("").search("x") == [] and Pexels("").search("x") == []       # キーが無ければ空(モーション背景へフォールバック)
    assert Pixabay.license["commercial"] and Pixabay.source == "pixabay"

def test_firecrawl_research_feeds_material_and_sources():
    from factory.sources import Firecrawl, gather
    class H:
        def json(self, m, u, **kw):
            assert u.endswith("/v2/search") and kw["headers"]["Authorization"] == "Bearer K" and kw["json"]["scrapeOptions"]["formats"] == [{"type": "markdown"}]
            return {"success": True, "data": {"web": [
                {"url": "https://example.com/blog", "title": "ブログ", "markdown": "# 見出し\n[リンク](https://x)本文です。" * 20},
                {"url": "https://www.gsi.go.jp/x", "title": "国土地理院", "markdown": "富士山の標高は3776メートルです。" * 10},
                {"url": "https://short.example", "title": "短い", "markdown": "短"}]}}
    got = gather({"title": "富士山の標高", "keywords": ["富士山"]}, web=Firecrawl("K", H()))
    assert [s["rank"] for s in got["sources"]] == ["gov", "other"] and "国土地理院" in got["material"] and "](" not in got["material"]
    assert Firecrawl("").search("x") == []

def test_groq_falls_back_when_model_removed():
    from factory.llm import GroqText
    from factory.errors import FactoryError
    class H:
        seen = []
        def json(self, m, u, **kw):
            H.seen.append(kw["json"]["model"])
            if kw["json"]["model"] == "llama-3.3-70b-versatile": raise FactoryError('groq 404: {"error":{"code":"model_not_found"}}')
            return {"choices": [{"message": {"content": "{}"}}], "usage": {}}
    g = GroqText("k", "llama-3.3-70b-versatile", H()); r = g.complete("x")
    assert H.seen == ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"] and r["provider"] == "groq:openai/gpt-oss-120b"

def test_groq_shrinks_prompt_on_tpm_limit():
    from factory.llm import GroqText
    from factory.errors import FactoryError
    class H:
        sizes = []
        def json(self, m, u, **kw):
            n = len(kw["json"]["messages"][-1]["content"]); H.sizes.append(n)
            if n > 3000: raise FactoryError(f"groq 413: Request too large ... (TPM): Limit 3000, Requested {n}, please reduce")
            return {"choices": [{"message": {"content": "{}"}}], "usage": {}}
    prompt = "指示: 台本を書く。\n\n" + "資料" * 3000 + "\n\n出力はJSON"
    GroqText("k", "openai/gpt-oss-120b", H()).complete(prompt)
    assert H.sizes[0] > 3000 and H.sizes[-1] <= 3000

def test_regenerate_passes_failure_reason_to_script_prompt():
    from factory import scriptgen
    seen = []
    class L:
        def json(self, prompt, **kw):
            seen.append(prompt); sc = [{"narration": "あ" * 70, "on_screen": {"headline": "見出し"}, "visual": {"type": "motion"}} for _ in range(6)]
            return {"title": "t", "scenes": sc}, {"provider": "fake"}
    class D:
        def q(self, *a, **k): return []
    scriptgen.generate(L(), D(), {"title": "x"}, {"name": "g"}, 60, "", [], "shock", feedback="動画尺: 41.0秒 (基準70〜90秒)")
    assert "動画尺: 41.0秒" in seen[0] and "同じ問題が起きないように" in seen[0]

def test_stock_relevance_filters_unrelated_items():
    from factory.stock import relevance
    q = "snowy mountain sunrise"
    assert relevance(q, {"desc": "aerial view of snowy mountain peak at sunrise"}) > 0.6
    assert relevance(q, {"desc": "woman drinking coffee in cafe"}) == 0
    assert relevance(q, {"desc": "mountains, snow, landscape"}) >= 0.34

def test_thread_voice_pool_auto_and_manual():
    from factory.stages import thread_voice_pool as t
    auto = t({}, {"speaker": 3}, [2]); assert auto[0] == 11 and 2 not in auto and len(set(auto)) == len(auto)   # 自動: 男性の声中心(イッチ=玄野武宏)、キャラの声とは被らない
    assert sum(v in (11, 12, 13, 21, 42, 39, 40, 34) for v in auto[:6]) >= 5
    assert t({"thread_voices": [5, 6]}, {"speaker": 3}, []) == [5, 6]                                           # 旧設定(モード無し・ID有り)は手動扱い
    assert t({"thread_voices": [5, 6], "thread_voice_mode": "auto"}, {"speaker": 3}, [])[0] == 11

def test_factcheck_mode_fiction_skips():
    assert factcheck.mode_of({"style": {"format": "thread"}}) == "fiction" and factcheck.mode_of({}) == "auto"
    assert factcheck.check(None, {"scenes": []}, "", [], {"title": ""}, {"source_policy": {"factcheck": "fiction", "requires_sources": True}})["mode"] == "fiction"

def test_tempo_issues_detects_slow_script():
    from factory.scriptgen import tempo_issues
    slow = {"scenes": [{"narration": "さて、今回は富士山の標高について解説していきますので最後までぜひご覧ください。"}, {"narration": "富士山は高いです。とても有名です。多くの人が登ります。"}, {"narration": "富士山は高いです。"}]}
    t = " ".join(tempo_issues(slow)); assert "冒頭" in t and "つなぎ" in t and "語尾" in t and "繰り返し" in t
    assert tempo_issues({"hook": "富士山、実は伸びてる？", "scenes": [{"narration": "富士山、実は伸びてる？"}, {"narration": "答えはノー。"}, {"narration": "でも測り方で変わるんです。"}]}) == []

def test_tempo_speech_style():
    from factory.scriptgen import tempo_issues, build_prompt
    sc = {"hook": "富士山、実は伸びてる？", "scenes": [{"narration": "富士山、実は伸びてる？"}, {"narration": "答えはノーです。"}, {"narration": "測り方で変わるんです。"}]}
    assert any("くだけた" in x for x in tempo_issues(sc, "casual")) and tempo_issues(sc, "desu") == []
    p = build_prompt({"title": "t"}, {"name": "g", "style": {"speech": "casual"}}, "question", 60, "", [])
    assert "です・ます」は使わない" in p

def test_thread_aizuchi_marked():
    from factory.scriptgen import thread_to_scenes
    posts = [{"no": i + 1, "poster": "イッチ" if i == 0 else "A", "text": "草" if i == 1 else "これは長めの普通のレスやで。ほんまに。"} for i in range(8)]
    s = {"thread_title": "t", "views": [{"posts": posts[:4]}, {"posts": posts[4:]}]}; assert thread_to_scenes(s) == []
    az = [x["on_screen"]["post"]["aizuchi"] for x in s["scenes"]]; assert az[1] and not az[0] and not az[3]

def test_thread_dates_labels_and_title_card(tmp_path):
    import datetime as dt
    from factory import cards
    from factory.scriptgen import strip_labels
    now = dt.datetime(2026, 12, 7, 12, 0)
    d = cards.thread_date0("p1", "", now); assert d <= now - dt.timedelta(days=183) and d == cards.thread_date0("p1", "", now)      # 半年以上前の適当な日時(毎回同じ)
    assert all(cards.thread_date0(f"s{i}", "", now) <= now - dt.timedelta(days=183) for i in range(300))
    assert cards.thread_date0("p1", "2011-03-11 14:50", now) == dt.datetime(2011, 3, 11, 14, 50, 7)               # 内容に合わせた日時
    assert cards.thread_date0("p1", "2026-12-07 10:00", now) <= now - dt.timedelta(days=183)                      # 制作日付近は使わない
    assert cards.thread_date0("p1", "2026-08-01 21:00", now) != dt.datetime(2026, 8, 1, 21, 0, 7)                  # 半年以内の指定も使わない
    assert cards.post_time(d, 1) < cards.post_time(d, 2) < cards.post_time(d, 10)
    assert strip_labels("【小オチ】それな") == "それな" and strip_labels("大オチ：草") == "草" and strip_labels("オチがないやんけ") == "オチがないやんけ"
    assert cards.title_card("【悲報】ワイ、富士山の高さを3000mだと思っていたｗｗｗ", {}, tmp_path / "t.png").exists()

def test_nanj_prompt_and_polite_lint():
    from factory.scriptgen import build_thread_prompt, tempo_issues
    p = build_thread_prompt({"title": "富士山"}, {"name": "g"}, 60, "", [])
    assert "なんJ" in p and ("ふざけるレス" in p)
    posts = [{"narration": t, "on_screen": {"post": {"text": t, "ochi": "none"}}} for t in ["富士山は高いです", "そうですね", "知ってました", "ワイは知ってたで"]]
    assert any("丁寧語" in x for x in tempo_issues({"format": "thread", "scenes": posts}))

def test_thread_scene_count_ignores_chara_lines():
    from factory.scriptgen import validate
    post = lambda i: {"narration": "富士山ってマジで高いんやな", "on_screen": {"post": {"text": "x", "no": i}}}
    chara = {"narration": "ほんまかいな", "on_screen": {"chara_view": 0}}
    s = {"format": "thread", "title": "t", "scenes": [post(i) for i in range(24)] + [chara] * 15}     # レス24 + キャラのセリフ15 = 39
    assert not any("scenes数" in e for e in validate(s, 60))


def test_recent_news_parse_and_plan_with_news():
    from factory import planner
    class G:
        def complete(self, prompt, **kw):
            assert kw.get("grounded") and "直近7日" in prompt
            return {"text": "2026-12-10｜新しい駅弁が話題｜冬限定の駅弁が発売され行列に\n前置きです\n2026-12-11｜寒波で鍋需要｜スーパーで鍋の素の売上が伸びる", "sources": [{"url": "https://www.nhk.or.jp/x", "title": "NHK"}]}
    news = planner.recent_news(G(), {"name": "グルメ", "themes": ["食"]}, dt.datetime(2026, 12, 14))
    assert [n["headline"] for n in news] == ["新しい駅弁が話題", "寒波で鍋需要"] and news[0]["sources"][0]["url"].startswith("https://www.nhk")
    assert planner.recent_news(None, {"name": "x"}, dt.datetime(2026, 12, 14)) == []
    class L:
        def json(self, prompt, **kw):
            assert "【直近のニュース(時事ネタ)】" in prompt and "news_ref" in prompt
            return {"topics": [{"title": "駅弁の歴史", "news_ref": None, "interest": 9}, {"title": "冬の駅弁が行列になる理由", "news_ref": 1, "interest": 7}]}, {}
    class DB:
        def q(self, *a): return []
        def setting(self, k): return {"similarity_block": 0.8} if k == "quality" else {}
    t = planner.plan_topic(DB(), L(), {"id": "g", "name": "グルメ"}, news=news, news_mode="theme")
    assert t["title"] == "冬の駅弁が行列になる理由" and t["news"]["headline"] == "新しい駅弁が話題" and t["news"]["mode"] == "theme" and "news_ref" not in t
    from factory import scriptgen
    assert "【時事ネタ】" in scriptgen.news_note(t) and scriptgen.news_note({"title": "x"}) == ""


def test_hook_required_in_tempo_check():
    from factory import scriptgen
    base = {"scenes": [{"narration": "富士山は実は動いている。"}]}
    assert any("hook" in x for x in scriptgen.tempo_issues(base))
    assert any("hookが長い" in x for x in scriptgen.tempo_issues({**base, "hook": "あ" * 25}))
    assert not any("hook" in x for x in scriptgen.tempo_issues({**base, "hook": "富士山、実は動いてる"}))


def test_lipsync_is_held_not_fluent():
    from factory.character import lipsync
    ev = []; t = 0.0
    for i in range(60):
        for sh, d in (("small", 0.05), (["open", "wide", "round", "small"][i % 4], 0.1)): ev.append({"t0": t, "t1": t + d, "shape": sh}); t += d
    w = lipsync.weights(ev, 30, t); s = list(w.argmax(axis=1))
    assert set(s) <= {0, 1, 2}                                                     # 閉/小/開の3形だけ
    runs = []; r = 1
    for a, b in zip(s, s[1:]):
        if a == b: r += 1
        else: runs.append(r); r = 1
    assert min(runs) >= 3 and sum(a != b for a, b in zip(s, s[1:])) / t <= 7       # 0.1秒以上保持・1秒7回以下


def test_shrink_prompt_keeps_instructions_and_dialogue_salvage():
    from factory.llm import shrink_prompt
    from factory.scriptgen import normalize_dialogue
    p = "台本を作って\n【調査資料(これ以外の事実を足さない)】\n" + "資料" * 3000 + "\n【情報源】\n- x\n【テンポ(最重要)】短く\n出力JSON: {\"scenes\":[]}"
    r = shrink_prompt(p, 4000); assert len(r) < len(p) - 3000 and "出力JSON" in r and "【テンポ" in r
    q = "前置き\n\n" + "指示" * 800 + "\n出力JSON: {}"; assert shrink_prompt(q, 500) == q                    # 指示しか無ければ削らない
    s = {"scenes": [{"narration": "富士山は動いてる。えっ本当？"}, {"lines": [{"speaker": "B", "text": "うそ"}]}]}
    assert normalize_dialogue(s, ["A", "B"]) == [] and [l["speaker"] for l in s["scenes"][0]["lines"]] == ["A", "B"]   # lines忘れはナレーションから救う


def test_groq_json_validate_failed_retries_without_json_mode_and_quota_skips_fast():
    from factory.llm import GroqText
    from factory.errors import FactoryError, RateLimited
    from factory.http import Http
    class H:
        seen = []
        def json(self, m, u, **kw):
            b = kw["json"]; H.seen.append((b["model"], "response_format" in b))
            if b["model"] == "openai/gpt-oss-120b": raise FactoryError('groq 400: {"error":{"code":"json_validate_failed","failed_generation":""}}')
            return {"choices": [{"message": {"content": '{"ok":1}'}}], "usage": {}}
    r = GroqText("k", "openai/gpt-oss-120b", H()).complete("x", json_mode=True)
    assert H.seen == [("openai/gpt-oss-120b", True), ("openai/gpt-oss-120b", False), ("openai/gpt-oss-20b", True)] and r["text"] == '{"ok":1}'
    class R:
        status_code = 429; text = '{"error":{"code":429,"message":"You exceeded your current quota, please check your plan"}}'
    class S:
        n = 0
        def request(self, *a, **k): S.n += 1; return R()
    slept = []
    with pytest.raises(RateLimited, match="quota exhausted"): Http(S(), sleep=slept.append).request("POST", "u", service="gemini")
    assert S.n == 1 and slept == []                                               # 1日の枠切れは待たずに次のAIへ


def test_tiktok_status_notes_explain_where_and_why():
    from factory.publish_tiktok import TikTok
    class H:
        def __init__(self, st, fr=None): self.st, self.fr = st, fr
        def json(self, m, u, **kw):
            if "oauth" in u: return {"access_token": "a"}
            return {"data": {"status": self.st, "fail_reason": self.fr}}
    s = TikTok("k", "s", "r", H("SEND_TO_USER_INBOX")).status("p"); assert s["state"] == "tiktok_confirm_wait" and "受信箱" in s["note"] and "Target users" in s["note"]
    f = TikTok("k", "s", "r", H("FAILED", "frame_rate_check_failed")).status("p"); assert f["state"] == "failed" and "フレームレート" in f["note"]
    u = TikTok("k", "s", "r", H("WEIRD_NEW")).status("p"); assert u["state"] == "tiktok_transferring" and "WEIRD_NEW" in u["note"]


def test_quota_exhausted_jobs_wait_for_reset():
    from factory import runner
    from factory.errors import RateLimited
    assert runner.quota_out(RateLimited("gemini quota exhausted: 429 ...; groq:x: groq 400 json_validate_failed"))
    assert not runner.quota_out(ValueError("quota")) and not runner.quota_out(RateLimited("invalid JSON from LLM: x"))
    now = dt.datetime(2026, 12, 16, 3, 0, tzinfo=dt.timezone.utc)
    assert runner.quota_reset(now) == dt.datetime(2026, 12, 16, 8, 10, tzinfo=dt.timezone.utc)
    assert runner.quota_reset(now.replace(hour=9)) == dt.datetime(2026, 12, 17, 8, 10, tzinfo=dt.timezone.utc)


def test_llm_falls_back_across_free_models_then_paid():
    from factory import llm as L
    from factory.errors import RateLimited
    L._EXHAUSTED.clear()
    class H:
        calls = []
        def json(self, m, u, **kw):
            H.calls.append(u)
            if "gemini-free-a" in u: raise RateLimited("gemini quota exhausted: 429")
            return {"candidates": [{"content": {"parts": [{"text": '{"ok":1}'}]}}], "usageMetadata": {}}
    import factory.character.vision as V
    orig = V.vision_candidates; V.vision_candidates = lambda keys, pref, http=None: ["gemini-free-a", "gemini-free-b"]
    try:
        g = L.GeminiText("keyAAAAAA", "gemini-free-a", H()); r = g.complete("x")
        assert r["provider"] == "gemini:gemini-free-b" and ("keyAAAAAA"[-6:], "gemini-free-a") in L._EXHAUSTED     # 枠切れは別のモデルへ
        blocked = L.GeminiText("paidkey", "m", H(), paid=True, guard=lambda: (_ for _ in ()).throw(RateLimited("AI予算の残りが少ない")))
        with pytest.raises(RateLimited): blocked.complete("x")                                                   # 予算が無ければ有料キーは使わない
    finally: V.vision_candidates = orig; L._EXHAUSTED.clear()
    class G:
        seen = []
        def json(self, m, u, **kw):
            G.seen.append(kw["json"]["model"])
            if kw["json"]["model"] == "openai/gpt-oss-120b": raise RateLimited("groq unavailable after retries: 429: Rate limit reached")
            return {"choices": [{"message": {"content": "{}"}}], "usage": {}}
    r = L.GroqText("k", "openai/gpt-oss-120b", G()).complete("x"); assert G.seen == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def test_assemble_many_clips_in_chunks(tmp_path, monkeypatch):
    """クリップが多い時は20本ずつ先につなぐ(長い横長動画でメモリ不足にならない)。長さは台本どおり。"""
    import subprocess, wave
    from factory import render
    monkeypatch.setattr(render, "CHUNK", 4)
    clips, durs = [], []
    for i in range(11):
        d = 0.6; p = tmp_path / f"c{i}.mp4"; extra = 0.2 if i < 10 else 0
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c=0x{(i * 20):02x}3355:s=320x568:r=30:d={d + extra}", "-pix_fmt", "yuv420p", str(p)], check=True)
        clips.append(p); durs.append(d)
    nar = tmp_path / "n.wav"
    with wave.open(str(nar), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x00\x00" * 24000 * 7)
    ass = tmp_path / "s.ass"; ass.write_text("[Script Info]\nScriptType: v4.00+\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize\nStyle: Default,Arial,40\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    out = render.assemble(clips, durs, ["fade"] * 10, 0.2, ass, nar, tmp_path / "out.mp4", preset="ultrafast")
    d = float(render.probe(out)["format"]["duration"]); assert abs(d - sum(durs)) < 0.25, d


def test_tiktok_rotated_refresh_token_is_reported_and_transient_errors_are_not_disconnects():
    from factory.publish_tiktok import TikTok
    from factory.errors import AuthExpired, RateLimited
    class H:
        def __init__(self, mode): self.mode = mode
        def json(self, m, u, **kw):
            if "oauth" in u:
                if self.mode == "busy": raise RateLimited("tiktok-auth unavailable after retries: 503")
                if self.mode == "dead": return {"error": "invalid_grant"}
                return {"access_token": "a", "refresh_token": "r2"}
            return {"data": {"status": "SEND_TO_USER_INBOX"}}
    saved = []; t = TikTok("k", "s", "r1", H("ok")); t.on_refresh = saved.append; t.status("p"); assert saved == ["r2"]
    with pytest.raises(RateLimited): TikTok("k", "s", "r1", H("busy")).status("p")          # 一時的な障害は接続切れにしない
    with pytest.raises(AuthExpired): TikTok("k", "s", "r1", H("dead")).status("p")


def test_growth_note_only_for_real_permission_problems():
    from factory import growth
    from factory.errors import PermanentError
    assert growth._perm_note(PermanentError('youtube-growth 403: {"reason": "quotaExceeded"}')) is None                 # 1日の上限は再連携不要
    assert growth._perm_note(PermanentError('youtube-growth 403: {"reason": "commentsDisabled"}')) is None
    assert "追加の権限" in growth._perm_note(PermanentError('403: {"reason": "insufficientPermissions"}'))
    assert "有効" in growth._perm_note(PermanentError('403 accessNotConfigured: YouTube Analytics API has not been used in project'))

def test_llm_json_repairs_broken_output():
    """AIの出力JSONの崩れ(制御文字・後ろの説明文・末尾カンマ・カンマ抜け・途中切れ)を自動で直して読む。"""
    from factory.llm import extract_json
    assert extract_json('{"a": "x\ny"}') == {"a": "x\ny"}
    assert extract_json('{"a":1} 以上です。{"b":2}') == {"a": 1}
    assert extract_json('```json\n{"a":[1,2,],}\n```') == {"a": [1, 2]}
    assert extract_json('前置き {"title":"t","scenes":[{"n":"a"},{"n":"b"') == {"title": "t", "scenes": [{"n": "a"}, {"n": "b"}]}
    assert extract_json('{"a":"1"\n"b":"2"}') == {"a": "1", "b": "2"}

def test_llm_json_switches_provider_after_repeated_broken_json():
    from factory.llm import LLMRouter
    class P:
        def __init__(self, name, text): self.name, self.text, self.n = name, text, 0
        def complete(self, prompt, **kw): self.n += 1; return {"text": self.text, "provider": self.name}
    bad, good = P("bad", "すみません、出力できません"), P("good", '{"ok": true}')
    r = LLMRouter([bad, good]); out, meta = r.json("x")
    assert out == {"ok": True} and meta["provider"] == "good" and bad.n == 2

def test_script_types_are_coerced_and_mechanical_issues_fixed():
    """文字列の所に辞書・配列が来ても止まらない。画面表示なし・長すぎるタイトル・AI映像の多さはその場で直す。長さだけ少し外れた台本は保留にしない。"""
    from factory import scriptgen as S
    s = S.coerce_script({"title": {"text": "あ" * 70}, "hook": ["つかみ", "です"], "hashtags": "#a #b", "thumb": "x",
                         "scenes": [{"narration": {"text": "一文目。"}, "lines": [{"speaker": "A", "text": {"content": "せりふ"}}], "visual": "night city", "importance": "高"},
                                    "二つ目の場面。", {"lines": ["行だけ"], "on_screen": "見出し"}]})
    assert s["hook"] == "つかみです" and s["hashtags"] == ["#a", "#b"] and s["thumb"] == {} and len(s["scenes"]) == 3
    assert s["scenes"][0]["narration"] == "一文目。" and s["scenes"][0]["lines"][0]["text"] == "せりふ" and s["scenes"][0]["visual"]["query"] == "night city" and s["scenes"][0]["importance"] == 0.5
    assert s["scenes"][2]["narration"] == "行だけ" and s["scenes"][2]["on_screen"]["headline"] == "見出し"
    s2 = {"title": "い" * 70, "hook": "", "scenes": [{"narration": "x", "visual": {"type": "ai"}} for _ in range(5)]}
    fixed = S.autofix(s2, {"title": "企画"}); assert len(s2["title"]) <= 60 and s2["scenes"][0]["on_screen"]["headline"] and sum(1 for x in s2["scenes"] if x["visual"]["type"] == "ai") == 3 and fixed
    long_ok = {"scenes": [{"narration": "あ" * 30} for _ in range(6)]}
    want = 30 * S.CHARS_PER_SEC
    assert S.soft_ok([f"文字数が目標外(180字/目標{int(want)}字)"], long_ok, int(180 / S.CHARS_PER_SEC / 0.7)) and not S.soft_ok(["タイトルが不正"], long_ok, 30)

def test_factcheck_accepts_list_verdict_and_keeps_layout():
    from factory import factcheck
    class L:
        def json(self, prompt, **kw):
            if "検証" in prompt: return [{"claim": {"text": "主張"}, "verdict": "supported"}, "文字列だけ"], {}
            return {"scenes": [{"narration": "直した文", "on_screen": {"headline": "変えない"}}]}, {}
    rep = factcheck.check(L(), {"narration": "x", "scenes": [{"narration": "x"}]}, "資料", [{"url": "u"}], {}, {"source_policy": {"requires_sources": True}})
    assert rep["claims"][0]["claim"] == "主張" and rep["claims"][0]["verdict"] == "SUPPORTED" and rep["unsupported"] == 1
    sc = {"scenes": [{"narration": "元の文", "on_screen": {"headline": "元"}}]}
    out = factcheck.repair(L(), sc, {"numbers": ["3"]}); assert out["scenes"][0]["narration"] == "直した文" and out["scenes"][0]["on_screen"]["headline"] == "元"


def test_thinking_level_by_model():
    from factory.llm import thinking_config
    assert thinking_config("gemini-3.6-flash", "low") == {"thinkingLevel": "low"} and thinking_config("gemini-2.5-flash", "low") == {"thinkingBudget": 1024}
    assert thinking_config("llama-3.3-70b", "low") is None and thinking_config("gemini-3.6-flash", None) is None

def test_editor_review_revises_only_when_low_score_and_still_valid():
    from factory import scriptgen as S
    base = {"title": "t", "hook": "h", "scenes": [{"narration": "あ" * 40, "on_screen": {"headline": "x"}} for _ in range(6)]}
    class L:
        def __init__(self, r): self.r = r
        def json(self, prompt, **kw): assert kw.get("think") == "medium" and "採点基準" in prompt; return self.r, {}
    good = S.review(L({"score": 9, "problems": []}), dict(base), {}, {"name": "g"}, "資料", 36, [])
    assert good["scenes"][0]["narration"] == "あ" * 40 and good["review"]["score"] == 9
    fixed = S.review(L({"score": 5, "problems": ["つかみが弱い"], "hook": "まさか", "scenes": [{"narration": "い" * 40} for _ in range(6)]}), dict(base), {}, {"name": "g"}, "資料", 36, [])
    assert fixed["scenes"][0]["narration"] == "い" * 40 and fixed["scenes"][0]["on_screen"]["headline"] == "x" and fixed["hook"] == "まさか" and fixed["review"]["revised"]
    broken = S.review(L({"score": 3, "scenes": [{"narration": "う"}]}), dict(base), {}, {"name": "g"}, "資料", 36, [])
    assert broken["scenes"][0]["narration"] == "あ" * 40                         # 形が崩れた直しは使わない

def test_thumbnail_text_is_short_and_big():
    """サムネの一言: AIが付け忘れても作る(だめなら題名から短く)。長い題名は短い一言にして大きく載せる。文字の大きさの基準は一覧で読める大きさ。"""
    from factory import scriptgen as S, thumbstyle as TS
    class Bad:
        def json(self, *a, **k): raise RuntimeError("x")
    s = S.ensure_thumb_text(Bad(), {"title": "【衝撃】都市伝説「きさらぎ駅」の真相がヤバすぎた件"}, {"language": "ja"})
    assert s["thumb"]["text"] == "きさらぎ駅"
    class Good:
        def json(self, *a, **k): return {"text": "存在しない駅", "sub": "きさらぎ駅", "em": "駅"}, {}
    assert S.ensure_thumb_text(Good(), {"title": "長い題名です長い題名です長い題名です"}, {})["thumb"] == {"text": "存在しない駅", "sub": "きさらぎ駅", "em": "駅"}
    im, rep = TS.compose_checked((1080, 1920), "【衝撃】都市伝説「きさらぎ駅」の真相がヤバすぎた件について解説", "horror", art_chars=True, emphasis="駅", seed="a")
    assert rep["text"] == "きさらぎ駅" and im.info["min_font"] >= 1080 * 0.11 and rep["passed"] is not None

def test_youtube_tags_mix_keywords_and_trending_tags():
    from factory import metadata as md
    tags = md.youtube_tags({"hashtags": ["#都市伝説", "#怖い話"], "title_emphasis": "駅", "thumb": {"text": "存在しない駅"}}, {"keywords": ["きさらぎ駅", "異界駅"], "theme": "怪談"},
                           {"name": "ホラー", "themes": ["心霊"]}, [{"tags": ["ホラー", "怖い"]}, {"tags": ["怖い", "実話"]}, {"tags": ["実話"]}])
    assert tags[:2] == ["きさらぎ駅", "異界駅"] and "怖い" in tags and "実話" in tags and "ホラー" in tags and "shorts" in tags and len(tags) == len(set(t.lower() for t in tags))
    many = md.youtube_tags({"hashtags": [f"タグ{i}" * 4 for i in range(80)]}, {}, {}); assert sum(len(t) + 1 for t in many) <= 450


def test_english_script_has_no_japanese_hedges_or_punctuation():
    from factory import scriptgen as S, factcheck as F
    s = {"hook": "Wait.", "scenes": [{"narration": "Riders claim it vanishedと言われています。", "visual": {"type": "video"}},
                                     {"narration": "Is it real?という説があります。The answer is up to you.。"}]}
    s = S.coerce_script(s)
    assert s["scenes"][0]["visual"]["type"] == "stock"
    out = S.clean_foreign(s, "en")
    assert out["scenes"][0]["narration"] == "Riders claim it vanished"
    assert out["scenes"][1]["narration"] == "Is it real? The answer is up to you."
    assert S.clean_foreign({"scenes": [{"narration": "本当と言われています。"}]}, "ja")["scenes"][0]["narration"] == "本当と言われています。"
    seen = {}
    class L:
        def json(self, p, **k): seen["p"] = p; return {"scenes": [{"narration": "a"}, {"narration": "b"}]}, "x"
    F.hedge(L(), {"scenes": [{"narration": "x"}, {"narration": "y"}]}, ["c"], "en")
    assert "Never add Japanese" in seen["p"] and "と言われています" not in seen["p"]


def test_drive_prefers_reconnected_token_and_refreshes_after_401():
    from factory.drive import Drive
    from factory.errors import AuthExpired, PermanentError
    calls = []
    class H:
        def json(self, m, url, data=None, **k):
            calls.append(data["refresh_token"])
            if data["refresh_token"] == "old": raise PermanentError('drive-auth 400: {"error": "invalid_grant"}')
            return {"access_token": f"tok{len(calls)}", "expires_in": 3600}
        n = 0
        def request(self, m, url, headers=None, **k):
            H.n += 1
            if H.n == 1: raise AuthExpired("drive")              # 1回目: アクセストークン切れ
            class R: status_code = 200; headers_ = headers
            return R()
    d = Drive("c", "s", ["old", "new"], "root", H())
    r = d._req("GET", "https://x")
    assert calls == ["old", "new", "old", "new"] and r.headers_["Authorization"] == "Bearer tok4"
    try: Drive("c", "s", ["old"], "root", H())._token(); assert False
    except AuthExpired: pass
