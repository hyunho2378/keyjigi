import { Maximize } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api.js';
import { useShell } from '../App.jsx';
import Canvas from '../canvas/Canvas.jsx';
import { layoutDays } from '../canvas/layout.js';
import { runSetName, useRunMode } from '../components/Settings.jsx';
import { fmtAt } from '../components/ui.jsx';
import { VERDICT, headline } from '../phrases.js';
import { useStore } from '../store.jsx';

// 사건마다 기대한 판정과 맞았는지 태그 색으로 표시한다. 맞음은 초록, 틀림은 빨강
const verdictOf = (x) => VERDICT[String(x || '').split('/')[0]] || x;

export default function Accuracy() {
  const { meta, session } = useStore();
  const { insetLeft, setTools, registerSearch, hits, openMenu } = useShell();
  const mode = useRunMode();
  const canvas = useRef(null);
  const [data, setData] = useState(null);
  useEffect(() => { if (mode) api.score(mode).then(setData); }, [mode]);
  const pid = session?.profile || 'A';
  const s = data?.profiles?.[pid];

  const nodes = useMemo(() => (s?.rows || []).map((r) => {
    const silent = String(r.got).startsWith('silent');
    const rec = { event_id: r.event_id, event: { title: r.title } };
    const base = { id: r.event_id, at: r.at, issue: r.event_id, color: r.match ? 'green' : 'red' };
    const tag = r.match ? `맞음: ${verdictOf(r.got)}` : `틀림: 기대 판정 ${verdictOf(r.expect)} 대비 실제 판정 ${verdictOf(r.got)}`;
    if (silent && r.match) return { ...base, type: 'keyword', title: headline(rec) };
    return { ...base, type: 'memo', meta: fmtAt(r.at), title: headline(rec), say: tag };
  }), [s]);
  const place = useCallback((ns, sizes) => layoutDays(ns, sizes), []);

  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.say].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);
  const miss = (s?.rows || []).filter((r) => !r.match).length;
  useEffect(() => {
    setTools(
      <>
        <span className="topbar-count">{runSetName(meta, mode)}</span>
        {s ? <span className="topbar-count">{miss ? `틀림 ${miss}건` : '모두 맞음'}</span> : null}
      </>,
    );
  }, [meta, mode, s, miss, setTools]);
  useEffect(() => () => setTools(null), [setTools]);

  return (
    <Canvas
      ref={canvas}
      nodes={nodes}
      edges={[]}
      place={place}
      onCanvasContext={(e) => openMenu(e, [{ label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() }])}
      filters={[{ value: 'green', label: '맞음' }, { value: 'red', label: '틀림' }]}
      insetLeft={insetLeft}
      search={hits}
    />
  );
}
