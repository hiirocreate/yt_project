"use client";
import { useRef, useState } from "react";
import { api, Spinner } from "./ui";

export type Uploaded = { id: string; name: string; size: number; sha256: string; mime: string; width?: number; height?: number };
export async function sha256(file: File): Promise<string> { const d = await crypto.subtle.digest("SHA-256", await file.arrayBuffer()); return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join(""); }

/** Driveへ直接アップロードして Uploaded を返す（失敗は Error）。 */
export async function uploadToDrive(f: File, path: string): Promise<Uploaded> {
  const s = await api("/api/drive/session", "POST", { name: f.name, mime: f.type || "application/octet-stream", size: f.size, path }); if (!s.ok) throw new Error(s.data?.message ?? "開始できませんでした");
  const [hash, dim] = await Promise.all([sha256(f), f.type.startsWith("image/") ? new Promise<{ w: number; h: number } | null>((res) => { const i = new Image(); i.onload = () => res({ w: i.naturalWidth, h: i.naturalHeight }); i.onerror = () => res(null); i.src = URL.createObjectURL(f); }) : Promise.resolve(null)]);
  const r = await fetch(s.data.uploadUrl, { method: "PUT", headers: { "Content-Type": f.type || "application/octet-stream" }, body: f }); if (!r.ok) throw new Error("アップロードに失敗しました。もう一度お試しください。");
  const j = (await r.json()) as { id: string }; return { id: j.id, name: f.name, size: f.size, sha256: hash, mime: f.type, width: dim?.w, height: dim?.h };
}

/** Driveへ直接アップロード(アクセストークンはブラウザに渡さない)。SHA-256も計算し、重複登録の検知に使う。 */
export function Uploader({ path, accept, label, onDone }: { path: string; accept: string; label: string; onDone: (u: Uploaded) => Promise<string | void> | void }) {
  const ref = useRef<HTMLInputElement>(null); const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false);
  async function pick(f: File) {
    setBusy(true); setMsg("アップロード中…");
    try {
      const s = await api("/api/drive/session", "POST", { name: f.name, mime: f.type || "application/octet-stream", size: f.size, path }); if (!s.ok) throw new Error(s.data?.message ?? "開始できませんでした");
      const [hash, dim] = await Promise.all([sha256(f), f.type.startsWith("image/") ? new Promise<{ w: number; h: number } | null>((res) => { const i = new Image(); i.onload = () => res({ w: i.naturalWidth, h: i.naturalHeight }); i.onerror = () => res(null); i.src = URL.createObjectURL(f); }) : null]);
      const r = await fetch(s.data.uploadUrl, { method: "PUT", headers: { "Content-Type": f.type || "application/octet-stream" }, body: f }); if (!r.ok) throw new Error("アップロードに失敗しました。もう一度お試しください。");
      const j = (await r.json()) as { id: string }; const note = await onDone({ id: j.id, name: f.name, size: f.size, sha256: hash, mime: f.type, width: dim?.w, height: dim?.h }); setMsg(note || "追加しました");
    } catch (e) { setMsg((e as Error).message); } finally { setBusy(false); if (ref.current) ref.current.value = ""; }
  }
  return <div className="space-y-1"><input ref={ref} type="file" accept={accept} className="hidden" onChange={(e) => e.target.files?.[0] && pick(e.target.files[0])} />
    <button type="button" className="btn" disabled={busy} onClick={() => ref.current?.click()}>{busy && <Spinner />}{busy ? "処理中…" : label}</button>{msg && <div role="status" className="text-xs text-slate-300">{msg}</div>}</div>;
}
