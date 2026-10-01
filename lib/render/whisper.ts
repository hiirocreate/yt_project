import type { Seg } from "./subtitles";
/** whisper.cpp 実行引数（ローカル・無料）。出力は -oj のJSON。 */
export const whisperArgs = (model: string, wav: string, outPrefix: string) => ["-m", model, "-f", wav, "-l", "ja", "-oj", "-of", outPrefix];

/** whisper.cpp JSON(transcription[].offsets ms)をSegへ。 */
export function parseWhisper(json: { transcription?: { offsets: { from: number; to: number }; text: string }[] }): Seg[] {
  return (json.transcription ?? []).map((t) => ({ start: t.offsets.from / 1000, end: t.offsets.to / 1000, text: t.text.trim() })).filter((s) => s.text);
}
