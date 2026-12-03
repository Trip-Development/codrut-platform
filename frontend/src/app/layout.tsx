import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { headers } from "next/headers";
import { THEME_PREPAINT_SCRIPT } from "@/lib/theme-prepaint";
import "./globals.css";

export const dynamic = "force-dynamic";

// Geist 1.9.2 (Vercel), licența SIL OFL 1.1 în ./fonts/LICENSE-Geist.txt. Fișierul e în depozit:
// construirea nu mai descarcă nimic. Aceleași patru greutăți ca înainte, câte o față pe greutate.
const geist = localFont({
  src: [
    { path: "./fonts/Geist-Variable.woff2", weight: "400", style: "normal" },
    { path: "./fonts/Geist-Variable.woff2", weight: "500", style: "normal" },
    { path: "./fonts/Geist-Variable.woff2", weight: "600", style: "normal" },
    { path: "./fonts/Geist-Variable.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-geist",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Cody Platform",
  description: "Platformă pentru assessment, coaching și management de rollout Cody.",
  applicationName: "Cody",
  icons: {
    icon: [
      { url: "/icons/favicon-32.png", type: "image/png", sizes: "32x32" },
      { url: "/icons/favicon-16.png", type: "image/png", sizes: "16x16" },
    ],
    apple: "/icons/apple-touch-icon.png",
  },
  appleWebApp: {
    capable: true,
    title: "Cody",
    statusBarStyle: "default",
  },
};

export const viewport: Viewport = {
  themeColor: "#8A1530",
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;

  return (
    <html lang="ro" data-scroll-behavior="smooth" suppressHydrationWarning>
      <body className={geist.variable}>
        <script
          id="codrut-theme-prepaint"
          nonce={nonce}
          suppressHydrationWarning
          dangerouslySetInnerHTML={{
            __html: THEME_PREPAINT_SCRIPT,
          }}
        />
        <div className="app-min-height bg-background text-foreground selection:bg-burgundy selection:text-white">
          {children}
        </div>
      </body>
    </html>
  );
}
