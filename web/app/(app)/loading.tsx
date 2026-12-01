export default function Loading() {
  return <div aria-busy="true" aria-label="読み込み中"><div className="skel h-7 w-48 mb-4" /><div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">{[0, 1, 2, 3].map((i) => <div key={i} className="skel h-20" />)}</div><div className="space-y-3"><div className="skel h-20" /><div className="skel h-20" /><div className="skel h-28" /></div></div>;
}
