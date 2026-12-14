"use client";
import { createContext, useContext, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { api, Spinner } from "./ui";
import { Icon } from "@/components/Icon";

type Ctx = { on: boolean; sel: Set<string>; toggle: (id: string) => void };
const C = createContext<Ctx>({ on: false, sel: new Set(), toggle: () => {} });

/** 動画一覧の選択モード: 「選択」→ チェック / すべて選択 → まとめて削除。 */
export function BulkSelect({ ids, deletable, children }: { ids: string[]; deletable: string[]; children: ReactNode }) {
  const r = useRouter(); const [on, setOn] = useState(false); const [sel, setSel] = useState<Set<string>>(new Set()); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState<{ ok: boolean; t: string } | null>(null);
  const toggle = (id: string) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const all = ids.length > 0 && ids.every((i) => sel.has(i)); const blocked = [...sel].filter((i) => !deletable.includes(i)).length;
  async function del() {
    if (!sel.size || !confirm(`選択した${sel.size}本の動画を削除します。${blocked ? `（うち${blocked}本は投稿済みのため削除されません）` : ""}\nDriveのファイルもゴミ箱に移ります（30日間は復元可）。よろしいですか？`)) return;
    setBusy(true); setMsg(null); const x = await api("/api/projects/bulk", "POST", { action: "delete", ids: [...sel] }); setBusy(false);
    if (!x.ok) return setMsg({ ok: false, t: `削除できませんでした（${x.data?.message ?? "通信エラー"}）` });
    setMsg({ ok: true, t: `${x.data.deleted}本を削除しました${x.data.skipped ? `・${x.data.skipped}本は削除できませんでした（${(x.data.reasons ?? []).join(" / ")}）` : ""}` }); setSel(new Set()); r.refresh();
  }
  return <C.Provider value={{ on, sel, toggle }}>
    <div className="flex flex-wrap items-center gap-2 mb-2 min-h-11">
      <button className={`btn ${on ? "btn-acc" : ""}`} onClick={() => { setOn(!on); setSel(new Set()); setMsg(null); }}>{on ? "選択をやめる" : <span className="inline-flex items-center gap-1.5"><Icon name="checksq" />選択</span>}</button>
      {on && <><button className="btn" onClick={() => setSel(all ? new Set() : new Set(ids))}>{all ? "選択を解除" : `すべて選択（${ids.length}）`}</button>
        <button className="btn btn-danger inline-flex items-center gap-1.5 disabled:opacity-50" disabled={!sel.size || busy} onClick={del}>{busy && <Spinner />}<Icon name="trash" />削除（{sel.size}）</button></>}
    </div>
    {msg && <p role="status" className={`text-sm mb-2 ${msg.ok ? "text-emerald-300" : "text-rose-300"}`}>{msg.t}</p>}
    {children}</C.Provider>;
}

export function SelectBox({ id }: { id: string }) {
  const { on, sel, toggle } = useContext(C); if (!on) return null;
  return <label className="flex items-center self-stretch pr-1 cursor-pointer" onClick={(e) => e.stopPropagation()}><input type="checkbox" className="h-5 w-5 accent-[var(--acc)]" checked={sel.has(id)} onChange={() => toggle(id)} aria-label="選択" /></label>;
}
