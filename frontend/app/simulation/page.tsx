import { redirect } from "next/navigation";

export default function SimulationRedirectPage() {
  redirect("/tutor?tab=training");
}
