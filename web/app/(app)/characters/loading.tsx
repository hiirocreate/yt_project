export default function Loading() {
  return <div aria-busy="true" aria-label="読み込み中"><div className="skel h-7 w-40 mb-3" /><div className="space-y-2 mb-6">{[0, 1].map((i) => <div key={i} className="skel h-16" />)}</div><div className="skel h-72" /></div>;
}
