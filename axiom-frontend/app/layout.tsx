import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Manrope } from "next/font/google";
import "./globals.css";
import "@/styles/bridge.css";
import "@/styles/components.css";
import "@/styles/home.css";
import "@/styles/trajectory.css";
import "@/styles/practice.css";
import "@/styles/result.css";
import "@/styles/access.css";
import "@/styles/flow.css";
import { AuthProvider } from "@/lib/auth";
import { THEME_INIT } from "@/lib/themeInit";
import { PageViewTracker } from "@/components/PageViewTracker";

const inter = Inter({ subsets: ["latin", "cyrillic"], variable: "--font-inter", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin", "cyrillic"], variable: "--font-mono", display: "swap" });
const manrope = Manrope({ subsets: ["latin", "cyrillic"], variable: "--font-manrope", display: "swap" });

export const metadata: Metadata = {
  title: "AXIOM · подготовка к ОГЭ по математике",
  description: "Подготовка к ОГЭ по математике: план на неделю, занятия по 20 минут, разбор ошибок и прогноз баллов",
  // В поиск попадают только страницы из PUBLIC_PAGES (lib/site.ts), остальные личные или служебные
  robots: { index: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" className={`${inter.variable} ${mono.variable} ${manrope.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
      </head>
      <body className="font-sans antialiased">
        <AuthProvider>
          <PageViewTracker />
          {children}
        </AuthProvider>
      </body>
    </html>
  );
}
