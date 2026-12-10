"use client";

import { AppShell } from "@/components/AppShell";
import { ToolDirectory } from "@/components/ToolDirectory";
import { useI18n } from "@/lib/i18n";

export default function ToolsDirectoryPage() {
  const { tr } = useI18n();
  return (
    <AppShell>
      <main className="directory-page">
        <header className="pg-page-heading">
          <h1>{tr("Les outils PrivacyGuard", "The PrivacyGuard toolkit")}</h1>
        </header>
        <ToolDirectory expanded />
      </main>
    </AppShell>
  );
}
