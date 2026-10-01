"use client";
import { useState } from "react";

export default function Login() {
  const [pw, setPw] = useState(""); const [err, setErr] = useState("");
  async function go(e: React.FormEvent) {
    e.preventDefault();
    const r = await fetch("/api/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ password: pw }) });
    r.ok ? (location.href = "/") : setErr("パスワードが違います。もう一度入力してください。");
  }
  return (
    <form onSubmit={go} className="max-w-sm mx-auto mt-24 space-y-3">
      <h1 className="text-xl font-bold">ログイン</h1>
      <input type="password" required value={pw} onChange={(e) => setPw(e.target.value)} placeholder="パスワード" className="w-full rounded bg-zinc-900 border border-zinc-700 p-2" />
      <button className="w-full rounded bg-red-600 py-2">ログイン</button>
      {err && <p className="text-red-400 text-sm">{err}</p>}
    </form>
  );
}
