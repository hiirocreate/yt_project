import { SheetsDb } from "../lib/db/sheets";
const { SHEETS_ID, SHEETS_CLIENT_EMAIL, SHEETS_PRIVATE_KEY } = process.env;
if (!SHEETS_ID || !SHEETS_CLIENT_EMAIL || !SHEETS_PRIVATE_KEY) { console.error("SHEETS_ID / SHEETS_CLIENT_EMAIL / SHEETS_PRIVATE_KEY を設定してください"); process.exit(1); }
new SheetsDb({ spreadsheetId: SHEETS_ID, clientEmail: SHEETS_CLIENT_EMAIL, privateKey: SHEETS_PRIVATE_KEY }).setup().then((m) => console.log("created tabs:", m.join(", ") || "(none)"));
