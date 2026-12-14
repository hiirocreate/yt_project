"use client";
import { LegalLinks } from "@/components/LegalLinks";
import { useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Logo } from "@/components/Icon";

export default function Login() {
  const [email, setEmail] = useState(""); const [pw, setPw] = useState(""); const [mode, setMode] = useState<"in" | "up">("in"); const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false);
  async function go(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setMsg(""); const sb = supabaseBrowser();
    const { error } = mode === "in" ? await sb.auth.signInWithPassword({ email, password: pw }) : await sb.auth.signUp({ email, password: pw });
    setBusy(false);
    if (error) return setMsg(mode === "in" ? "メールアドレスまたはパスワードが違います。" : `登録できませんでした: ${error.message}`);
    if (mode === "up") return setMsg("確認メールを送信しました（設定によっては不要です）。最初に登録した方が管理者になります。");
    location.href = "/";
  }
  return (
    <main className="min-h-screen grid place-items-center p-4">
      <form onSubmit={go} className="card p-6 w-full max-w-sm space-y-4">
        <h1 className="text-xl font-bold flex items-center gap-2"><Logo className="w-9 h-9" />Short Video Factory</h1>
        <div><label className="lbl" htmlFor="e">メールアドレス</label><input id="e" className="inp" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div><label className="lbl" htmlFor="p">パスワード</label><input id="p" className="inp" type="password" autoComplete={mode === "in" ? "current-password" : "new-password"} minLength={8} required value={pw} onChange={(e) => setPw(e.target.value)} /></div>
        <button className="btn btn-acc w-full" disabled={busy}>{mode === "in" ? "ログイン" : "管理者として登録"}</button>
        {msg && <p role="alert" className="text-sm text-amber-300">{msg}</p>}
        <button type="button" className="text-xs text-slate-400 underline" onClick={() => setMode(mode === "in" ? "up" : "in")}>{mode === "in" ? "初回のみ: 管理者アカウントを作成" : "ログインへ戻る"}</button>
      </form>
      <LegalLinks className="justify-center mt-4" />
    </main>
  );
}
