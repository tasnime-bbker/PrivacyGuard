import type { Metadata } from "next";
import { Risque } from "../../../components/espace/pages/Risque";

export const metadata: Metadata = { title: "Mon risque | PrivacyGuard" };

export default function Page() {
  return <Risque />;
}
