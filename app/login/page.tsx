"use client";
import { createBrowserClient } from "@supabase/ssr";
import { useState } from "react";

export default function Login() {
  const [email, setEmail] = useState(""); const [sent, setSent] = useState(false); const [err, setErr] = useState("");
  async function go(e: React.FormEvent) {
    e.preventDefault();
    const sb = createBrowserClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!);
    const { error } = await sb.auth.signInWithOtp({ email, options: { emailRedirectTo: location.origin } });
    error ? setErr("メールを送信できませんでした。アドレスを確認してもう一度お試しください。") : setSent(true);
  }
  return (
    <form onSubmit={go} className="max-w-sm mx-auto mt-24 space-y-3">
      <h1 className="text-xl font-bold">ログイン</h1>
      {sent ? <p>メールのリンクからログインしてください。</p> : <>
        <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="メールアドレス" className="w-full rounded bg-zinc-900 border border-zinc-700 p-2" />
        <button className="w-full rounded bg-red-600 py-2">ログインリンクを送る</button>
        {err && <p className="text-red-400 text-sm">{err}</p>}
      </>}
    </form>
  );
}
