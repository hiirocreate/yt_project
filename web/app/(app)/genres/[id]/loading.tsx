export default function Loading() {
  return <div aria-busy="true" aria-label="読み込み中"><div className="skel h-7 w-40 mb-4" /><div className="grid sm:grid-cols-2 gap-3">{[0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="skel h-16" />)}</div><div className="skel h-12 w-32 mt-4" /></div>;
}
