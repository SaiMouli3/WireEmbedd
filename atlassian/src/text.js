// Plain text out of Jira's Atlassian Document Format and Confluence's storage format, one requirement per line,
// so the WireEmbedd server can parse requirements from either. Pure functions: tested in test/text.test.js.

const BLOCK = new Set(['paragraph', 'heading', 'listItem', 'tableRow', 'blockquote', 'codeBlock', 'panel', 'rule', 'mediaSingle']);

export function adfToText(node) {
  if (!node) return '';
  if (typeof node === 'string') return node;
  const out = [];
  const walk = (n, prefix, inCell = false) => {
    if (!n || typeof n !== 'object') return;
    if (n.type === 'text') { out.push(n.text || ''); return; }
    if (n.type === 'hardBreak') { out.push('\n'); return; }
    if (n.type === 'mention' || n.type === 'emoji' || n.type === 'status') { out.push(n.attrs?.text || ''); return; }
    if (n.type === 'listItem') out.push(prefix);
    const kids = n.content || [];
    const cell = inCell || n.type === 'tableCell' || n.type === 'tableHeader';
    kids.forEach((k, i) => {
      walk(k, n.type === 'orderedList' ? `${i + 1}. ` : '- ', cell);
      if (n.type === 'tableRow' && i < kids.length - 1) out.push(' ');
    });
    if (BLOCK.has(n.type) && !(inCell && n.type !== 'tableRow')) out.push('\n');
    else if (inCell && n.type === 'paragraph') out.push(' ');
  };
  walk(node, '- ');
  // one requirement per line: blank lines (a paragraph inside a list item) carry nothing
  return out.join('').replace(/[ \t]+/g, ' ').replace(/ ?\n ?/g, '\n').replace(/\n{2,}/g, '\n').trim();
}

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', le: '≤', ge: '≥', times: '×', mdash: '—', ndash: '–' };

export function storageToText(html) {
  return String(html || '')
    // a table cell's paragraphs stay on its row's line
    .replace(/<t([dh])([^>]*)>([\s\S]*?)<\/t\1>/gi, (_, t, a, inner) => `<t${t}${a}>${inner.replace(/<\/?(?:p|br)\b[^>]*>/gi, ' ')}</t${t}>`)
    .replace(/<ac:structured-macro[^>]*ac:name="(?:toc|children|jira)"[\s\S]*?<\/ac:structured-macro>/g, '')
    .replace(/<li[^>]*>/gi, '\n- ')
    .replace(/<\/(?:p|h[1-6]|li|tr|div|blockquote|pre)>|<br\s*\/?>/gi, '\n')
    .replace(/<\/t[dh]>/gi, ' ')
    .replace(/<[^>]+>/g, '')
    .replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(Number(d)))
    .replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/&([a-z]+);/gi, (m, e) => ENTITIES[e.toLowerCase()] ?? m)
    .replace(/[ \t]+/g, ' ')
    .replace(/ *\n */g, '\n')
    .replace(/\n{2,}/g, '\n')
    .trim();
}

// A Confluence page id from what a person pastes: the id itself, or a page URL (/pages/123/Title, ?pageId=123).
export function pageIdFrom(ref) {
  const s = String(ref || '').trim();
  if (/^\d{1,20}$/.test(s)) return s;
  const m = s.match(/\/pages\/(?:edit-v2\/)?(\d{1,20})(?:[/?#]|$)/) || s.match(/[?&]pageId=(\d{1,20})/);
  return m ? m[1] : null;
}

// A short ADF document for a Jira comment: a first line, then bullets.
export function adfComment(first, bullets = [], link) {
  const content = [{ type: 'paragraph', content: [{ type: 'text', text: first }] }];
  if (bullets.length) {
    content.push({
      type: 'bulletList',
      content: bullets.map((b) => ({ type: 'listItem', content: [{ type: 'paragraph', content: [{ type: 'text', text: b }] }] })),
    });
  }
  if (link) {
    content.push({ type: 'paragraph', content: [{ type: 'text', text: link.text, marks: [{ type: 'link', attrs: { href: link.href } }] }] });
  }
  return { type: 'doc', version: 1, content };
}

// The Forge invocation context carries the site's cloud id in different places per module kind.
export function cloudIdOf(...sources) {
  for (const s of sources) {
    if (!s) continue;
    if (s.cloudId) return s.cloudId;
    if (s.context?.cloudId) return s.context.cloudId;
    const ic = s.installContext || s.context?.installContext;
    const m = typeof ic === 'string' && ic.match(/site\/([0-9a-f-]{36})/i);
    if (m) return m[1];
  }
  return null;
}
