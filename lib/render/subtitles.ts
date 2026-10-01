export type Seg = { start: number; end: number; text: string };
export type SubStyle = "clinical" | "eerie" | "documentary" | "bbs" | "plain";

/** 短く読みやすい行へ分割（句読点優先、最大maxChars）。 */
export function splitLines(text: string, maxChars = 16): string[] {
  const out: string[] = [];
  for (const sentence of text.split(/(?<=[。！？!?\n])/)) {
    let cur = "";
    for (const part of sentence.split(/(?<=[、,])/)) {
      if ((cur + part).length > maxChars && cur) { out.push(cur); cur = ""; }
      cur += part;
      while (cur.length > maxChars) { out.push(cur.slice(0, maxChars)); cur = cur.slice(maxChars); }
    }
    if (cur.trim()) out.push(cur);
  }
  return out.map((s) => s.trim()).filter(Boolean);
}

/** Whisperのタイミングが無い場合、文字数比でシーン内に配分（フォールバック）。 */
export function allocate(lines: string[], start: number, end: number): Seg[] {
  const total = lines.reduce((n, l) => n + l.length, 0) || 1;
  let t = start;
  return lines.map((text) => { const d = ((end - start) * text.length) / total; const s = { start: t, end: t + d, text }; t += d; return s; });
}

const STYLES: Record<SubStyle, { font: string; size: number; primary: string; outline: number; bold: number; border: number }> = {
  clinical: { font: "Noto Sans CJK JP", size: 64, primary: "&H00FFFFFF", outline: 3, bold: 0, border: 1 },
  eerie: { font: "Noto Serif CJK JP", size: 70, primary: "&H00C8C8FF", outline: 4, bold: 1, border: 1 },
  documentary: { font: "Noto Sans CJK JP", size: 62, primary: "&H00FFFFFF", outline: 2, bold: 1, border: 1 },
  bbs: { font: "Noto Sans CJK JP", size: 58, primary: "&H00000000", outline: 0, bold: 0, border: 3 }, // 掲示板風: 白背景ボックス
  plain: { font: "Noto Sans CJK JP", size: 64, primary: "&H00FFFFFF", outline: 3, bold: 0, border: 1 },
};
const ts = (s: number) => { const cs = Math.round(s * 100); const h = Math.floor(cs / 360000), m = Math.floor((cs % 360000) / 6000), sec = Math.floor((cs % 6000) / 100); return `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}.${String(cs % 100).padStart(2, "0")}`; };

/** ASS生成。画面端を避けるため MarginV/MarginL/R を大きめに（安全領域）。 */
export function toAss(segs: Seg[], style: SubStyle, w = 1080, h = 1920): string {
  const st = STYLES[style];
  const head = `[Script Info]\nScriptType: v4.00+\nPlayResX: ${w}\nPlayResY: ${h}\n\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\nStyle: Default,${st.font},${st.size},${st.primary},&H000000FF,&H00000000,&H80FFFFFF,${st.bold},0,0,0,100,100,0,0,${st.border},${st.outline},0,2,90,90,${Math.round(h * 0.18)},1\n\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n`;
  return head + segs.map((s) => `Dialogue: 0,${ts(s.start)},${ts(s.end)},Default,,0,0,0,,${s.text.replace(/\n/g, "\\N")}`).join("\n") + "\n";
}
