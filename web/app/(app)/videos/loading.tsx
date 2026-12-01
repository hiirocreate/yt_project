export default function Loading() {
  return <div aria-busy="true" aria-label="読み込み中"><div className="skel h-7 w-32 mb-3" /><div className="flex gap-2 mb-3">{[0, 1, 2, 3].map((i) => <div key={i} className="skel h-9 w-20" />)}</div><div className="space-y-2">{[0, 1, 2, 3, 4].map((i) => <div key={i} className="skel h-24" />)}</div></div>;
}
