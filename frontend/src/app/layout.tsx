import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { Suspense } from "react";
import "./globals.css";
import { TopNavBar } from "@/components/TopNavBar";
import { ServerWakeupBanner } from "@/components/ServerWakeupBanner";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "Vidyapeethh — MAKAUT B.Tech PYQ & Syllabus Prep",
  description:
    "AI-powered university exam preparation platform for MAKAUT B.Tech students: previous-year question papers, syllabus-topic organization, and verified exam insights.",
};

function TopNavBarFallback() {
  return (
    <header className="bg-surface-container-lowest sticky top-0 z-30 border-b border-outline-variant">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex justify-between items-center w-full">
        <span className="text-headline-sm font-semibold text-primary">
          Vidyapeethh
        </span>
      </div>
    </header>
  );
}

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} h-full antialiased`}>
      <body className="min-h-screen flex flex-col bg-background text-on-background selection:bg-primary-fixed selection:text-on-primary-fixed">
        <Suspense fallback={<TopNavBarFallback />}>
          <TopNavBar />
        </Suspense>
        <ServerWakeupBanner />
        {children}
      </body>
    </html>
  );
}
