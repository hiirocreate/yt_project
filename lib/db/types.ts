import type { Row, TableName } from "./schema";
export type Where = Record<string, unknown>;
export interface Db {
  insert(table: TableName, data: Record<string, unknown>): Promise<Row>;
  get(table: TableName, id: string): Promise<Row | null>;
  list(table: TableName, where?: Where): Promise<Row[]>;
  update(table: TableName, id: string, patch: Record<string, unknown>): Promise<Row>;
  /** 物理削除はしない運用: deleted_at を持つ表は softDelete を使う。 */
  softDelete(table: TableName, id: string): Promise<void>;
}
export const matches = (r: Row, w: Where) => Object.entries(w).every(([k, v]) => r[k] === v);
