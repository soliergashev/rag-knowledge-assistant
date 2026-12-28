/**
 * Markdown plugin that turns source markers such as [2] or [1, 3] into links
 * to #cite-2. It works on parsed text, so markers inside code stay as written.
 */
interface Node {
  type: string;
  value?: string;
  url?: string;
  children?: Node[];
}

const MARKER = /\[(\d+(?:\s*,\s*\d+)*)\]/g;
export const CITE = '#cite-';

function split(text: string): Node[] {
  const nodes: Node[] = [];
  let end = 0;
  for (const match of text.matchAll(MARKER)) {
    // The space before a marker is dropped; the badge has its own margin.
    const before = text.slice(end, match.index).replace(/[ \t]+$/, '');
    if (before) nodes.push({ type: 'text', value: before });
    for (const number of match[1].split(','))
      nodes.push({
        type: 'link',
        url: CITE + number.trim(),
        children: [{ type: 'text', value: number.trim() }],
      });
    end = match.index + match[0].length;
  }
  if (end < text.length) nodes.push({ type: 'text', value: text.slice(end) });
  return nodes;
}

function walk(node: Node): void {
  if (!node.children || node.type === 'link') return;
  node.children = node.children.flatMap((child) => {
    if (child.type === 'text' && child.value) return split(child.value);
    walk(child);
    return child;
  });
}

export function citationLinks() {
  return walk;
}
