import { spawn } from "node:child_process";
import { readFile, mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { LLMProvider, VoiceProvider } from "./types";

/** ローカルLLM(Ollama)。無料・APIキー不要。 */
export const ollama = (host = "http://127.0.0.1:11434", model = "qwen2.5:7b"): LLMProvider => ({
  id: "ollama", isPaid: false,
  async complete(prompt, o) {
    const r = await fetch(`${host}/api/generate`, { method: "POST", body: JSON.stringify({ model, prompt, system: o?.system, stream: false, format: o?.json ? "json" : undefined }) });
    if (!r.ok) throw new Error(`ollama ${r.status}`);
    return ((await r.json()) as { response: string }).response;
  },
});

const run = (cmd: string, args: string[], stdin?: string) => new Promise<void>((res, rej) => {
  const p = spawn(cmd, args, { stdio: ["pipe", "ignore", "ignore"] });
  p.on("error", rej); p.on("close", (c) => (c === 0 ? res() : rej(new Error(`${cmd} exit ${c}`))));
  p.stdin.end(stdin ?? "");
});

/** ローカルTTS(Piper等のCLI)。モデルのライセンスは呼び出し側でDB登録・確認すること。 */
export const localTts = (bin: string, modelPath: string, license: VoiceProvider["license"]): VoiceProvider => ({
  id: "local-tts", isPaid: false, license,
  async synthesize(text, voice) {
    const dir = await mkdtemp(join(tmpdir(), "tts-")); const out = join(dir, "o.wav");
    try { await run(bin, ["--model", voice && voice !== "default" ? voice : modelPath, "--output_file", out], text); return { audio: new Uint8Array(await readFile(out)), mime: "audio/wav" }; }
    finally { await rm(dir, { recursive: true, force: true }); } // 一時ファイル自動削除
  },
});
