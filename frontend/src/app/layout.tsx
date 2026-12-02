import type { Metadata, Viewport } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "@fontsource-variable/archivo/wdth.css";
import "maplibre-gl/dist/maplibre-gl.css";
import { Logo } from "@/shared/ui/Logo";
import "./globals.css";

export const metadata: Metadata = {
  title: "TAYERS – Tahliye Yolu Erişilebilirlik ve Risk Sistemi",
  description:
    "Türkiye'deki köy ve mahallelerin bir afette kaç bağımsız yolla dış dünyaya bağlı olduğunu ve orman yangını anındaki tahliye riskini gösterir.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#13201c" },
  ],
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <html lang="tr">
      <body>
        <header className="site-header">
          <Link href="/" className="site-brand" aria-label="TAYERS ana sayfa">
            <Logo />
          </Link>
          <nav aria-label="Ana menü" className="site-nav">
            <Link href="/">Türkiye haritası</Link>
            <Link href="/#iller">İller</Link>
          </nav>
        </header>
        {children}
        <footer className="site-footer">
          <p>
            Sonuçlar afet öncesi planlama için yapılmış tahminlerdir. Afet anında AFAD ve
            112&apos;nin talimatlarına uyun.
          </p>
          <Link href="/lisanslar">Veri lisansları</Link>
        </footer>
      </body>
    </html>
  );
}
