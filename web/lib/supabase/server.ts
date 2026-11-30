import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

/** ログインユーザーのセッションで動くクライアント。RLSにより管理者のみデータにアクセスできる。 */
export async function supabaseServer() {
  const store = await cookies();
  return createServerClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!, {
    cookies: {
      getAll: () => store.getAll(),
      setAll: (list) => { try { list.forEach(({ name, value, options }) => store.set(name, value, options)); } catch { /* Server Component からは書き込めない */ } },
    },
  });
}
