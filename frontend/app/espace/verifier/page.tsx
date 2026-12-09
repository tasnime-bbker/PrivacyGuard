import type { Metadata } from "next";
import { Verifier } from "../../../components/espace/pages/Verifier";

export const metadata: Metadata = { title: "Vérifier un message | PrivacyGuard" };

export default function Page() {
  return <Verifier />;
}
