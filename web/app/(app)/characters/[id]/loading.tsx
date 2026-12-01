export default function Loading() {
  return <div aria-busy="true" aria-label="読み込み中"><div className="skel h-8 w-56 mb-4" /><div className="skel h-36 mb-4" /><div className="grid grid-cols-2 sm:grid-cols-3 gap-2 mb-4">{[0, 1, 2].map((i) => <div key={i} className="skel h-36" />)}</div><div className="skel h-24" /></div>;
}
