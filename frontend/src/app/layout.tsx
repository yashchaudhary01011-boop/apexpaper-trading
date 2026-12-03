import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ApexPaper | Live Market Paper Trading Terminal",
  description:
    "Professional paper trading simulator with live WebSocket market data, realistic execution, and portfolio analytics.",
  manifest: "/manifest.json",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-terminal-bg text-terminal-text antialiased">
        {children}
      </body>
    </html>
  );
}
