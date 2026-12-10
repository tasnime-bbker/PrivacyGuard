"use client";

import React from "react";
import { AppShell } from "@/components/AppShell";

export function CWorkspaceShell({ children }: { children: React.ReactNode }) {
  return (
    <AppShell requireAuth>
      <main className="tool-page space-y-6">{children}</main>
    </AppShell>
  );
}
