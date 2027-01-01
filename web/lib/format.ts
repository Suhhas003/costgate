type Num = number | string;

export const usd = (v: Num, digits = 2) => {
  const n = Number(v);
  const text = Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return (n < 0 && Number(text.replaceAll(",", "")) ? "-$" : "$") + text;
};
export const signed = (v: Num) => (Number(v) > 0 ? "+" : "") + usd(v);
export const pct = (v: Num | null) => (v === null ? "new" : `${Number(v) < 0 ? "-" : "+"}${Math.abs(Number(v)).toFixed(1)}%`);
export const num = (v: Num) => Number(v).toLocaleString("en-US");
export const ago = (days: number) => (days === 0 ? "Today" : days === 1 ? "Yesterday" : `${days} days ago`);
export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
