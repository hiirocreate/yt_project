import { createClient } from "@supabase/supabase-js";
/** サービスロール(RLSを回避)。サーバー専用・署名付きURLなど限定用途のみ。絶対にブラウザへ渡さない。 */
export const supabaseAdmin = () => createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, { auth: { persistSession: false } });
