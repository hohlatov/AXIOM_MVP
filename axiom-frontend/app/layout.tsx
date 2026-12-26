import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/lib/auth";
import { THEME_INIT } from "@/lib/themeInit";
import { CONCEPT_INIT } from "@/lib/concept";
import { ConceptGate } from "@/components/ConceptGate";
import { PageViewTracker } from "@/components/PageViewTracker";

const inter = Inter({ subsets: ["latin", "cyrillic"], variable: "--font-inter", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin", "cyrillic"], variable: "--font-mono", display: "swap" });

export const metadata: Metadata = {
  title: "AXIOM · подготовка к ОГЭ по математике",
  description: "Подготовка к ОГЭ по математике: план на неделю, занятия по 5 минут, разбор ошибок и прогноз баллов",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" className={`${inter.variable} ${mono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT }} />
        {process.env.NEXT_PUBLIC_CONCEPT_PREVIEW === "1" && <script dangerouslySetInnerHTML={{ __html: CONCEPT_INIT }} />}
      </head>
      <body className="font-sans antialiased">
        <AuthProvider>
          <PageViewTracker />
          {children}
        </AuthProvider>
        <ConceptGate />
      </body>
    </html>
  );
}
