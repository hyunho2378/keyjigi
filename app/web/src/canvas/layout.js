// 사건 기록을 캔버스 아이템과 연결선으로 바꾼다.
// 날짜마다 세로 줄 하나, 같은 날 안에서는 같은 사안끼리 붙여 둔다. 나타나는 순서는 시각 순서 그대로다.

import { linkLabel } from '../phrases.js';

export const MEMO_W = 248;
export const COL_GAP = 120;
export const ROW_GAP = 56;

// 글 길이로 높이를 어림한다(KnotPad items.js calculateMemoSizeForText 와 같은 방식). 실제 높이를 재면 그 값을 쓴다
export function estimate(node) {
  if (node.type === 'keyword') {
    const n = [...(node.title || '')].length;
    return { w: Math.min(MEMO_W, Math.max(120, n * 12.5 + 40)), h: 36 };
  }
  const per = 16;
  const lines = [node.title, node.fact, node.say, node.tag]
    .filter(Boolean)
    .reduce((s, t) => s + Math.max(1, Math.ceil([...t].length / per)), 0);
  return { w: MEMO_W, h: Math.round(24 + 18 + lines * 20.8 + 8) };
}

const dayOf = (at) => String(at || '').slice(0, 10);

// nodes: [{ id, at, issue, ...보이는 내용 }] (시각 순서). sizes: 잰 크기
export function layoutDays(list, sizes = {}) {
  const days = [...new Set(list.map((n) => dayOf(n.at)))].sort();
  const placed = {};
  const colOrder = {};
  days.forEach((d, ci) => {
    const inDay = list.filter((n) => dayOf(n.at) === d);
    // 같은 날 안에서는 그 사안이 처음 나온 시각 순서로 묶는다
    const first = {};
    inDay.forEach((n, i) => { if (!(n.issue in first)) first[n.issue] = i; });
    const order = inDay.map((n, i) => ({ n, i })).sort((a, b) => first[a.n.issue] - first[b.n.issue] || a.i - b.i);
    let y = 0;
    order.forEach(({ n }, k) => {
      const s = sizes[n.id] || estimate(n);
      placed[n.id] = { x: ci * (MEMO_W + COL_GAP), y, w: s.w, h: s.h, col: ci, row: k };
      y += s.h + ROW_GAP;
    });
    colOrder[d] = order.map((o) => o.n.id);
  });
  return placed;
}

// 같은 사안 기록을 시각 순서대로 잇는다
export function chainEdges(list, placed, recOf) {
  const last = {};
  const edges = [];
  for (const n of list) {
    if (!n.issue) continue;
    const prev = last[n.issue];
    last[n.issue] = n;
    if (!prev || !placed[prev.id] || !placed[n.id]) continue;
    const a = placed[prev.id];
    const b = placed[n.id];
    let fh = 'right';
    let th = 'left';
    if (a.col === b.col) {
      if (b.row === a.row + 1) { fh = 'bottom'; th = 'top'; }
      else if (a.row === b.row + 1) { fh = 'top'; th = 'bottom'; }
      else { fh = 'right'; th = 'right'; }
    } else if (b.col < a.col) { fh = 'left'; th = 'right'; }
    edges.push({ id: `${prev.id}>${n.id}`, from: prev.id, to: n.id, fh, th, label: linkLabel(recOf(prev), recOf(n)) });
  }
  return edges;
}
