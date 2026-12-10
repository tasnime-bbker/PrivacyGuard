import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import "./design.css";
import { ThemeProvider } from "@/lib/theme";
import { I18nProvider } from "@/lib/i18n";
import { ConfirmProvider, ToastProvider } from "@/components/ui";

const sans = localFont({ src: "./fonts/instrument-sans.woff2", variable: "--font-instrument-sans", weight: "400 700", display: "swap" });
const serif = localFont({
  src: [
    { path: "./fonts/instrument-serif.woff2", style: "normal", weight: "400" },
    { path: "./fonts/instrument-serif-italic.woff2", style: "italic", weight: "400" },
  ],
  variable: "--font-instrument-serif",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PrivacyGuard AI | Personal Security Studio",
  description: "Review your public exposure, inspect suspicious messages and forms, train against phishing, and exercise your GDPR/INPDP rights.",
  icons: {
    icon: [
      { url: "/icon.svg", type: "image/svg+xml" },
      { url: "/logo.svg", type: "image/svg+xml" },
    ],
    shortcut: "/icon.svg",
    apple: "/icon.svg",
  },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fr" className={sans.variable + " " + serif.variable} suppressHydrationWarning>
      <body>
        <ThemeProvider>
          <I18nProvider>
            <ToastProvider>
              <ConfirmProvider>{children}</ConfirmProvider>
            </ToastProvider>
          </I18nProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
