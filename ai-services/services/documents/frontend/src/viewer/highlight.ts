// Find, in the converted HTML of a document, the blocks of a fragment: from the anchor of its
// section, the blocks whose text is in the fragment, compared by their letters and digits only
// (the fragment is Markdown, the blocks are its HTML).

export const normal = (text: string) =>
  text.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

export function findBlocks(container: HTMLElement, anchor: string, fragment: string): HTMLElement[] {
  const target = normal(fragment);
  const start = (anchor && container.querySelector<HTMLElement>(`[id="${CSS.escape(anchor)}"]`)) || (container.firstElementChild as HTMLElement | null);
  const blocks: HTMLElement[] = [];
  for (let el = start; el; el = el.nextElementSibling as HTMLElement | null) {
    if (el !== start && /^H[1-6]$/.test(el.tagName) && blocks.length) break;
    const text = normal(el.textContent || "");
    if (text.length > 3 && (target.includes(text) || text.includes(target.slice(0, 80)))) blocks.push(el);
  }
  return blocks;
}
