// Polices du tableau en liège, livrées avec le code (`next/font/local`) : la construction
// n'a pas besoin du réseau. Les polices de secours prennent le relais si un fichier manque.
import localFont from "next/font/local";

export const manuscrite = localFont({
  src: "./polices/caveat-latin.woff2",
  weight: "400 700",
  display: "swap",
  variable: "--police-manuscrite",
  fallback: ["Segoe Print", "Bradley Hand", "Comic Sans MS", "cursive"],
});

export const machine = localFont({
  src: "./polices/special-elite-latin.woff2",
  weight: "400",
  display: "swap",
  variable: "--police-machine",
  fallback: ["Courier New", "Courier", "monospace"],
});
