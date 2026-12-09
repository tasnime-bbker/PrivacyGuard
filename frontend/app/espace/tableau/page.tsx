import type { Metadata } from "next";
import { TableauExposition } from "../../../components/espace/pages/TableauExposition";

export const metadata: Metadata = { title: "Tableau d'exposition | PrivacyGuard" };

export default function Page() {
  return <TableauExposition />;
}
