import type { MetadataRoute } from "next";
// Androidで「ホーム画面に追加/インストール」できるWeb App Manifest（standalone表示）
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Short Video Factory", short_name: "SVF", description: "ショート動画の自動制作・投稿管理", lang: "ja", start_url: "/", scope: "/", display: "standalone", orientation: "portrait",
    background_color: "#0b0f1a", theme_color: "#0b0f1a", categories: ["productivity", "utilities"],
    icons: [{ src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" }, { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" }, { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" }],
    shortcuts: [{ name: "動画を作る", url: "/create", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] }, { name: "投稿待ち", url: "/publish", icons: [{ src: "/icons/icon-192.png", sizes: "192x192" }] }],
  };
}
