export default function Loading() {
  return <div aria-busy="true" aria-label="読み込み中"><div className="skel h-7 w-40 mb-4" /><div className="skel h-28 mb-4" /><div className="grid grid-cols-2 sm:grid-cols-3 gap-2">{[0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="skel h-32" />)}</div></div>;
}
