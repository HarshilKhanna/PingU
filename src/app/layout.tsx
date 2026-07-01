import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Toaster } from "sonner";
import "./globals.css";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "PingU | Uptime Monitoring",
  description: "Distributed uptime & API monitoring SaaS platform",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`dark ${inter.variable} font-sans h-full overflow-hidden antialiased`}
    >
      <body className="h-full flex flex-col bg-background text-foreground overflow-hidden">
        <TooltipProvider>{children}</TooltipProvider>
        <Toaster theme="dark" richColors position="top-right" />
      </body>
    </html>
  );
}
