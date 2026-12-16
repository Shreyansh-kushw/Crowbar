import type { Metadata } from "next";
import { QueryProvider } from "@/components/AppShell";
import "./globals.css";

export const metadata: Metadata = {
  title: "Crowbar — Legacy Python Modernization Control Plane",
  description:
    "Self-hosted dashboard for safe, doc-grounded Python repository audits and verified upgrades.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <QueryProvider>{children}</QueryProvider>
      </body>
    </html>
  );
}
