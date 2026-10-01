import { randomUUID } from "node:crypto";
import type { Row, TableName } from "./schema";
import { matches, type Db, type Where } from "./types";

export class MemoryDb implements Db {
  private t = new Map<string, Row[]>();
  private rows(n: string) { if (!this.t.has(n)) this.t.set(n, []); return this.t.get(n)!; }
  async insert(table: TableName, data: Record<string, unknown>) { const r = { id: randomUUID(), created_at: new Date().toISOString(), ...data } as Row; this.rows(table).push(r); return { ...r }; }
  async get(table: TableName, id: string) { const r = this.rows(table).find((x) => x.id === id); return r ? { ...r } : null; }
  async list(table: TableName, w: Where = {}) { return this.rows(table).filter((r) => matches(r, w)).map((r) => ({ ...r })); }
  async update(table: TableName, id: string, patch: Record<string, unknown>) {
    const r = this.rows(table).find((x) => x.id === id); if (!r) throw new Error(`not found: ${table}/${id}`);
    Object.assign(r, patch); return { ...r };
  }
  async softDelete(table: TableName, id: string) { await this.update(table, id, { deleted_at: new Date().toISOString() }); }
}
