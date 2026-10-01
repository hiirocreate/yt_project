import { createSign, randomUUID } from "node:crypto";
import { SCHEMA, type Row, type TableName } from "./schema";
import { matches, type Db, type Where } from "./types";

type Col = { name: string; type: "s" | "n" | "b" | "j" };
export type SheetsConfig = { spreadsheetId: string; clientEmail: string; privateKey: string; cacheMs?: number; fetch?: typeof fetch };

const API = "https://sheets.googleapis.com/v4/spreadsheets";
const b64u = (b: Buffer | string) => Buffer.from(b).toString("base64url");
export const colLetter = (i: number) => { let s = ""; for (let n = i + 1; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + ((n - 1) % 26)) + s; return s; };

export const toCell = (v: unknown, c: Col): string | number | boolean => {
  if (v === undefined || v === null) return "";
  if (c.type === "j") return JSON.stringify(v);
  if (c.type === "b") return !!v;
  return v as string | number;
};
export const fromCell = (v: unknown, c: Col): unknown => {
  if (v === "" || v === undefined || v === null) return c.type === "b" ? false : null;
  if (c.type === "j") { try { return JSON.parse(String(v)); } catch { return null; } }
  if (c.type === "b") return v === true || String(v).toUpperCase() === "TRUE";
  if (c.type === "n") return Number(v);
  return String(v);
};

/** Google Sheets をDBとして使う。サービスアカウント(JWT)認証、読取りは短時間キャッシュ、書込みは直列化。 */
export class SheetsDb implements Db {
  private tok?: { v: string; exp: number };
  private cache = new Map<string, { at: number; rows: Row[] }>();
  private chain: Promise<unknown> = Promise.resolve();
  private f: typeof fetch;
  constructor(private c: SheetsConfig) { this.f = c.fetch ?? fetch; }

  private async token() {
    if (this.tok && this.tok.exp > Date.now() + 60_000) return this.tok.v;
    const now = Math.floor(Date.now() / 1000);
    const head = b64u(JSON.stringify({ alg: "RS256", typ: "JWT" }));
    const claim = b64u(JSON.stringify({ iss: this.c.clientEmail, scope: "https://www.googleapis.com/auth/spreadsheets", aud: "https://oauth2.googleapis.com/token", iat: now, exp: now + 3600 }));
    const sig = createSign("RSA-SHA256").update(`${head}.${claim}`).sign(this.c.privateKey.replace(/\\n/g, "\n")).toString("base64url");
    const r = await this.f("https://oauth2.googleapis.com/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion: `${head}.${claim}.${sig}` }) });
    if (!r.ok) throw new Error(`sheets auth failed (${r.status})`);
    const j = (await r.json()) as { access_token: string; expires_in: number };
    this.tok = { v: j.access_token, exp: Date.now() + j.expires_in * 1000 };
    return this.tok.v;
  }
  private async api(path: string, init: RequestInit = {}) {
    for (let a = 0; ; a++) {
      const r = await this.f(`${API}/${this.c.spreadsheetId}${path}`, { ...init, headers: { Authorization: `Bearer ${await this.token()}`, "Content-Type": "application/json", ...init.headers } });
      if (r.status === 429 && a < 4) { await new Promise((s) => setTimeout(s, 2 ** a * 1000)); continue; } // 読取り/書込み毎分上限
      if (!r.ok) throw new Error(`sheets api ${r.status}`);
      return r.json() as Promise<Record<string, any>>;
    }
  }
  private serial<T>(fn: () => Promise<T>): Promise<T> { const p = this.chain.then(fn, fn); this.chain = p.catch(() => {}); return p; }

  /** タブとヘッダー行を作成（初回セットアップ）。既存タブは変更しない。 */
  async setup() {
    const meta = await this.api("?fields=sheets.properties.title");
    const have = new Set((meta.sheets ?? []).map((s: any) => s.properties.title));
    const missing = (Object.keys(SCHEMA) as TableName[]).filter((t) => !have.has(t));
    if (missing.length) await this.api(":batchUpdate", { method: "POST", body: JSON.stringify({ requests: missing.map((title) => ({ addSheet: { properties: { title, gridProperties: { frozenRowCount: 1 } } } })) }) });
    for (const t of missing) await this.api(`/values/${t}!A1:${colLetter(SCHEMA[t].length - 1)}1?valueInputOption=RAW`, { method: "PUT", body: JSON.stringify({ values: [SCHEMA[t].map((c) => c.name)] }) });
    return missing;
  }

  private async load(table: TableName, fresh = false): Promise<Row[]> {
    const hit = this.cache.get(table);
    if (!fresh && hit && Date.now() - hit.at < (this.c.cacheMs ?? 5000)) return hit.rows;
    const cols: readonly Col[] = SCHEMA[table];
    const j = await this.api(`/values/${table}!A:${colLetter(cols.length - 1)}?valueRenderOption=UNFORMATTED_VALUE`);
    const [head = [], ...body] = (j.values ?? []) as unknown[][];
    const idx = new Map(head.map((h, i) => [String(h), i]));
    const rows = body.map((r, i) => ({ ...Object.fromEntries(cols.map((c) => [c.name, fromCell(r[idx.get(c.name) ?? -1], c)])), _row: i + 2 })) as unknown as Row[];
    this.cache.set(table, { at: Date.now(), rows });
    return rows;
  }
  private strip = (r: Row) => { const { _row, ...rest } = r as Row & { _row?: number }; return rest as Row; };
  private toRow(table: TableName, r: Record<string, unknown>) { return SCHEMA[table].map((c) => toCell(r[c.name], c)); }

  async insert(table: TableName, data: Record<string, unknown>) {
    const r = { id: randomUUID(), created_at: new Date().toISOString(), ...data } as Row;
    return this.serial(async () => {
      await this.api(`/values/${table}!A1:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS`, { method: "POST", body: JSON.stringify({ values: [this.toRow(table, r)] }) });
      this.cache.delete(table); return r;
    });
  }
  async get(table: TableName, id: string) { const r = (await this.load(table)).find((x) => x.id === id); return r ? this.strip(r) : null; }
  async list(table: TableName, w: Where = {}) { return (await this.load(table)).filter((r) => matches(r, w)).map(this.strip); }
  async update(table: TableName, id: string, patch: Record<string, unknown>) {
    return this.serial(async () => {
      const cur = (await this.load(table, true)).find((x) => x.id === id) as (Row & { _row: number }) | undefined; // 書込み直前は必ず最新を読む
      if (!cur) throw new Error(`not found: ${table}/${id}`);
      const next = { ...this.strip(cur), ...patch } as Row;
      await this.api(`/values/${table}!A${cur._row}:${colLetter(SCHEMA[table].length - 1)}${cur._row}?valueInputOption=RAW`, { method: "PUT", body: JSON.stringify({ values: [this.toRow(table, next)] }) });
      this.cache.delete(table); return next;
    });
  }
  async softDelete(table: TableName, id: string) { await this.update(table, id, { deleted_at: new Date().toISOString() }); }
}
