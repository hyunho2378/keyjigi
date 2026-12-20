import { forwardRef, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Maximize, ZoomIn, ZoomOut, ListFilter } from 'lucide-react';
import { arcMidpoint, curveGeometry, easeInOutQuad, handlePos, pathOf } from './geometry.js';

// KnotPad 무한 캔버스: 격자 바탕(48px), 아이템(메모와 키워드), 곡선 연결선과 이름표, 아래 도구 막대, 미니맵.
// 휠로 확대하고 빈 곳을 끌면 화면이 움직인다(KnotPad viewport.js 와 같은 움직임 값).

const ICON = { size: 18, strokeWidth: 2 };

function Item({ n, box, selected, dim, hit, isNew, onOpen, onContext, measure }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(() => measure(n.id, el.offsetWidth, el.offsetHeight));
    ro.observe(el);
    return () => ro.disconnect();
  }, [n.id, measure]);
  const kw = n.type === 'keyword';
  const cls = [
    'canvas-item',
    kw ? 'keyword-node' : '',
    kw && !n.big ? 'quiet' : '',
    n.color ? 'has-color' : '',
    selected ? 'selected' : '',
    dim ? 'filtered-out' : '',
    hit ? 'search-highlight' : '',
    isNew ? 'new' : '',
  ].filter(Boolean).join(' ');
  return (
    <div
      ref={ref}
      role="button"
      tabIndex={0}
      aria-label={[].concat(n.meta || [], n.title || [], n.say || []).filter(Boolean).join(' ')}
      className={cls}
      data-item-type={kw ? 'keyword' : 'memo'}
      data-color={n.color || undefined}
      data-id={n.id}
      style={{ left: box.x, top: box.y, width: kw ? undefined : box.w, '--tag-color': n.color ? `var(--tag-${n.color})` : undefined }}
      onClick={(e) => { e.stopPropagation(); onOpen?.(n.id); }}
      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen?.(n.id); } }}
      onContextMenu={(e) => { e.preventDefault(); e.stopPropagation(); onContext?.(e, n.id); }}
    >
      <div className="item-content">
        {kw ? (
          <div className="item-keyword"><div className="keyword-body">{n.title}</div></div>
        ) : (
          <div className="item-memo">
            <div className="memo-body">
              {n.meta ? <div className="memo-meta">{Array.isArray(n.meta) ? n.meta.filter(Boolean).map((x, i) => <span key={i} className="memo-meta-tag">{x}</span>) : n.meta}</div> : null}
              {n.title ? <h3>{n.title}</h3> : null}
              {n.fact ? <div>{n.fact}</div> : null}
              {n.say ? <div className="memo-say">{n.say}</div> : null}
              {n.tag ? <div className="memo-tag">{n.tag}</div> : null}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Edge({ e, a, b, active, isNew, dim }) {
  const p = handlePos(a, e.fh);
  const q = handlePos(b, e.th);
  const g = curveGeometry(p.x, p.y, q.x, q.y, e.fh, e.th);
  const d = pathOf(g);
  const mid = arcMidpoint(g);
  const w = e.label ? Math.max([...e.label].length * 11 + 24, 40) : 0;
  return (
    <g className={`${isNew ? 'drawing' : ''} ${dim ? 'filtered-out' : ''}`}>
      <path className={`connection-line ${active ? 'active' : ''}`} d={d} pathLength={1} />
      {e.label ? (
        <g className={`connection-label ${active ? 'active' : ''}`}>
          <rect className="connection-label-bg" x={mid.x - w / 2} y={mid.y - 11} width={w} height={22} rx={11} />
          <text className="connection-label-text" x={mid.x} y={mid.y} textAnchor="middle">{e.label}</text>
        </g>
      ) : null}
    </g>
  );
}

const Canvas = forwardRef(function Canvas({ nodes, place, edges = [], selected, onOpen, onItemContext, onCanvasContext, filters, insetLeft = 0, follow, search = [], only = null }, ref) {
  const appRef = useRef(null);
  const [view, setView] = useState({ x: 0, y: 0, s: 1 });
  const viewRef = useRef(view);
  viewRef.current = view;
  const [sizes, setSizes] = useState({});
  const [filter, setFilter] = useState('all');
  const [filterOpen, setFilterOpen] = useState(false);
  const seen = useRef(new Set());
  const seenEdges = useRef(new Set());
  const anim = useRef(null);
  const moved = useRef(false);
  const fitted = useRef(false);

  const measure = useCallback((id, w, h) => {
    setSizes((s) => (s[id] && Math.abs(s[id].w - w) < 1 && Math.abs(s[id].h - h) < 1 ? s : { ...s, [id]: { w, h } }));
  }, []);

  const boxes = useMemo(() => place(nodes, sizes), [nodes, sizes, place]);

  const animateTo = useCallback((target, duration = 250) => {
    cancelAnimationFrame(anim.current);
    const start = { ...viewRef.current };
    const t0 = performance.now();
    const tick = (now) => {
      const t = Math.min((now - t0) / duration, 1);
      const k = easeInOutQuad(t);
      setView({ x: start.x + (target.x - start.x) * k, y: start.y + (target.y - start.y) * k, s: start.s + (target.s - start.s) * k });
      if (t < 1) anim.current = requestAnimationFrame(tick);
    };
    anim.current = requestAnimationFrame(tick);
  }, []);

  const bounds = useCallback(() => {
    const bs = Object.values(boxes);
    if (!bs.length) return null;
    return {
      minX: Math.min(...bs.map((b) => b.x)), minY: Math.min(...bs.map((b) => b.y)),
      maxX: Math.max(...bs.map((b) => b.x + b.w)), maxY: Math.max(...bs.map((b) => b.y + b.h)),
    };
  }, [boxes]);

  // KnotPad fitToScreen: 여백 60, 80 을 두고 0.92 배, 최대 2배
  const fit = useCallback((animate = true) => {
    const el = appRef.current;
    const b = bounds();
    if (!el || !b) return;
    const W = el.clientWidth - insetLeft;
    const H = el.clientHeight;
    const cw = b.maxX - b.minX + 120;
    const ch = b.maxY - b.minY + 160;
    const s = Math.min(Math.min((W - 60) / cw, (H - 200) / ch), 1.2) * 0.92;
    const cx = (b.minX + b.maxX) / 2;
    const cy = (b.minY + b.maxY) / 2;
    const target = { s, x: insetLeft + W / 2 - cx * s, y: (H - 20) / 2 - cy * s };
    if (animate) animateTo(target); else setView(target);
  }, [bounds, insetLeft, animateTo]);

  const zoomAt = useCallback((z, cx, cy, animate = true) => {
    const el = appRef.current;
    const v = viewRef.current;
    z = Math.max(0.1, Math.min(5, z));
    cx = cx ?? (el.clientWidth + insetLeft) / 2;
    cy = cy ?? el.clientHeight / 2;
    const target = { s: z, x: cx - (cx - v.x) * (z / v.s), y: cy - (cy - v.y) * (z / v.s) };
    if (animate) animateTo(target, 150); else setView(target);
  }, [animateTo, insetLeft]);

  const focus = useCallback((id) => {
    const el = appRef.current;
    const b = boxes[id];
    if (!el || !b) return;
    const v = viewRef.current;
    const W = el.clientWidth;
    const H = el.clientHeight;
    const sx = b.x * v.s + v.x;
    const sy = b.y * v.s + v.y;
    const pad = 96;
    const inside = sx > insetLeft + pad && sx + b.w * v.s < W - pad && sy > pad && sy + b.h * v.s < H - 120;
    if (inside) return;
    animateTo({ s: v.s, x: insetLeft + (W - insetLeft) / 2 - (b.x + b.w / 2) * v.s, y: H / 2 - (b.y + b.h / 2) * v.s }, 400);
  }, [boxes, animateTo, insetLeft]);

  useImperativeHandle(ref, () => ({ fit, focus, zoomIn: () => zoomAt(viewRef.current.s * 1.2), zoomOut: () => zoomAt(viewRef.current.s / 1.2) }), [fit, focus, zoomAt]);

  // 처음 그릴 때와 아이템 수가 바뀔 때(사용자가 움직이지 않았으면) 화면에 맞춘다
  const fitRef = useRef(fit);
  fitRef.current = fit;
  const has = nodes.length > 0;
  useEffect(() => {
    if (!has) { fitted.current = false; return undefined; }
    if (fitted.current) return undefined;
    fitted.current = true;
    // 아이템 크기를 잰 뒤에 맞춘다
    const t = setTimeout(() => fitRef.current(false), 120);
    return () => { clearTimeout(t); fitted.current = false; };
  }, [has]);
  useEffect(() => { if (follow) focus(follow); }, [follow]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { moved.current = false; }, [insetLeft]);

  // 새로 나타난 아이템과 선 표시(나타남 움직임은 1번만)
  const newIds = new Set(nodes.filter((n) => !seen.current.has(n.id)).map((n) => n.id));
  const newEdges = new Set(edges.filter((e) => !seenEdges.current.has(e.id)).map((e) => e.id));
  useEffect(() => {
    nodes.forEach((n) => seen.current.add(n.id));
    edges.forEach((e) => seenEdges.current.add(e.id));
  });

  // 휠 확대(KnotPad 와 같이 휠이 곧 확대), 빈 곳 끌기로 이동
  useEffect(() => {
    const el = appRef.current;
    if (!el) return undefined;
    const onWheel = (e) => {
      e.preventDefault();
      cancelAnimationFrame(anim.current);
      const v = viewRef.current;
      if (e.ctrlKey || Math.abs(e.deltaY) >= Math.abs(e.deltaX)) {
        const r = el.getBoundingClientRect();
        zoomAt(v.s * Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top, false);
      } else {
        setView({ ...v, x: v.x - e.deltaX });
      }
      moved.current = true;
    };
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, [zoomAt]);

  const drag = useRef(null);
  const onPointerDown = (e) => {
    if (e.button !== 0 && e.button !== 1) return;
    if (e.target.closest('.canvas-item')) return;
    cancelAnimationFrame(anim.current);
    drag.current = { x: e.clientX, y: e.clientY, v: viewRef.current };
    appRef.current.classList.add('panning');
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e) => {
    const d = drag.current;
    if (!d) return;
    setView({ ...d.v, x: d.v.x + e.clientX - d.x, y: d.v.y + e.clientY - d.y });
    moved.current = true;
  };
  const onPointerUp = () => { drag.current = null; appRef.current?.classList.remove('panning'); };

  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const shown = (n) => (!only || only.has(n.id)) && (filter === 'all' || (filter === 'none' ? !n.color : n.color === filter));
  const b = bounds();
  const el = appRef.current;

  return (
    <>
      <div
        id="app"
        ref={appRef}
        tabIndex={-1}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onContextMenu={(e) => { e.preventDefault(); onCanvasContext?.(e); }}
        onClick={() => setFilterOpen(false)}
      >
        <div id="canvas" style={{ transform: `translate(${view.x}px,${view.y}px) scale(${view.s})` }}>
          <div className="grid-overlay" />
          <svg id="connectionsSvg" aria-hidden>
            {edges.map((e) => {
              const a = boxes[e.from];
              const z = boxes[e.to];
              if (!a || !z) return null;
              return <Edge key={e.id} e={e} a={a} b={z} active={selected != null && (selected === e.from || selected === e.to)} isNew={newEdges.has(e.id)} dim={!(shown(byId[e.from]) && shown(byId[e.to]))} />;
            })}
          </svg>
          {nodes.map((n) => (boxes[n.id] ? (
            <Item key={n.id} n={n} box={boxes[n.id]} selected={selected === n.id} dim={!shown(n)} hit={search.includes(n.id)} isNew={newIds.has(n.id)} onOpen={onOpen} onContext={onItemContext} measure={measure} />
          ) : null))}
        </div>
      </div>

      <div className="toolbar" role="toolbar" aria-label="캔버스">
        {filters?.length ? (
          <>
            <button type="button" className={`toolbar-btn ${filter !== 'all' ? 'filter-active' : ''}`} title="색으로 거르기" aria-label="색으로 거르기" aria-expanded={filterOpen} onClick={(e) => { e.stopPropagation(); setFilterOpen((o) => !o); }}><ListFilter {...ICON} /></button>
            <div className="toolbar-sep" />
          </>
        ) : null}
        <button type="button" className="toolbar-btn" title="축소" aria-label="축소" onClick={() => zoomAt(view.s / 1.2)}><ZoomOut {...ICON} /></button>
        <div className="zoom-display">{Math.round(view.s * 100)}%</div>
        <button type="button" className="toolbar-btn" title="확대" aria-label="확대" onClick={() => zoomAt(view.s * 1.2)}><ZoomIn {...ICON} /></button>
        <button type="button" className="toolbar-btn" title="화면에 맞추기" aria-label="화면에 맞추기" onClick={() => fit()}><Maximize {...ICON} /></button>
      </div>
      {filterOpen ? (
        <div className="filter-dropdown active" role="radiogroup" aria-label="색으로 거르기">
          <button type="button" role="radio" aria-checked={filter === 'all'} className={`filter-opt all ${filter === 'all' ? 'selected' : ''}`} title="모두" aria-label="모두" onClick={() => { setFilter('all'); setFilterOpen(false); }} />
          {filters.map((f) => (
            <button key={f.value} type="button" role="radio" aria-checked={filter === f.value} title={f.label} aria-label={f.label} className={`filter-opt ${f.value === 'none' ? 'none' : ''} ${filter === f.value ? 'selected' : ''}`} style={f.value !== 'none' ? { background: `var(--tag-${f.value})` } : undefined} onClick={() => { setFilter(f.value); setFilterOpen(false); }} />
          ))}
        </div>
      ) : null}

      {b && el ? (
        <div className="minimap" aria-hidden onClick={() => fit()}>
          <div className="minimap-content">
            {(() => {
              const pad = 40;
              const w = b.maxX - b.minX + pad * 2;
              const h = b.maxY - b.minY + pad * 2;
              const k = Math.min(160 / w, 100 / h);
              const ox = (160 - w * k) / 2;
              const oy = (100 - h * k) / 2;
              const X = (x) => ox + (x - b.minX + pad) * k;
              const Y = (y) => oy + (y - b.minY + pad) * k;
              const vx = (insetLeft - view.x) / view.s;
              const vy = -view.y / view.s;
              const vw = (el.clientWidth - insetLeft) / view.s;
              const vh = el.clientHeight / view.s;
              return (
                <>
                  {nodes.map((n) => (boxes[n.id] ? <div key={n.id} className="minimap-item" style={{ left: X(boxes[n.id].x), top: Y(boxes[n.id].y), width: Math.max(2, boxes[n.id].w * k), height: Math.max(2, boxes[n.id].h * k), background: n.color ? `var(--tag-${n.color})` : 'var(--text-muted)' }} /> : null))}
                  <div className="minimap-viewport" style={{ left: X(vx), top: Y(vy), width: vw * k, height: vh * k }} />
                </>
              );
            })()}
          </div>
        </div>
      ) : null}
    </>
  );
});

export default Canvas;
