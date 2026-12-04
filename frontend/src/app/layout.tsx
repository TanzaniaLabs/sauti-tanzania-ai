import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sauti Tanzania AI — Conversational Kiswahili Voice Platform",
  description:
    "Production-ready Tanzanian Kiswahili conversational voice AI, livestream Q&A, AI interviews, and speech dataset platform.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
