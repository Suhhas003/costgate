import type { Metadata } from "next";
import { Suspense } from "react";
import View from "./view";

export const metadata: Metadata = { title: "Scan report" };

export default function Page() {
  return (
    <Suspense fallback={<p className="muted">Loading the report…</p>}>
      <View />
    </Suspense>
  );
}
