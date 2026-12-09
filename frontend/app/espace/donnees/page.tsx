import type { Metadata } from "next";
import { Donnees } from "../../../components/espace/pages/Donnees";

export const metadata: Metadata = { title: "Mes données exposées | PrivacyGuard" };

export default function Page() {
  return <Donnees />;
}
