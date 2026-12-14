/** 絵文字の代わりに使う線アイコン(SVG)とロゴ。色は文字色(currentColor)に従う。 */
const P: Record<string, string> = {
  plus: "M12 5v14M5 12h14",
  upload: "M12 15V4m0 0L8 8m4-4 4 4M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3",
  home: "M4 11 12 4l8 7M6 10v9h12v-9",
  film: "M4 5h16v14H4zM8 5v14M16 5v14M4 9.5h4M4 14.5h4M16 9.5h4M16 14.5h4",
  chart: "M5 20V10M12 20V4M19 20v-7",
  trend: "M4 17l5-5 4 4 7-7M15 9h5v5",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.5 20a7.5 7.5 0 0 1 15 0",
  folder: "M3.5 7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z",
  music: "M9 18V6l10-2v12M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM19 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z",
  wallet: "M4 7h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a1 1 0 0 1-1-1zM4 7l11-3v3M16 13h.01",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19 12a7 7 0 0 0-.1-1.2l2-1.6-2-3.4-2.4 1a7 7 0 0 0-2-1.2L14 3h-4l-.5 2.6a7 7 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.6a7 7 0 0 0 0 2.4l-2 1.6 2 3.4 2.4-1a7 7 0 0 0 2 1.2L10 21h4l.5-2.6a7 7 0 0 0 2-1.2l2.4 1 2-3.4-2-1.6c.07-.4.1-.8.1-1.2z",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  check: "M5 12.5 10 17l9-10",
  x: "M6 6l12 12M18 6 6 18",
  warn: "M12 4 2.5 20h19zM12 10v4M12 17h.01",
  stop: "M7 7h10v10H7z",
  edit: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4",
  clapper: "M4 9h16v10H4zM4 9l2-4 14 0-2 4M9 5l-2 4M14 5l-2 4",
  redo: "M20 12a8 8 0 1 1-2.3-5.7M20 4v5h-5",
  plug: "M9 3v5M15 3v5M7 8h10v3a5 5 0 0 1-10 0zM12 16v5",
  note: "M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h5",
  like: "M7 10v10H4V10zM7 10l4-7a2 2 0 0 1 2.5 2.3L13 9h5.5a2 2 0 0 1 2 2.4l-1.4 6.6a2 2 0 0 1-2 1.6H7",
  comment: "M4 5h16v11H9l-5 4z",
  star: "M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.8l-5.2 2.8 1-5.8-4.3-4.1 5.9-.9z",
  external: "M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5",
  reply: "M5 5v6a4 4 0 0 0 4 4h10M15 11l4 4-4 4",
  square: "M5 5h14v14H5z",
  checksq: "M5 5h14v14H5zM8.5 12l2.5 2.5 4.5-5",
  save: "M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6",
};
export type IconName = keyof typeof P;
export function Icon({ name, className = "w-4 h-4", label }: { name: string; className?: string; label?: string }) {
  return <svg viewBox="0 0 24 24" className={`inline-block shrink-0 ${className}`} fill={name === "star" ? "currentColor" : "none"} stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}><path d={P[name] ?? P.square} /></svg>;
}
export function Logo({ className = "w-7 h-7" }: { className?: string }) {
  // eslint-disable-next-line @next/next/no-img-element
  return <img src="/icons/logo.png" alt="" aria-hidden className={`inline-block shrink-0 ${className}`} />;
}
