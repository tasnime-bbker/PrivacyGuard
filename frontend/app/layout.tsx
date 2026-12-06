import type { Metadata } from "next";
import "./globals.css";
import { I18nProvider } from "@/lib/i18n";
import { ToastProvider } from "@/components/ui";

export const metadata: Metadata = {
  title: "PrivacyGuard | Personal Security Toolkit",
  description: "Review your public exposure, inspect suspicious messages, protect your forms & privacy rights, and check passwords for known breaches.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <I18nProvider>
          <ToastProvider>{children}</ToastProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
