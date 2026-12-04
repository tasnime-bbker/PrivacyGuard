import type { Metadata } from "next";
import "./globals.css";
import { I18nProvider } from "@/lib/i18n";
import { AppShell } from "@/components/AppShell";
import { ToastProvider } from "@/components/ui";

export const metadata: Metadata = {
  title: "PrivacyGuard AI — Protection, Sensibilisation & Conformité",
  description:
    "Plateforme complète d'action juridique RGPD/INPDP, dossiers de preuves, analyse de formulaires sans collecte, tuteur adaptatif RAG, simulation éthique et triage de fraude.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="fr">
      <body>
        <I18nProvider>
          <ToastProvider>
            <AppShell>{children}</AppShell>
          </ToastProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
