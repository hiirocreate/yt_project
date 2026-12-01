export default function Loading() {
  return <div aria-busy="true" aria-label="読み込み中"><div className="skel h-7 w-40 mb-4" /><div className="skel h-16 mb-3" /><div className="space-y-2">{[0, 1, 2].map((i) => <div key={i} className="skel h-20" />)}</div></div>;
}
