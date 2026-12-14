import "./globals.css";
import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { PwaRegister } from "@/components/PwaRegister";

export const metadata: Metadata = {
  title: "Short Video Factory", description: "ショート動画の自動制作・投稿管理", manifest: "/manifest.webmanifest",
  appleWebApp: { capable: true, title: "SVF", statusBarStyle: "black-translucent" }, icons: { icon: [{ url: "/favicon.ico", sizes: "any" }, { url: "/icons/icon-192.png", type: "image/png" }], apple: "/icons/apple-touch-icon.png" },
};
export const viewport: Viewport = { themeColor: "#0b0f1a", width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function Root({ children }: { children: ReactNode }) {
  return <html lang="ja"><body className="min-h-screen antialiased">{children}<PwaRegister /></body></html>;
}
