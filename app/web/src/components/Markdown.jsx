// 결과물 md 를 그리는 작은 변환기(제목, 목록, 표, 코드, 문단). 외부 HTML 은 그리지 않는다.
function inline(s, key) {
  const parts = s.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean);
  return parts.map((p, i) =>
    p.startsWith('**') ? <strong key={`${key}-${i}`}>{p.slice(2, -2)}</strong>
      : p.startsWith('`') ? <code key={`${key}-${i}`}>{p.slice(1, -1)}</code>
        : p,
  );
}

export function parseTables(md) {
  const lines = (md || '').split('\n');
  const tables = [];
  for (let i = 0; i < lines.length; i++) {
    if (/^\s*\|/.test(lines[i]) && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1] || '')) {
      const row = (l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
      const head = row(lines[i]);
      const body = [];
      let j = i + 2;
      while (j < lines.length && /^\s*\|/.test(lines[j])) body.push(row(lines[j++]));
      tables.push({ start: i, end: j, head, body });
      i = j - 1;
    }
  }
  return tables;
}

export default function Markdown({ text }) {
  const lines = (text || '').split('\n');
  const tables = parseTables(text);
  const out = [];
  let i = 0;
  let list = null;
  const flush = () => {
    if (list) {
      const Tag = list.ordered ? 'ol' : 'ul';
      out.push(
        <Tag key={`l${i}`}>
          {list.items.map((t, k) => <li key={k}>{inline(t, k)}</li>)}
        </Tag>,
      );
      list = null;
    }
  };
  while (i < lines.length) {
    const l = lines[i];
    const t = tables.find((x) => x.start === i);
    if (t) {
      flush();
      out.push(
        <div key={`t${i}`} className="tbl">
          <table>
            <thead><tr>{t.head.map((h, k) => <th key={k} style={String(h).length <= 14 ? { whiteSpace: 'nowrap' } : undefined}>{inline(h, k)}</th>)}</tr></thead>
            <tbody>{t.body.map((r, k) => <tr key={k}>{r.map((c, m) => <td key={m} style={String(c).length <= 14 ? { whiteSpace: 'nowrap' } : undefined}>{inline(c, m)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
      i = t.end;
      continue;
    }
    if (/^```/.test(l)) {
      flush();
      const buf = [];
      i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      out.push(<pre key={`c${i}`}>{buf.join('\n')}</pre>);
      i++;
      continue;
    }
    const h = l.match(/^(#{1,4})\s+(.*)/);
    const li = l.match(/^\s*([-*]|\d+\.)\s+(.*)/);
    if (h) {
      flush();
            const Tag = `h${Math.min(h[1].length + 1, 4)}`;
      out.push(<Tag key={`h${i}`}>{inline(h[2], i)}</Tag>);
    } else if (li) {
      const ordered = /\d/.test(li[1]);
      if (!list || list.ordered !== ordered) { flush(); list = { ordered, items: [] }; }
      list.items.push(li[2]);
    } else if (l.trim() === '') {
      flush();
    } else if (/^>\s?/.test(l)) {
      flush();
      out.push(<blockquote key={`q${i}`}>{inline(l.replace(/^>\s?/, ''), i)}</blockquote>);
    } else {
      flush();
      out.push(<p key={`p${i}`}>{inline(l, i)}</p>);
    }
    i++;
  }
  flush();
  return <div className="md">{out}</div>;
}
