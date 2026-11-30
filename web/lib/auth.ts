import { supabaseServer } from "./supabase/server";

/** 管理者本人か検証(API用)。users.role='admin' のみ許可。 */
export async function requireAdmin() {
  const sb = await supabaseServer(); const { data: { user } } = await sb.auth.getUser();
  if (!user) return null;
  const { data } = await sb.from("users").select("role").eq("id", user.id).maybeSingle();
  return data?.role === "admin" ? { sb, user } : null;
}
export const deny = () => Response.json({ error: "unauthorized" }, { status: 401 });
