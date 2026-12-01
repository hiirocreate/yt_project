export default function Loading() {
  return <div aria-busy="true" aria-label="読み込み中"><div className="skel h-8 w-64 mb-2" /><div className="skel h-4 w-40 mb-4" /><div className="flex gap-2 mb-4">{[0, 1, 2].map((i) => <div key={i} className="skel h-11 w-36" />)}</div><div className="skel h-[420px] max-w-[360px] mx-auto mb-4" /><div className="skel h-24" /></div>;
}
