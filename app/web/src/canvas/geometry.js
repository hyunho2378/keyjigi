// 연결선 곡선: KnotPad js/utils.js getCurveGeometry 와 js/connections.js bezierArcMidpoint 를 옮겼다.

const HANDLE_DIRS = { top: { x: 0, y: -1 }, bottom: { x: 0, y: 1 }, left: { x: -1, y: 0 }, right: { x: 1, y: 0 } };
const LEGACY_MIN_HANDLE = 50;
const LEGACY_MAX_HANDLE = 150;
const LEGACY_HANDLE_RATIO = 0.4;
const SHORT_DIST_THRESHOLD = 100;
const BLEND_RANGE = 50;

export function handlePos(item, handle) {
  const { x, y, w, h } = item;
  switch (handle) {
    case 'top': return { x: x + w / 2, y };
    case 'bottom': return { x: x + w / 2, y: y + h };
    case 'left': return { x, y: y + h / 2 };
    default: return { x: x + w, y: y + h / 2 };
  }
}

export function curveGeometry(x1, y1, x2, y2, fromHandle, toHandle) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const distSq = dx * dx + dy * dy;
  if (distSq < 1) return { p0: { x: x1, y: y1 }, p1: { x: x1, y: y1 }, p2: { x: x2, y: y2 }, p3: { x: x2, y: y2 }, isLine: true };
  const dist = Math.sqrt(distSq);
  const dirX = dx / dist;
  const dirY = dy / dist;
  const fromDir = HANDLE_DIRS[fromHandle] || { x: dx >= 0 ? 1 : -1, y: 0 };
  const toDir = HANDLE_DIRS[toHandle] || { x: dx >= 0 ? -1 : 1, y: 0 };
  const fromDot = fromDir.x * dirX + fromDir.y * dirY;
  const toDot = toDir.x * -dirX + toDir.y * -dirY;
  const base = Math.max(LEGACY_MIN_HANDLE, Math.min(dist * LEGACY_HANDLE_RATIO, LEGACY_MAX_HANDLE));
  let fromLen = base * (0.7 + Math.max(0.5, (1 + fromDot) * 0.5) * 0.6);
  let toLen = base * (0.7 + Math.max(0.5, (1 + toDot) * 0.5) * 0.6);
  if (dist < SHORT_DIST_THRESHOLD) {
    const blendStart = SHORT_DIST_THRESHOLD - BLEND_RANGE;
    const strength = dist <= blendStart ? 1 : (SHORT_DIST_THRESHOLD - dist) / BLEND_RANGE;
    const maxSafe = dist * 0.8;
    const total = fromLen + toLen;
    if (total > maxSafe) {
      const s = 1 - strength * (1 - maxSafe / total);
      fromLen *= s;
      toLen *= s;
    }
  }
  let c1x = x1 + fromDir.x * fromLen;
  let c1y = y1 + fromDir.y * fromLen;
  let c2x = x2 + toDir.x * toLen;
  let c2y = y2 + toDir.y * toLen;
  if (fromDot < 0) {
    const b = Math.min(0.35, -fromDot * 0.35);
    c1x += dirX * dist * b;
    c1y += dirY * dist * b;
    if (fromDot < -0.5) {
      const px = -fromDir.y; const py = fromDir.x;
      const sgn = px * dirX + py * dirY >= 0 ? 1 : -1;
      c1x += px * sgn * dist * 0.1;
      c1y += py * sgn * dist * 0.1;
    }
  }
  if (toDot < 0) {
    const b = Math.min(0.35, -toDot * 0.35);
    c2x -= dirX * dist * b;
    c2y -= dirY * dist * b;
    if (toDot < -0.5) {
      const px = -toDir.y; const py = toDir.x;
      const sgn = px * -dirX + py * -dirY >= 0 ? 1 : -1;
      c2x += px * sgn * dist * 0.1;
      c2y += py * sgn * dist * 0.1;
    }
  }
  return { p0: { x: x1, y: y1 }, p1: { x: c1x, y: c1y }, p2: { x: c2x, y: c2y }, p3: { x: x2, y: y2 }, isLine: false };
}

export function pathOf(g) {
  const { p0, p1, p2, p3 } = g;
  return g.isLine ? `M${p0.x} ${p0.y} L${p3.x} ${p3.y}` : `M${p0.x} ${p0.y} C${p1.x} ${p1.y}, ${p2.x} ${p2.y}, ${p3.x} ${p3.y}`;
}

function bezierPoint(p0, p1, p2, p3, t) {
  const mt = 1 - t;
  return {
    x: mt * mt * mt * p0.x + 3 * mt * mt * t * p1.x + 3 * mt * t * t * p2.x + t * t * t * p3.x,
    y: mt * mt * mt * p0.y + 3 * mt * mt * t * p1.y + 3 * mt * t * t * p2.y + t * t * t * p3.y,
  };
}

export function arcMidpoint({ p0, p1, p2, p3 }) {
  const n = 32;
  const pts = [p0];
  const lens = [];
  let total = 0;
  for (let i = 1; i <= n; i++) {
    const p = bezierPoint(p0, p1, p2, p3, i / n);
    const l = Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y);
    pts.push(p); lens.push(l); total += l;
  }
  const target = total / 2;
  let run = 0;
  for (let i = 0; i < lens.length; i++) {
    if (run + lens[i] >= target) {
      const r = lens[i] === 0 ? 0 : (target - run) / lens[i];
      return { x: pts[i].x + (pts[i + 1].x - pts[i].x) * r, y: pts[i].y + (pts[i + 1].y - pts[i].y) * r };
    }
    run += lens[i];
  }
  return p3;
}

// KnotPad viewport.js 의 확대와 맞추기 움직임(ease-in-out quad)
export const easeInOutQuad = (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
