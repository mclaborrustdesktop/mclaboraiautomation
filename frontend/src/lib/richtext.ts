/** Text of an Access rich-text memo (the Invoice Note / Customer Note boxes): Access stores them as light HTML, so a typed
 *  space can arrive as "&nbsp;" and line breaks as <br> / <div>. Show what Access shows: plain text with real spaces and lines. */
export function richToText(value: string | null | undefined): string {
  if (!value) return "";
  const named: Record<string, string> = { nbsp: " ", amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };
  return value
    .replace(/<\s*br\s*\/?>/gi, "\n")
    .replace(/<\/\s*(div|p)\s*>/gi, "\n")
    .replace(/<[^>]+>/g, "")
    .replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e: string) => {
      if (e[0] === "#") {
        const n = e[1].toLowerCase() === "x" ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
        return Number.isFinite(n) && n > 0 && n < 0x110000 ? (n === 160 ? " " : String.fromCodePoint(n)) : m;
      }
      return named[e.toLowerCase()] ?? m;
    })
    .replace(/\n+$/, "");
}
