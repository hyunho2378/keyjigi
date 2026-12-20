import { Eye, Maximize } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useShell } from '../App.jsx';
import { learningApi } from '../api.js';
import Canvas from '../canvas/Canvas.jsx';
import { COL_GAP, MEMO_W, estimate } from '../canvas/layout.js';
import { Modal, ModalHead } from '../components/Detail.jsx';
import { fmtAt } from '../components/ui.jsx';
import { end, tidy } from '../phrases.js';

// 배운 것: 같은 사건을 학습 전(왼쪽)과 학습 후(가운데)에 나란히 두고, 오른쪽에 거절과 수정에서 생긴 원칙을 둔다.
// 원칙이 생긴 사건에서 원칙으로, 원칙에서 그 원칙을 따른 사건으로 선을 잇는다.
const won = (n) => `${Number(n).toLocaleString('ko-KR')}원`;
const usd = (n) => `${Number(n).toFixed(2)}달러`;
const ASKED = { revoke_key: '키 폐기를 여쭸어요.', set_spend_limit: '한도 낮추기를 여쭸어요.', create_pr: 'PR 올리기를 여쭸어요.', hold: '지켜봤어요.', silent: '조용히 넘겼어요.', act: '바로 알렸어요.' };
const ANSWER = { reject: '거절했어요.', edit: '고쳐서 승인했어요.', approve: '승인했어요.' };
const TITLE = { key_inventory: '키 목록을 읽었어요.', calendar: '일정을 읽었어요.' };
const FEEDBACK = { reject: '거절에서 배움', edit: '수정에서 배움' };
// 원칙을 만든 사용자 행동: 거절이면 거절한 이유, 수정이면 고친 이유
const WHY = { reject: '거절한 이유', edit: '고친 이유' };
// usd 값은 '달러'로 끝나 받침이 없다
const ga = (x) => `${x}가`;
const reul = (x) => `${x}를`;

function eventTitle(ev) {
  if (!ev) return '';
  if (ev.source === 'usage_snapshot' && ev.key_id) return `${ev.key_id}에서 1시간에 ${won(ev.hour_cost_krw)}이 나갔어요.`;
  return TITLE[ev.source] || ev.source;
}

function side(row, t, ev, nim) {
  const got = row[t];
  const appr = row[`${t}_approval`];
  const ok = row[`${t}_ok`];
  const id = `${t === 'before' ? 'b' : 'a'}:${row.event_id}`;
  if (got === 'silent') return { id, ev: row.event_id, t, type: 'keyword', title: eventTitle(ev), color: null };
  const rules = t === 'after' ? row.principles || [] : [];
  return {
    id, ev: row.event_id, t, type: 'memo', meta: fmtAt(ev?.at), title: eventTitle(ev),
    fact: ASKED[got] || end(got), say: ANSWER[appr] ? `${nim}이 ${ANSWER[appr]}` : '',
    tag: rules.length ? `배운 원칙 ${rules.length}개를 따랐어요.` : '',
    color: ok ? 'green' : 'red',
  };
}

export default function Learning() {
  const { insetLeft, setTools, registerSearch, hits, openMenu, toast } = useShell();
  const canvas = useRef(null);
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(null);
  useEffect(() => { learningApi.get().then(setData).catch((e) => toast(e.message, 'error')); }, [toast]);

  const s = data?.summary;
  const nim = `${data?.user || '사용자'} 님`;
  const evs = data?.events || {};
  const rules = useMemo(() => data?.principles?.principles || [], [data]);
  const rows = useMemo(() => [...(s?.rows || [])].sort((a, b) => String(evs[a.event_id]?.at).localeCompare(String(evs[b.event_id]?.at))), [s, evs]);

  const nodes = useMemo(() => {
    if (!data) return [];
    if (!data.available) return [{ id: 'none', type: 'keyword', big: true, title: '학습 기록 없음', color: null, col: 0 }];
    const ns = [
      { id: 'h:before', type: 'keyword', big: true, col: 0, title: '학습 전', color: null },
      { id: 'h:after', type: 'keyword', big: true, col: 1, title: '학습 후', color: null },
      { id: 'h:rules', type: 'keyword', big: true, col: 2, title: '배운 원칙', color: null },
    ];
    rows.forEach((r) => { ns.push({ ...side(r, 'before', evs[r.event_id], nim), col: 0 }); ns.push({ ...side(r, 'after', evs[r.event_id], nim), col: 1 }); });
    const b = s.before; const a = s.after;
    ns.push({ id: 'result', type: 'memo', col: 2, meta: '학습 결과', say: `오경보가 ${b.false_alarms}건에서 ${a.false_alarms}건으로 줄었어요.`, color: null });
    const ub = data.usage?.before; const ua = data.usage?.after;
    if (ub && ua) {
      const refl = ua.by_stage?.reflect?.cost_usd;
      ns.push({
        id: 'cost', type: 'memo', col: 2, meta: '비용 장부',
        fact: `학습 전 재생에 ${ga(usd(ub.cost_usd))} 들었고 학습 후 재생에 ${ga(usd(ua.cost_usd))} 들었어요.`,
        say: [refl ? `원칙을 배우는 데 ${ga(usd(refl))} 들었어요.` : '', ua.budget ? `전체 상한 ${usd(ua.budget.total_cap_usd)} 중 ${reul(usd(ua.budget.total_spent_after_usd))} 썼어요.` : ''].filter(Boolean).join(' '),
        color: null,
      });
    }
    rules.forEach((r) => ns.push({
      id: `r:${r.rule_id}`, rule: r, type: 'memo', col: 2, meta: `${r.source_event} ${FEEDBACK[r.feedback?.kind] || ''}`.trim(),
      title: r.text, say: r.feedback?.reason ? `${nim}이 ${WHY[r.feedback?.kind] || '알려 준 이유'}: ${end(tidy(r.feedback.reason))}` : '', color: 'purple',
    }));
    return ns;
  }, [data, rows, evs, rules, s, nim]);

  const place = useCallback((ns, sizes) => {
    const out = {};
    const size = (n) => sizes[n.id] || estimate(n);
    const X = (c) => c * (MEMO_W + COL_GAP * 1.6);
    let y = 0;
    ['h:before', 'h:after', 'h:rules'].forEach((id, c) => { const n = ns.find((x) => x.id === id); if (n) out[id] = { x: X(c), y: 0, ...(() => { const z = size(n); return { w: z.w, h: z.h }; })(), col: c, row: 0 }; });
    y = 56 + 40;
    const rowY = {};
    const evIds = [...new Set(ns.filter((n) => n.ev).map((n) => n.ev))];
    evIds.forEach((ev, k) => {
      const pair = ns.filter((n) => n.ev === ev);
      const h = Math.max(...pair.map((n) => size(n).h));
      rowY[ev] = y;
      pair.forEach((n) => { const z = size(n); out[n.id] = { x: X(n.t === 'before' ? 0 : 1), y, w: z.w, h: z.h, col: n.t === 'before' ? 0 : 1, row: k + 1 }; });
      y += h + 28;
    });
    let y2 = 96;
    ns.filter((n) => n.col === 2 && !n.id.startsWith('h:')).forEach((n, k) => {
      const z = size(n);
      const want = n.rule ? Math.max(y2, rowY[n.rule.source_event] ?? y2) : y2;
      out[n.id] = { x: X(2), y: want, w: z.w, h: z.h, col: 2, row: k + 1 };
      y2 = want + z.h + 28;
    });
    ns.filter((n) => !out[n.id]).forEach((n) => { const z = size(n); out[n.id] = { x: 0, y: 0, w: z.w, h: z.h, col: 0, row: 0 }; });
    return out;
  }, []);

  const edges = useMemo(() => {
    const es = [];
    rows.forEach((r) => {
      const changed = r.before !== r.after || r.before_approval !== r.after_approval;
      es.push({ id: `b>a:${r.event_id}`, from: `b:${r.event_id}`, to: `a:${r.event_id}`, fh: 'right', th: 'left', label: changed ? '학습 뒤 바뀜' : '' });
    });
    rules.forEach((r) => {
      if (nodes.some((n) => n.id === `a:${r.source_event}`)) es.push({ id: `src>${r.rule_id}`, from: `a:${r.source_event}`, to: `r:${r.rule_id}`, fh: 'right', th: 'left', label: FEEDBACK[r.feedback?.kind] || '배움' });
    });
    rows.forEach((r) => (r.principles || []).forEach((rid) => {
      const rule = rules.find((x) => x.rule_id === rid);
      if (rule && rule.source_event !== r.event_id) es.push({ id: `${rid}>${r.event_id}`, from: `r:${rid}`, to: `a:${r.event_id}`, fh: 'left', th: 'right', label: '원칙 적용' });
    }));
    return es;
  }, [rows, rules, nodes]);

  useEffect(() => {
    setTools(<span className="topbar-count">{data?.mode === 'claude' ? 'Claude 재생' : data?.mode === 'offline' ? '오프라인 재생' : ''}</span>);
  }, [data, setTools]);
  useEffect(() => () => setTools(null), [setTools]);
  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.fact, n.say, n.meta, n.tag].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);

  const cur = nodes.find((n) => n.id === open);
  const row = cur?.ev ? rows.find((r) => r.event_id === cur.ev) : null;
  const canvasMenu = (e) => openMenu(e, [{ label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() }]);
  const itemMenu = (e, id) => openMenu(e, [{ label: '자세히 보기', icon: Eye, run: () => setOpen(id) }]);

  return (
    <>
      <h2 className="sr-only">배운 원칙</h2>
      <Canvas ref={canvas} nodes={nodes} edges={edges} place={place} selected={open} onOpen={(id) => (id.startsWith('h:') ? null : setOpen(id))} onItemContext={itemMenu} onCanvasContext={canvasMenu} filters={[{ value: 'green', label: '원한 판단' }, { value: 'red', label: '오경보' }, { value: 'purple', label: '배운 원칙' }, { value: 'none', label: '조용히 넘김' }]} insetLeft={insetLeft} search={hits} />
      {row ? (
        <Modal onClose={() => setOpen(null)} color={cur.color} label={cur.title}>
          <ModalHead title={eventTitle(evs[row.event_id])} tags={[fmtAt(evs[row.event_id]?.at), row.event_id]} onClose={() => setOpen(null)} />
          <div className="settings-content">
            <div className="settings-panel">
              <section className="settings-section">
                <h4>{nim}이 원한 판단</h4>
                <p className="detail-text">{ASKED[row.expected] || end(row.expected)}</p>
                <p className="detail-quote">{end(tidy(row.why))}</p>
              </section>
              <section className="settings-section">
                <h4>학습 전</h4>
                <p className="detail-text">{ASKED[row.before] || end(row.before)}</p>
                {ANSWER[row.before_approval] ? <p className="detail-text">{nim}이 {ANSWER[row.before_approval]}</p> : null}
              </section>
              <section className="settings-section">
                <h4>학습 후</h4>
                <p className="detail-text">{ASKED[row.after] || end(row.after)}</p>
                {ANSWER[row.after_approval] ? <p className="detail-text">{nim}이 {ANSWER[row.after_approval]}</p> : null}
              </section>
              {(row.principles || []).length ? (
                <section className="settings-section">
                  <h4>이번에 따른 배운 원칙</h4>
                  {row.principles.map((rid) => <p key={rid} className="detail-text">{rules.find((x) => x.rule_id === rid)?.text || rid}</p>)}
                </section>
              ) : null}
              {rules.filter((r) => r.source_event === row.event_id).length ? (
                <section className="settings-section">
                  <h4>이 일로 키지기가 새로 배운 원칙</h4>
                  {rules.filter((r) => r.source_event === row.event_id).map((r) => <p key={r.rule_id} className="detail-text">{r.text}</p>)}
                </section>
              ) : null}
            </div>
          </div>
        </Modal>
      ) : null}
      {cur?.rule ? (
        <Modal onClose={() => setOpen(null)} color="purple" label={cur.rule.text}>
          <ModalHead title={`${nim}의 ${cur.rule.feedback?.kind === 'edit' ? '수정' : '거절'}에서 배운 원칙`} tags={[fmtAt(cur.rule.created_at), cur.rule.source_event]} onClose={() => setOpen(null)} />
          <div className="settings-content">
            <div className="settings-panel">
              <section className="settings-section">
                <h4>키지기가 새로 배운 원칙</h4>
                <p className="detail-text">{cur.rule.text}</p>
              </section>
              {cur.rule.feedback?.reason ? (
                <section className="settings-section">
                  <h4>{nim}이 {WHY[cur.rule.feedback?.kind] || '알려 준 이유'}</h4>
                  <p className="detail-quote">{end(tidy(cur.rule.feedback.reason))}</p>
                </section>
              ) : null}
              {cur.rule.until ? (
                <section className="settings-section">
                  <h4>적용 기간</h4>
                  <p className="detail-text">{String(cur.rule.until).slice(0, 4)}. {fmtAt(cur.rule.until)}까지 적용해요.</p>
                </section>
              ) : null}
            </div>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
