import type { Metadata } from "next";
import { Escroc } from "../../../components/espace/pages/Escroc";

export const metadata: Metadata = { title: "Ce qu'un escroc sait de vous | PrivacyGuard" };

export default function Page() {
  return <Escroc />;
}
