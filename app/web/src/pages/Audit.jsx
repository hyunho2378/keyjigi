import { Maximize } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useShell } from '../App.jsx';
import Canvas from '../canvas/Canvas.jsx';
import { COL_GAP, MEMO_W, estimate } from '../canvas/layout.js';
import { Modal, ModalHead } from '../components/Detail.jsx';
import { AUDIT_COLOR, actorName, approvalTitle, auditTitle, liveTitle, when } from '../livePhrases.js';
import { end, tidy } from '../phrases.js';
import { useLive } from '../live.jsx';
import { CONNECTOR } from '../livePhrases.js';

// 감사: 맨 앞에 해시 사슬 검증 결과, 그 뒤로 기록이 시각 순서대로 앞 기록의 해시를 품고 이어진다
const FILTERS = [
  { value: 'red', label: '실행한 행동' },
  { value: 'blue', label: '승인 요청' },
  { value: 'yellow', label: '거절과 막음' },
  { value: 'purple', label: '원칙 변경' },
  { value: 'none', label: '감시 기록' },
];

export default function Audit() {
  const { audit, events, approvals, online } = useLive();
  const { insetLeft, setTools, registerSearch, hits, openMenu } = useShell();
  const canvas = useRef(null);
  const [open, setOpen] = useState(null);
  const chain = audit?.chain;
  const rows = useMemo(() => [...(audit?.rows || [])].sort((a, b) => a.id - b.id), [audit]);
  const evBy = useMemo(() => Object.fromEntries((events || []).map((e) => [e.event_id, e])), [events]);
  const aprBy = useMemo(() => Object.fromEntries((approvals || []).map((a) => [a.id, a])), [approvals]);

  const target = useCallback((r) => {
    const d = r.detail || {};
    if (r.action.startsWith('approval.') && aprBy[r.target]) return approvalTitle({ ...aprBy[r.target], status: 'x' });
    if (d.event_id && evBy[d.event_id]) return liveTitle(evBy[d.event_id]);
    if (r.action === 'source.poll') return CONNECTOR[r.target] || r.target;
    if (r.action === 'profile.change') return d.reason ? end(tidy(d.reason)) : '';
    return '';
  }, [aprBy, evBy]);

  const nodes = useMemo(() => {
    if (online === false) return [{ id: 'offline', type: 'keyword', big: true, title: '감시 서버 꺼짐', color: 'red', at: '' }];
    if (!chain) return [];
    const head = { id: 'chain', type: 'keyword', big: true, at: rows[0]?.at || '', issue: 'chain', title: chain.ok ? '기록 사슬이 이어져 있어요.' : `${chain.broken_at || ''} 번째 기록에서 사슬이 끊겼어요.`.trim(), color: chain.ok ? 'green' : 'red' };
    return [head, ...rows.map((r) => ({
      id: `a:${r.id}`, row: r, at: r.at, issue: 'chain', type: 'memo',
      meta: [when(r.at), actorName(r.actor)], title: auditTitle(r), fact: target(r), tag: `해시 ${String(r.hash).slice(0, 8)}`,
      color: AUDIT_COLOR[r.action] || null,
    }))];
  }, [chain, rows, online, target]);

  // 6건씩 세로 줄로 접어 놓는다. 시각 순서는 위에서 아래, 왼쪽에서 오른쪽
  const place = useCallback((ns, sizes) => {
    const [head, ...rest] = ns;
    const out = {};
    const PER = 6;
    let y = 0;
    rest.forEach((n, i) => {
      const col = Math.floor(i / PER);
      const row = i % PER;
      if (row === 0) y = 0;
      const s = sizes[n.id] || estimate(n);
      out[n.id] = { x: col * (MEMO_W + COL_GAP), y, w: s.w, h: s.h, col, row };
      y += s.h + 32;
    });
    if (head) {
      const s = sizes[head.id] || { w: 300, h: 56 };
      out[head.id] = { x: -(s.w + COL_GAP), y: 0, w: s.w, h: s.h, col: -1, row: 0 };
    }
    return out;
  }, []);

  const edges = useMemo(() => {
    const placed = place(nodes, {});
    const es = [];
    for (let i = 1; i < nodes.length; i += 1) {
      const p = nodes[i - 1]; const n = nodes[i];
      const a = placed[p.id]; const b = placed[n.id];
      if (!a || !b) continue;
      const same = a.col === b.col;
      es.push({ id: `${p.id}>${n.id}`, from: p.id, to: n.id, fh: same ? 'bottom' : 'right', th: same ? 'top' : (i === 1 ? 'left' : 'top'), label: i === 1 ? '해시 사슬' : '' });
    }
    return es;
  }, [nodes, place]);

  useEffect(() => { setTools(<span className="topbar-count">{chain ? (chain.ok ? '검증 통과' : '검증 실패') : ''}</span>); }, [chain, setTools]);
  useEffect(() => () => setTools(null), [setTools]);
  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.fact, n.meta].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);

  const cur = open?.startsWith('a:') ? rows.find((r) => `a:${r.id}` === open) : null;
  const canvasMenu = (e) => openMenu(e, [{ label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() }]);

  return (
    <>
      <h2 className="sr-only">감사</h2>
      <Canvas ref={canvas} nodes={nodes} edges={edges} place={place} selected={open} onOpen={setOpen} onCanvasContext={canvasMenu} filters={FILTERS} insetLeft={insetLeft} search={hits} />
      {cur ? (
        <Modal onClose={() => setOpen(null)} color={AUDIT_COLOR[cur.action] || null} label={auditTitle(cur)}>
          <ModalHead title={auditTitle(cur)} tags={[when(cur.at), actorName(cur.actor)]} onClose={() => setOpen(null)} />
          <div className="settings-content">
            <div className="settings-panel">
              {target(cur) ? <section className="settings-section"><p className="detail-text">{target(cur)}</p></section> : null}
              <section className="settings-section">
                <h4>해시</h4>
                <dl className="detail-args">
                  <dt>이 기록</dt><dd className="mono">{cur.hash}</dd>
                  <dt>앞 기록</dt><dd className="mono">{cur.prev_hash}</dd>
                </dl>
              </section>
            </div>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
