import { Eye, Maximize, RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useShell } from '../App.jsx';
import { liveApi } from '../api.js';
import Canvas from '../canvas/Canvas.jsx';
import { COL_GAP, MEMO_W, ROW_GAP, estimate } from '../canvas/layout.js';
import { VERDICT_FILTERS } from '../canvas/nodes.js';
import { Modal, ModalHead } from '../components/Detail.jsx';
import LiveDetail from '../components/LiveDetail.jsx';
import { VERDICT_COLOR } from '../tokens.js';
import { CONNECTOR, CONNECTORS, SOURCE_COLOR, liveFact, liveSay, liveTitle, sourceLines, when } from '../livePhrases.js';
import { useLive } from '../live.jsx';

const I18 = { size: 18, strokeWidth: 2 };
const PER = 6;

// 감시: 맨 위 줄에 원천 6곳, 그 아래로 각 원천에서 들어온 사건이 최신 순으로 이어진다
export function eventNode(ev, aprStatus) {
  // 기록 속 승인 상태는 판정 때의 값이라 승인 큐의 지금 상태를 먼저 쓴다
  const status = aprStatus || ev.approval;
  const kind = status === 'pending' ? 'pending' : ev.decision || 'silent';
  const base = { id: ev.event_id, at: ev.at, issue: ev.issue_key, kind, ev };
  if (kind === 'silent') return { ...base, type: 'keyword', title: liveTitle(ev), color: null };
  return { ...base, type: 'memo', meta: when(ev.at), title: liveTitle(ev), fact: liveFact(ev), say: liveSay(ev), color: VERDICT_COLOR[kind] };
}

function SourceModal({ s, onClose, onPoll, busy }) {
  const l = sourceLines(s);
  return (
    <Modal onClose={onClose} color={SOURCE_COLOR[s.status]} label={CONNECTOR[s.name] || s.name}>
      <ModalHead title={CONNECTOR[s.name] || s.name} sub={l.onText} onClose={onClose} />
      <div className="settings-content">
        <div className="settings-panel">
          <section className="settings-section">
            <p className="detail-text">{l.status}</p>
            {l.why ? <p className="detail-text">{l.why}</p> : null}
            <p className="detail-text">{l.http}</p>
            <p className="detail-text">{l.next}</p>
            {s.last_ok_at ? <p className="detail-text">마지막으로 잘 읽은 때는 {when(s.last_ok_at)}이에요.</p> : null}
          </section>
        </div>
      </div>
      {l.on ? (
        <div className="settings-footer">
          <div className="modal-actions">
            <button type="button" className="modal-btn modal-btn-submit" disabled={busy} onClick={onPoll}>지금 폴링</button>
          </div>
        </div>
      ) : null}
    </Modal>
  );
}

export default function Watch() {
  const { sources, events, approvals, online, connected, subscribe, refresh } = useLive();
  const aprStatus = useMemo(() => Object.fromEntries((approvals || []).map((a) => [a.id, a.status])), [approvals]);
  const { insetLeft, setTools, registerSearch, hits, openMenu, toast } = useShell();
  const canvas = useRef(null);
  const [open, setOpen] = useState(null);
  const [busy, setBusy] = useState(false);

  const srcList = useMemo(() => {
    const by = Object.fromEntries((sources?.sources || []).map((s) => [s.name, s]));
    return CONNECTORS.map((n) => by[n] || { name: n, enabled: 0, status: 'disabled', reason: '' });
  }, [sources]);

  const cols = useMemo(() => {
    const extra = [...new Set((events || []).map((e) => e.connector).filter((c) => c && !CONNECTORS.includes(c)))];
    return [...CONNECTORS, ...extra];
  }, [events]);

  const nodes = useMemo(() => {
    if (online === false) return [{ id: 'offline', type: 'keyword', big: true, title: '감시 서버 꺼짐', color: 'red' }];
    if (!sources || !events || !approvals) return [];
    const ns = [];
    cols.forEach((c) => {
      const s = srcList.find((x) => x.name === c);
      if (s) {
        const l = sourceLines(s);
        ns.push({ id: `src:${c}`, type: 'memo', col: c, meta: l.onText, title: CONNECTOR[c] || c, fact: `${l.http} ${l.next}`, say: l.why || l.status, color: SOURCE_COLOR[s.status] });
      } else {
        ns.push({ id: `src:${c}`, type: 'keyword', big: false, col: c, title: CONNECTOR[c] || c, color: null });
      }
      (events || []).filter((e) => e.connector === c).slice(0, PER).forEach((e) => ns.push({ ...eventNode(e, aprStatus[e.approval_id]), col: c }));
    });
    return ns;
  }, [cols, srcList, events, approvals, sources, aprStatus, online]);

  const place = useCallback((ns, sizes) => {
    const out = {};
    const byCol = {};
    ns.forEach((n) => { (byCol[n.col || 'x'] ||= []).push(n); });
    Object.values(byCol).forEach((list, ci) => {
      let y = 0;
      list.forEach((n, k) => {
        const s = sizes[n.id] || estimate(n);
        const x = ci * (MEMO_W + COL_GAP);
        out[n.id] = { x, y, w: s.w, h: s.h, col: ci, row: k };
        y += s.h + (k === 0 ? ROW_GAP + 16 : 32);
      });
    });
    return out;
  }, []);

  const edges = useMemo(() => {
    const es = [];
    cols.forEach((c) => {
      const list = nodes.filter((n) => n.col === c);
      for (let i = 1; i < list.length; i += 1) es.push({ id: `${list[i - 1].id}>${list[i].id}`, from: list[i - 1].id, to: list[i].id, fh: 'bottom', th: 'top', label: i === 1 ? '들어온 사건' : '' });
    });
    return es;
  }, [nodes, cols]);

  const pollAll = useCallback(async () => {
    setBusy(true);
    const on = srcList.filter((s) => sourceLines(s).on);
    try {
      await Promise.all(on.map((s) => liveApi.poll(s.name).catch(() => null)));
      toast('지금 다시 읽었어요.');
    } finally { setBusy(false); refresh('sources'); refresh('events'); }
  }, [srcList, toast, refresh]);

  const pollOne = useCallback(async (name) => {
    setBusy(true);
    try { await liveApi.poll(name); toast(`${CONNECTOR[name]}을 다시 읽었어요.`); } catch (e) { toast(e.message, 'error'); } finally { setBusy(false); refresh('sources'); refresh('events'); }
  }, [toast, refresh]);

  // 새로 판정된 사건은 알림으로도 알린다
  useEffect(() => subscribe((m) => {
    if (m.type === 'decision' && m.data?.decision && m.data.decision !== 'silent') toast(liveTitle(m.data));
    if (m.type === 'approval_requested') toast('승인을 여쭐 일이 생겼어요.');
  }), [subscribe, toast]);

  useEffect(() => {
    setTools(
      <>
        <span className="topbar-count">{connected ? '실시간 연결됨' : '연결 끊김'}</span>
        <button type="button" className="topbar-btn" title="지금 폴링" aria-label="지금 폴링" disabled={busy || online === false} onClick={pollAll}><RefreshCw {...I18} className={busy ? 'spin' : ''} /></button>
      </>,
    );
  }, [connected, busy, online, pollAll, setTools]);
  useEffect(() => () => setTools(null), [setTools]);

  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.fact, n.say, n.meta].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);

  const srcOpen = open?.startsWith('src:') ? srcList.find((s) => `src:${s.name}` === open) : null;
  const itemMenu = (e, id) => openMenu(e, [
    { label: '자세히 보기', icon: Eye, run: () => setOpen(id) },
    ...(id.startsWith('src:') && srcList.find((s) => `src:${s.name}` === id && sourceLines(s).on) ? [{ label: '지금 폴링', icon: RefreshCw, run: () => pollOne(id.slice(4)) }] : []),
  ]);
  const canvasMenu = (e) => openMenu(e, [
    { label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() },
    { label: '모두 지금 폴링', icon: RefreshCw, run: pollAll },
  ]);

  return (
    <>
      <h2 className="sr-only">감시</h2>
      <Canvas ref={canvas} nodes={nodes} edges={edges} place={place} selected={open} onOpen={setOpen} onItemContext={itemMenu} onCanvasContext={canvasMenu} filters={VERDICT_FILTERS} insetLeft={insetLeft} search={hits} />
      {srcOpen ? <SourceModal s={srcOpen} busy={busy} onClose={() => setOpen(null)} onPoll={() => pollOne(srcOpen.name)} /> : null}
      {open && !open.startsWith('src:') && open !== 'offline' ? <LiveDetail eventId={open} onClose={() => setOpen(null)} onDecided={() => { setOpen(null); toast('보냈어요.'); }} /> : null}
    </>
  );
}
