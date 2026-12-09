import type { ReactNode } from "react";
import { AppShell } from "../../components/AppShell";
import { NavigationEspace } from "../../components/espace/Navigation";
import styles from "../../components/espace/espace.module.css";

// Espace d'analyse : réservé aux comptes connectés (même règle que les pages de vérification),
// en français, avec son menu latéral.
export default function LayoutEspace({ children }: { children: ReactNode }) {
  return (
    <AppShell requireSignIn>
      <div className={styles.espace} lang="fr">
        <NavigationEspace />
        <main className={styles.contenu}>{children}</main>
      </div>
    </AppShell>
  );
}
