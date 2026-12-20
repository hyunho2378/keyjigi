import { Eye, Maximize } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useShell } from '../App.jsx';
import Canvas from '../canvas/Canvas.jsx';
import { layoutDays } from '../canvas/layout.js';
import { VERDICT_FILTERS } from '../canvas/nodes.js';
import LiveDetail from '../components/LiveDetail.jsx';
import { approvalSay, approvalTitle, liveTitle, when } from '../livePhrases.js';
import { useLive } from '../live.jsx';

// 승인(실시간): 감시 API 의 승인 큐. 기다리는 요청은 파랑, 실행한 요청은 빨강, 거절과 막음은 노랑
const COLOR = { pending: 'blue', deciding: 'blue', approved: 'red', edited: 'red', rejected: 'yellow', blocked: 'yellow' };

export default function LiveApprovals({ modeSwitch }) {
  const { approvals, events, online, subscribe } = useLive();
  const { insetLeft, setTools, registerSearch, hits, openMenu, toast } = useShell();
  const canvas = useRef(null);
  const [open, setOpen] = useState(null);

  const list = useMemo(() => [...(approvals || [])].sort((a, b) => String(a.created_at).localeCompare(String(b.created_at))), [approvals]);
  const evBy = useMemo(() => Object.fromEntries((events || []).map((e) => [e.event_id, e])), [events]);
  const nodes = useMemo(() => {
    if (online === false) return [{ id: 'offline', type: 'keyword', big: true, title: '감시 서버 꺼짐', color: 'red', at: '' }];
    if (!approvals || !events) return [];
    return list.map((a) => {
      const ev = evBy[a.event_id];
      return {
        id: a.id, at: a.created_at, issue: a.issue_key, type: 'memo', meta: when(a.created_at),
        title: approvalTitle(a), fact: ev ? liveTitle(ev) : a.display?.args?.[0]?.value, say: approvalSay(a),
        tag: a.decision?.message || '', color: COLOR[a.status] || null,
      };
    });
  }, [list, evBy, online]);
  const place = useCallback((ns, sizes) => layoutDays(ns, sizes), []);
  const edges = useMemo(() => {
    const placed = layoutDays(nodes);
    const last = {};
    const es = [];
    nodes.forEach((n) => {
      const p = last[n.issue];
      last[n.issue] = n;
      if (!p || !n.issue) return;
      const a = placed[p.id]; const b = placed[n.id];
      const same = a.col === b.col;
      es.push({ id: `${p.id}>${n.id}`, from: p.id, to: n.id, fh: same ? 'bottom' : 'right', th: same ? 'top' : 'left', label: '같은 사안' });
    });
    return es;
  }, [nodes]);

  // 새 요청이 오면 바로 연다
  useEffect(() => subscribe((m) => {
    if (m.type === 'approval_requested' && m.data?.approval_id) { setOpen(m.data.approval_id); toast('승인을 여쭐 일이 생겼어요.'); }
  }), [subscribe, toast]);

  const waiting = list.filter((a) => a.status === 'pending').length;
  useEffect(() => {
    setTools(<>{modeSwitch}<span className="topbar-count">{waiting ? `기다리는 요청 ${waiting}건` : '기다리는 요청 없음'}</span></>);
  }, [modeSwitch, waiting, setTools]);
  useEffect(() => () => setTools(null), [setTools]);
  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.fact, n.say, n.tag].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);

  const itemMenu = (e, id) => openMenu(e, [{ label: '자세히 보기', icon: Eye, run: () => setOpen(id) }]);
  const canvasMenu = (e) => openMenu(e, [{ label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() }]);

  return (
    <>
      <h2 className="sr-only">승인 실시간</h2>
      <Canvas ref={canvas} nodes={nodes} edges={edges} place={place} selected={open} onOpen={setOpen} onItemContext={itemMenu} onCanvasContext={canvasMenu} filters={VERDICT_FILTERS} insetLeft={insetLeft} search={hits} />
      {open && open !== 'offline' ? (
        <LiveDetail approvalId={open} onClose={() => setOpen(null)} onDecided={(kind) => { setOpen(null); toast(kind === 'reject' ? '거절했어요.' : kind === 'edit' ? '고쳐서 승인했어요.' : '승인했어요.'); }} />
      ) : null}
    </>
  );
}
