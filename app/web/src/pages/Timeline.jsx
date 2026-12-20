import { Eye, Maximize, Pause, Play, RotateCcw, StepForward, Waypoints } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useShell } from '../App.jsx';
import Canvas from '../canvas/Canvas.jsx';
import { chainEdges, layoutDays } from '../canvas/layout.js';
import { VERDICT_FILTERS, recNode } from '../canvas/nodes.js';
import Detail from '../components/Detail.jsx';
import { profileShort } from '../components/ui.jsx';
import { ask, done, headline } from '../phrases.js';
import { useStore } from '../store.jsx';

const I18 = { size: 18, strokeWidth: 2 };

// 타임라인(그리고 승인 화면): 재생하면 사건이 시각 순서로 캔버스에 나타나고 같은 사안끼리 선이 이어진다
export default function Timeline({ only, modeSwitch }) {
  const { session, meta, playing, play, pause, step, start, busy } = useStore();
  const { insetLeft, setTools, registerSearch, hits, openMenu, toast } = useShell();
  const canvas = useRef(null);
  const [open, setOpen] = useState(null);
  const [issue, setIssue] = useState(null);
  const extra = meta?.reason_labels;
  const pending = session?.pending;

  const recs = useMemo(() => {
    const list = [...(session?.records || [])];
    if (pending?.record && !list.some((r) => r.event_id === pending.event_id)) list.push({ ...pending.record, event: pending.event || pending.record.event, event_id: pending.event_id });
    return only === 'approvals' ? list.filter((r) => r.action || r.event_id === pending?.event_id) : list;
  }, [session, pending, only]);
  const recOf = useCallback((n) => n.rec, []);
  const nodes = useMemo(() => recs.map((r) => recNode(r, { pending, extra })), [recs, pending, extra]);
  const edges = useMemo(() => chainEdges(nodes, layoutDays(nodes), recOf), [nodes, recOf]);
  const place = useCallback((ns, sizes) => layoutDays(ns, sizes), []);
  const byId = useMemo(() => Object.fromEntries(recs.map((r) => [r.event_id, r])), [recs]);
  const last = nodes[nodes.length - 1]?.id;
  const onlySet = useMemo(() => (issue ? new Set(nodes.filter((n) => n.issue === issue).map((n) => n.id)) : null), [issue, nodes]);

  // 승인을 기다리는 사건이 나타나면 상세를 바로 연다
  const seenPending = useRef(null);
  useEffect(() => {
    const key = pending ? `${session?.id}:${pending.event_id}` : null;
    if (pending && seenPending.current !== key) {
      seenPending.current = key;
      if (playing || only === 'approvals') setOpen(pending.event_id);
      toast(ask(pending.tool, pending.record?.final?.reason_code));
    }
  }, [pending, playing, only, toast, session?.id]);

  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.fact, n.say, n.meta].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);

  const total = session?.total || 0;
  const at = Math.min(session?.index || 0, total);
  useEffect(() => {
    setTools(
      <>
        {modeSwitch}
        <button type="button" className="topbar-btn" title="처음부터" aria-label="처음부터" disabled={busy} onClick={() => start(session?.profile || 'A')}><RotateCcw {...I18} /></button>
        <button type="button" className={`topbar-btn ${playing ? 'active' : ''}`} title={playing ? '멈춤' : '재생'} aria-label={playing ? '멈춤' : '재생'} disabled={!playing && (!!pending || at >= total)} onClick={() => (playing ? pause() : play())}>{playing ? <Pause {...I18} /> : <Play {...I18} />}</button>
        <button type="button" className="topbar-btn" title="1건씩 보기" aria-label="1건씩 보기" disabled={busy || playing || !!pending || at >= total} onClick={() => step()}><StepForward {...I18} /></button>
        <span className="topbar-count">{at}/{total}</span>
      </>,
    );
  }, [busy, playing, pending, at, total, session?.profile, play, pause, step, start, setTools, modeSwitch]);
  useEffect(() => () => setTools(null), [setTools]);

  const onDecided = (type) => {
    const rec = byId[open];
    setOpen(null);
    const act = { tool: pending?.tool, approval: type };
    toast(done(act) || headline(rec));
  };

  const itemMenu = (e, id) => openMenu(e, [
    { label: '자세히 보기', icon: Eye, run: () => setOpen(id) },
    { label: '같은 사안만 보기', icon: Waypoints, run: () => setIssue(byId[id]?.issue_key || null) },
  ]);
  const canvasMenu = (e) => openMenu(e, [
    ...(issue ? [{ label: '모두 보기', icon: Eye, run: () => setIssue(null) }] : []),
    { label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() },
    '-',
    { label: '처음부터 다시 재생', icon: RotateCcw, run: () => start(session?.profile || 'A') },
  ]);

  return (
    <>
      <h2 className="sr-only" style={{ position: 'absolute', width: 1, height: 1, overflow: 'hidden', clip: 'rect(0 0 0 0)' }}>{profileShort(meta?.profiles?.[session?.profile], session?.profile)} {only === 'approvals' ? '승인' : '타임라인'}</h2>
      <Canvas
        ref={canvas}
        nodes={nodes}
        edges={edges}
        place={place}
        selected={pending?.event_id || open}
        onOpen={setOpen}
        onItemContext={itemMenu}
        onCanvasContext={canvasMenu}
        filters={VERDICT_FILTERS}
        insetLeft={insetLeft}
        follow={last}
        search={hits}
        only={onlySet}
      />
      {open && byId[open] ? <Detail rec={byId[open]} pending={pending} onClose={() => setOpen(null)} onDecided={onDecided} /> : null}
    </>
  );
}
