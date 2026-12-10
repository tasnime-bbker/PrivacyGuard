import type { ReactNode } from "react";
import { AppShell } from "../../components/AppShell";
import { BandeauFournisseur } from "../../components/espace/BandeauFournisseur";
import { NavigationEspace } from "../../components/espace/Navigation";
import styles from "../../components/espace/espace.module.css";

// Espace d'analyse : réservé aux comptes connectés (même règle que les pages de vérification),
// en français, avec son menu latéral.
export default function LayoutEspace({ children }: { children: ReactNode }) {
  return (
    <AppShell requireAuth>
      <div className={styles.espace} lang="fr">
        <NavigationEspace />
        <main className={styles.contenu}><BandeauFournisseur />{children}</main>
      </div>
    </AppShell>
  );
}
