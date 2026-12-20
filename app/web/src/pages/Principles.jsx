import { Eye, Maximize, RotateCcw } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useShell } from '../App.jsx';
import { liveApi } from '../api.js';
import Canvas from '../canvas/Canvas.jsx';
import { COL_GAP, MEMO_W, estimate } from '../canvas/layout.js';
import { Modal, ModalHead } from '../components/Detail.jsx';
import { actorName, learnedFrom, liveTitle, versionTitle, when } from '../livePhrases.js';
import { end, tidy } from '../phrases.js';
import { useLive } from '../live.jsx';

// 원칙: 왼쪽 줄에 지금 원칙, 오른쪽 줄에 버전 이력(최신이 위). 버전이 고친 원칙과 선으로 잇는다
const ruleText = (r) => r?.label || r?.text || r?.id || '';

function VersionModal({ v, current, rules, evTitle, onClose, onRollback }) {
  const [reason, setReason] = useState(`${v.version}번째 버전으로 되돌림`);
  const [busy, setBusy] = useState(false);
  const c = v.change || {};
  const ev = learnedFrom(v);
  return (
    <Modal onClose={onClose} color={v.version === current ? 'blue' : null} label={versionTitle(v)}>
      <ModalHead title={versionTitle(v)} tags={[`${v.version}번째 버전`, when(v.at), actorName(v.actor)]} onClose={onClose} />
      <div className="settings-content">
        <div className="settings-panel">
          <section className="settings-section">
            <h4>바꾼 이유</h4>
            <p className="detail-text">{v.reason}</p>
          </section>
          {ev ? (
            <section className="settings-section">
              <h4>배운 사건</h4>
              <p className="detail-text">{evTitle(ev)}</p>
            </section>
          ) : null}
          {c.before || c.after ? (
            <section className="settings-section">
              <h4>바뀐 원칙</h4>
              {c.before ? <p className="detail-quote">이전: {ruleText(c.before) || JSON.stringify(c.before)}</p> : null}
              {c.after ? <p className="detail-quote">이후: {ruleText(c.after) || JSON.stringify(c.after)}</p> : null}
            </section>
          ) : null}
          {c.op === 'init' ? (
            <section className="settings-section">
              <h4>처음 원칙</h4>
              {rules.map((r) => <p key={r.id} className="detail-text">{ruleText(r)}</p>)}
            </section>
          ) : null}
        </div>
      </div>
      {v.version !== current ? (
        <div className="settings-footer">
          <label className="detail-field" htmlFor="rollback-reason">되돌리는 이유</label>
          <textarea id="rollback-reason" className="modal-input" rows={1} value={reason} onChange={(e) => setReason(e.target.value)} />
          <div className="modal-actions">
            <button type="button" className="modal-btn modal-btn-cancel" onClick={onClose}>취소</button>
            <button type="button" className="modal-btn modal-btn-submit" disabled={busy || !reason.trim()} onClick={async () => { setBusy(true); try { await onRollback(v.version, reason); } finally { setBusy(false); } }}>이 버전으로 되돌리기</button>
          </div>
        </div>
      ) : null}
    </Modal>
  );
}

export default function Principles() {
  const { profile, events, online, refresh } = useLive();
  const { insetLeft, setTools, registerSearch, hits, openMenu, toast } = useShell();
  const canvas = useRef(null);
  const [open, setOpen] = useState(null);
  const rules = profile?.profile?.rules || [];
  const versions = useMemo(() => [...(profile?.versions || [])].sort((a, b) => b.version - a.version), [profile]);
  const current = profile?.version;
  const evTitle = useCallback((id) => { const e = (events || []).find((x) => x.event_id === id); return e ? `${when(e.at)} ${liveTitle(e)}` : id; }, [events]);

  const nodes = useMemo(() => {
    if (online === false) return [{ id: 'offline', type: 'keyword', big: true, title: '감시 서버 꺼짐', color: 'red' }];
    if (!profile) return [];
    const ns = [{ id: 'h:rules', type: 'keyword', big: true, col: 0, title: '지금 원칙', color: null }];
    rules.forEach((r) => ns.push({ id: `r:${r.id}`, type: 'memo', col: 0, title: end(tidy(r.label)), say: r.reason ? end(tidy(r.reason)) : '', tag: r.source_event ? `배운 사건: ${evTitle(r.source_event)}` : '', color: null }));
    ns.push({ id: 'h:versions', type: 'keyword', big: true, col: 1, title: '바뀐 이력', color: null });
    versions.forEach((v) => {
      const ev = learnedFrom(v);
      ns.push({ id: `v:${v.version}`, type: 'memo', col: 1, v, meta: [`${v.version}번째 버전`, when(v.at), actorName(v.actor)], title: versionTitle(v), fact: v.reason ? end(tidy(v.reason)) : '', say: ev ? `배운 사건: ${evTitle(ev)}` : '', color: v.version === current ? 'blue' : null });
    });
    return ns;
  }, [rules, versions, current, online, evTitle]);

  const place = useCallback((ns, sizes) => {
    const out = {};
    [0, 1].forEach((c) => {
      let y = 0;
      ns.filter((n) => (n.col || 0) === c).forEach((n, k) => {
        const s = sizes[n.id] || estimate(n);
        out[n.id] = { x: c * (MEMO_W + COL_GAP * 2.5), y, w: s.w, h: s.h, col: c, row: k };
        y += s.h + (k === 0 ? 48 : 28);
      });
    });
    return out;
  }, []);

  const edges = useMemo(() => {
    const es = [];
    const vs = nodes.filter((n) => n.v);
    vs.forEach((n, i) => {
      if (i === 0) es.push({ id: `hv>${n.id}`, from: 'h:versions', to: n.id, fh: 'bottom', th: 'top' });
      else es.push({ id: `${vs[i - 1].id}>${n.id}`, from: vs[i - 1].id, to: n.id, fh: 'bottom', th: 'top', label: n.v.version + 1 === vs[i - 1].v.version && vs[i - 1].v.change?.op === 'rollback' ? '되돌림' : '' });
    });
    nodes.filter((n) => n.col === 0 && n.type === 'memo').forEach((n, i, arr) => {
      es.push({ id: `hr>${n.id}`, from: i === 0 ? 'h:rules' : arr[i - 1].id, to: n.id, fh: 'bottom', th: 'top' });
    });
    // 버전이 고친 원칙(지금도 있는 원칙만), 같은 원칙은 가장 최근 버전 1개만 잇는다
    const done = new Set();
    vs.forEach((n) => {
      const id = n.v.change?.id;
      if (!id || done.has(id) || !nodes.some((x) => x.id === `r:${id}`)) return;
      done.add(id);
      es.push({ id: `${n.id}>r:${id}`, from: n.id, to: `r:${id}`, fh: 'left', th: 'right', label: n.v.change.op === 'add' ? '더함' : '고침' });
    });
    return es;
  }, [nodes]);

  const rollback = useCallback(async (v, reason) => {
    try {
      const r = await liveApi.rollback(v, reason);
      toast(`${v}번째 버전으로 되돌렸어요.`);
      setOpen(`v:${r.version}`);
      refresh('profile');
      setTimeout(() => setOpen(null), 0);
    } catch (e) { toast(e.message, 'error'); }
  }, [toast, refresh]);

  useEffect(() => { setTools(<span className="topbar-count">{current ? `${current}번째 버전` : ''}</span>); }, [current, setTools]);
  useEffect(() => () => setTools(null), [setTools]);
  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.fact, n.say, n.meta].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);

  const openV = open?.startsWith('v:') ? versions.find((v) => `v:${v.version}` === open) : null;
  const itemMenu = (e, id) => openMenu(e, [
    { label: '자세히 보기', icon: Eye, run: () => setOpen(id) },
    ...(id.startsWith('v:') && Number(id.slice(2)) !== current ? [{ label: '이 버전으로 되돌리기', icon: RotateCcw, run: () => setOpen(id) }] : []),
  ]);
  const canvasMenu = (e) => openMenu(e, [{ label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() }]);

  return (
    <>
      <h2 className="sr-only">원칙</h2>
      <Canvas ref={canvas} nodes={nodes} edges={edges} place={place} selected={open} onOpen={(id) => (id.startsWith('v:') ? setOpen(id) : null)} onItemContext={itemMenu} onCanvasContext={canvasMenu} filters={[]} insetLeft={insetLeft} search={hits} />
      {openV ? <VersionModal v={openV} current={current} rules={rules} evTitle={evTitle} onClose={() => setOpen(null)} onRollback={rollback} /> : null}
    </>
  );
}
