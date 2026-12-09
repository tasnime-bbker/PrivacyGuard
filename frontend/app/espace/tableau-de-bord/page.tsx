import type { Metadata } from "next";
import { TableauDeBord } from "../../../components/espace/pages/TableauDeBord";

export const metadata: Metadata = { title: "Tableau de bord | PrivacyGuard" };

export default function Page() {
  return <TableauDeBord />;
}
