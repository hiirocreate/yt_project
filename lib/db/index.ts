import { SheetsDb } from "./sheets";
import { MemoryDb } from "./memory";
import type { Db } from "./types";

let db: Db | undefined;
/** SHEETS_* 未設定ならメモリDB（ローカル確認用。再起動で消える）。 */
export function getDb(): Db {
  if (db) return db;
  const { SHEETS_ID, SHEETS_CLIENT_EMAIL, SHEETS_PRIVATE_KEY } = process.env;
  db = SHEETS_ID && SHEETS_CLIENT_EMAIL && SHEETS_PRIVATE_KEY ? new SheetsDb({ spreadsheetId: SHEETS_ID, clientEmail: SHEETS_CLIENT_EMAIL, privateKey: SHEETS_PRIVATE_KEY }) : new MemoryDb();
  return db;
}
