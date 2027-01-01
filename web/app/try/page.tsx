import type { Metadata } from "next";
import View from "./view";

export const metadata: Metadata = { title: "Try it yourself" };

export default function Page() {
  return <View />;
}
