import type { Metadata, Viewport } from "next";
import { DM_Mono, Manrope, Poppins } from "next/font/google";
import { Shell } from "@/components/shell";
import { Provider } from "@/lib/store";
import "./globals.css";

const sans = Manrope({ subsets: ["latin"], variable: "--font-sans-face" });
const mono = DM_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-mono-face" });
const brand = Poppins({ subsets: ["latin"], weight: ["300", "700"], variable: "--font-brand-face" });

export const metadata: Metadata = {
  title: { default: "CostGate", template: "%s · CostGate" },
  description: "See what a change will cost before you merge it. Cloud and LLM costs, simulated in your browser.",
};
export const viewport: Viewport = { themeColor: "#10101b" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable} ${brand.variable}`}>
      <body>
        <Provider>
          <Shell>{children}</Shell>
        </Provider>
      </body>
    </html>
  );
}
