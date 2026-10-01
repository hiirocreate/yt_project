/** ジャンル固有の保存項目（仕様129-132）。ネタ元登録時に入力し、Topic.meta として台本・出典へ引き継ぐ。 */
export const GENRE_META: Record<string, [string, string][]> = {
  scp: [["scp_number", "SCP番号"], ["author", "作者"]],
  backrooms: [["level", "Level"], ["entity", "Entity"], ["author", "作者"]],
  "urban-legend": [["origin", "発祥"], ["region", "地域"], ["era", "年代"], ["related", "関連資料"]],
  "scary-thread": [["board", "掲示板"], ["thread_url", "スレURL"], ["posted_at", "投稿日"], ["poster", "投稿者"], ["res_no", "レス番号"]],
};
