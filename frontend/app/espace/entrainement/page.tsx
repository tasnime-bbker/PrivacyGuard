import type { Metadata } from "next";
import { Entrainement } from "../../../components/espace/pages/Entrainement";

export const metadata: Metadata = { title: "Entraînement anti-arnaque | PrivacyGuard" };

export default function Page() {
  return <Entrainement />;
}
