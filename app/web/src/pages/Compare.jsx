import { Eye, Maximize, SlidersHorizontal } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api.js';
import { useShell } from '../App.jsx';
import Canvas from '../canvas/Canvas.jsx';
import { COL_GAP, MEMO_W, ROW_GAP, estimate } from '../canvas/layout.js';
import { VERDICT_FILTERS, recNode } from '../canvas/nodes.js';
import Detail, { Modal, ModalHead } from '../components/Detail.jsx';
import { runSetName, useRunMode } from '../components/Settings.jsx';
import { profileShort } from '../components/ui.jsx';
import { useStore } from '../store.jsx';

const I18 = { size: 18, strokeWidth: 2 };
const PRESETS = [5000, 10000, 30000, 50000, 100000];
const won = (n) => {
  const man = Math.floor(n / 10000);
  const cheon = Math.floor((n % 10000) / 1000);
  return [man ? `${man}만` : '', cheon ? `${cheon}천` : ''].filter(Boolean).join(' ') + '원';
};
function baseOf(p) {
  const b = p?.budget || {};
  return { krw: Math.round((b.max_budget_krw || 50000) * (b.immediate_ratio ?? 0.2)), risk: p?.risk || 'normal' };
}

// 두 사람의 판정이 갈린 사건을 짝으로 놓는다. 원칙을 바꿔 다시 재생하면 그 결과 짝이 아래에 붙는다
const GROUPS = 3;
function placePairs(nodes, sizes) {
  const pairs = [];
  for (let i = 0; i < nodes.length; i += 2) pairs.push([nodes[i], nodes[i + 1]]);
  const out = {};
  let y = 0;
  let row = 0;
  let section = pairs[0]?.[0]?.section;
  for (let i = 0; i < pairs.length; i += 0) {
    if (pairs[i][0].section !== section) { section = pairs[i][0].section; y += 96; }
    const rowPairs = [];
    while (rowPairs.length < GROUPS && i < pairs.length && pairs[i][0].section === section) rowPairs.push(pairs[i++]);
    let h = 0;
    rowPairs.forEach(([a, b], g) => {
      const x = g * (2 * MEMO_W + COL_GAP + 160);
      const sa = sizes[a.id] || estimate(a);
      const sb = sizes[b.id] || estimate(b);
      out[a.id] = { x, y, w: sa.w, h: sa.h };
      out[b.id] = { x: x + MEMO_W + COL_GAP, y, w: sb.w, h: sb.h };
      h = Math.max(h, sa.h, sb.h);
    });
    y += h + ROW_GAP;
    row += 1;
  }
  return out;
}

function WhatIf({ onClose, onResult, mode }) {
  const { meta, session } = useStore();
  const ids = Object.keys(meta?.profiles || {});
  const [pid, setPid] = useState(session?.profile || ids[0]);
  const base = baseOf(meta?.profiles?.[pid]);
  const [krw, setKrw] = useState(base.krw);
  const [risk, setRisk] = useState(base.risk);
  const [job, setJob] = useState(null);
  const timer = useRef(null);
  useEffect(() => { const b = baseOf(meta?.profiles?.[pid]); setKrw(b.krw); setRisk(b.risk); }, [pid, meta]);
  useEffect(() => () => clearTimeout(timer.current), []);
  const finish = (s) => { setJob(s); if (s.status === 'done') onResult(s, pid); };
  const poll = async (id) => {
    try {
      const s = await api.whatifState(id);
      if (s.status !== 'running') { finish(s); return; }
      setJob(s);
    } catch {
      // out/ 을 다시 쓰는 중이면 잠깐 못 읽을 수 있다. 다음 차례에 다시 읽는다
    }
    timer.current = setTimeout(() => poll(id), 600);
  };
  const run = async () => {
    clearTimeout(timer.current);
    const body = { profile: pid, mode, risk };
    if (krw !== base.krw) body.budget_hour_krw = krw;
    const s = await api.whatif(body);
    if (s.status === 'running') { setJob(s); timer.current = setTimeout(() => poll(s.id), 200); } else finish(s);
  };
  const running = job?.status === 'running';
  const opt = (value, cur, set, label) => (
    <button key={String(value)} type="button" role="radio" aria-checked={cur === value} className={`settings-option-btn ${cur === value ? 'active' : ''}`} onClick={() => set(value)}>{label}</button>
  );
  return (
    <Modal onClose={onClose} label="원칙 한 줄 바꾸기">
      <ModalHead title="원칙 한 줄 바꾸기" sub={runSetName(meta, mode)} onClose={onClose} />
      <div className="settings-content">
        <div className="settings-panel">
          <section className="settings-section">
            <h4>누구의 원칙</h4>
            <div className="settings-option-group" role="radiogroup" aria-label="프로필">{ids.map((id) => opt(id, pid, setPid, profileShort(meta.profiles[id], id)))}</div>
          </section>
          <section className="settings-section">
            <h4>새벽에도 깨우는 1시간 금액 기준</h4>
            <input type="text" inputMode="numeric" className="modal-input" aria-label="깨우는 기준 금액(원)" value={`${krw.toLocaleString('ko-KR')}원`} onChange={(e) => setKrw(Number(e.target.value.replace(/[^0-9]/g, '')) || 0)} />
            <div className="settings-option-group" role="radiogroup" aria-label="금액">{PRESETS.map((v) => opt(v, krw, setKrw, won(v)))}</div>
          </section>
          <section className="settings-section">
            <h4>위험 성향</h4>
            <div className="settings-option-group" role="radiogroup" aria-label="위험 성향">{[['normal', '보통'], ['cautious', '조심']].map(([v, l]) => opt(v, risk, setRisk, l))}</div>
          </section>
        </div>
      </div>
      <div className="settings-footer">
        <div className="modal-actions" style={{ alignItems: 'center' }}>
          <span className="settings-description" aria-live="polite" style={{ margin: '0 auto 0 0' }}>
            {running ? `다시 재생하는 중 ${job.done}/${job.total || 0}` : job?.status === 'error' ? job.error : ''}
          </span>
          <button type="button" className="modal-btn modal-btn-cancel" onClick={onClose}>닫기</button>
          <button type="button" className="modal-btn modal-btn-submit" disabled={running || krw < 1000} onClick={run}>다시 재생</button>
        </div>
      </div>
    </Modal>
  );
}

export default function Compare() {
  const { meta } = useStore();
  const { insetLeft, setTools, registerSearch, hits, openMenu, toast } = useShell();
  const mode = useRunMode();
  const canvas = useRef(null);
  const [data, setData] = useState(null);
  const [what, setWhat] = useState(false);
  const [result, setResult] = useState(null);
  const [open, setOpen] = useState(null);
  const [follow, setFollow] = useState(null);
  useEffect(() => { if (mode) api.compare(mode).then(setData); }, [mode]);
  const extra = meta?.reason_labels;
  const name = (id) => profileShort(meta?.profiles?.[id], id);

  const { nodes, edges, recs } = useMemo(() => {
    const ns = [];
    const es = [];
    const rs = {};
    const add = (key, r, rec, tag, section) => {
      const full = { ...rec, event_id: r.event_id, at: r.event?.at, event: r.event, profile: tag.pid };
      rs[key] = full;
      ns.push({ ...recNode(full, { extra, id: key, quietSilent: false }), tag: tag.text, section });
    };
    (data?.rows || []).filter((r) => r.changed).forEach((r) => {
      add(`A:${r.event_id}`, r, r.A, { pid: 'A', text: name('A') }, 'cmp');
      add(`B:${r.event_id}`, r, r.B, { pid: 'B', text: name('B') }, 'cmp');
      es.push({ id: `cmp:${r.event_id}`, from: `A:${r.event_id}`, to: `B:${r.event_id}`, fh: 'right', th: 'left', label: '같은 사건' });
    });
    (result?.rows || []).forEach((r) => {
      add(`W0:${r.event_id}`, r, r.before, { pid: result.pid, text: `${name(result.pid)} 지금 원칙` }, 'what');
      add(`W1:${r.event_id}`, r, r.after, { pid: result.pid, text: `${name(result.pid)} 바꾼 원칙` }, 'what');
      es.push({ id: `w:${r.event_id}`, from: `W0:${r.event_id}`, to: `W1:${r.event_id}`, fh: 'right', th: 'left', label: '원칙을 바꾸면' });
    });
    return { nodes: ns, edges: es, recs: rs };
  }, [data, result, extra, meta]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.fact, n.say, n.tag].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);
  useEffect(() => {
    setTools(
      <>
        <span className="topbar-count">{runSetName(meta, mode)}</span>
        <button type="button" className="topbar-btn" title="원칙 한 줄 바꾸기" aria-label="원칙 한 줄 바꾸기" onClick={() => setWhat(true)}><SlidersHorizontal size={18} /></button>
      </>,
    );
  }, [meta, mode, setTools]);
  useEffect(() => () => setTools(null), [setTools]);

  const onResult = (s, pid) => {
    setWhat(false);
    setResult({ ...s, pid });
    toast(s.rows.length ? `판정이 바뀐 사건 ${s.rows.length}건을 ${s.elapsed_s}초 만에 찾았어요.` : `${s.elapsed_s}초 동안 다시 재생했는데 바뀐 판정이 없어요.`);
    if (s.rows.length) setTimeout(() => setFollow(`W0:${s.rows[0].event_id}`), 80);
  };

  return (
    <>
      <Canvas
        ref={canvas}
        nodes={nodes}
        edges={edges}
        place={placePairs}
        selected={open}
        onOpen={setOpen}
        onItemContext={(e, id) => openMenu(e, [{ label: '자세히 보기', icon: Eye, run: () => setOpen(id) }])}
        onCanvasContext={(e) => openMenu(e, [
          { label: '원칙 한 줄 바꾸기', icon: SlidersHorizontal, run: () => setWhat(true) },
          { label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() },
        ])}
        filters={VERDICT_FILTERS}
        insetLeft={insetLeft}
        follow={follow}
        search={hits}
      />
      {what ? <WhatIf mode={mode} onClose={() => setWhat(false)} onResult={onResult} /> : null}
      {open && recs[open] ? <Detail rec={recs[open]} onClose={() => setOpen(null)} /> : null}
    </>
  );
}
