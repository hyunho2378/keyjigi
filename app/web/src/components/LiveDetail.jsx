import { useEffect, useMemo, useState } from 'react';
import { liveApi } from '../api.js';
import { VERDICT_COLOR } from '../tokens.js';
import { approvalSay, approvalTitle, liveFact, liveSay, liveTitle, when } from '../livePhrases.js';
import { argText, end, steps, tidy, who } from '../phrases.js';
import { useLive } from '../live.jsx';
import { Modal, ModalHead } from './Detail.jsx';
import { LearnedSections } from './Learned.jsx';

// 실시간 사건 1건과 그 승인 요청. 승인, 수정, 거절은 Idempotency-Key 를 붙여 감시 API 로 보낸다
const newKey = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`);

function LiveDecide({ approval, onDone }) {
  const [mode, setMode] = useState('view');
  const [args, setArgs] = useState(approval.args || {});
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  // 같은 결정을 다시 눌러도 1번만 처리되게 결정 종류마다 키를 1개 둔다
  const keys = useMemo(() => ({ approve: newKey(), edit: newKey(), reject: newKey() }), [approval.id]); // eslint-disable-line
  const fields = (approval.display?.args || []).filter((d) => typeof approval.args?.[d.name] === 'string' && d.value === approval.args[d.name]);
  const go = async (kind, body) => {
    setBusy(true); setErr('');
    try {
      const r = await liveApi.decide(approval.id, kind, { ...body, actor: 'user' }, keys[kind]);
      onDone?.(kind, r);
    } catch (e) {
      setErr(e.message);
    } finally { setBusy(false); }
  };
  if (mode === 'edit') {
    return (
      <div className="settings-footer">
        {fields.map((d) => (
          <div key={d.name}>
            <label className="detail-field" htmlFor={`live-arg-${d.name}`}>{d.label}</label>
            <textarea id={`live-arg-${d.name}`} className="modal-input" rows={String(args[d.name] ?? '').length > 60 ? 3 : 1} value={args[d.name] ?? ''} onChange={(e) => setArgs({ ...args, [d.name]: e.target.value })} />
          </div>
        ))}
        {err ? <p className="detail-text detail-error">{err}</p> : null}
        <div className="modal-actions">
          <button type="button" className="modal-btn modal-btn-cancel" onClick={() => setMode('view')}>취소</button>
          <button type="button" className="modal-btn modal-btn-submit" disabled={busy} onClick={() => go('edit', { args: Object.fromEntries(Object.entries(args).filter(([k, v]) => v !== approval.args[k])) })}>고쳐서 승인</button>
        </div>
      </div>
    );
  }
  if (mode === 'reject') {
    return (
      <div className="settings-footer">
        <label className="detail-field" htmlFor="live-reject-reason">거절하는 이유</label>
        <textarea id="live-reject-reason" className="modal-input" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus />
        {err ? <p className="detail-text detail-error">{err}</p> : null}
        <div className="modal-actions">
          <button type="button" className="modal-btn modal-btn-cancel" onClick={() => setMode('view')}>취소</button>
          <button type="button" className="modal-btn modal-btn-danger" disabled={busy} onClick={() => go('reject', { message: reason })}>거절</button>
        </div>
      </div>
    );
  }
  return (
    <div className="settings-footer">
      {err ? <p className="detail-text detail-error">{err}</p> : null}
      <div className="modal-actions">
        <button type="button" className="modal-btn modal-btn-cancel" disabled={busy} onClick={() => setMode('reject')}>거절</button>
        {fields.length ? <button type="button" className="modal-btn modal-btn-cancel" disabled={busy} onClick={() => setMode('edit')}>수정</button> : null}
        <button type="button" className="modal-btn modal-btn-submit" disabled={busy} onClick={() => go('approve', {})}>승인</button>
      </div>
    </div>
  );
}

function Args({ list }) {
  if (!list?.length) return null;
  return (
    <dl className="detail-args">
      {list.map((d) => (
        <div key={d.name} style={{ display: 'contents' }}>
          <dt>{d.label}</dt>
          <dd>{argText(String(d.value))}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function LiveDetail({ eventId, approvalId, onClose, onDecided }) {
  const { events, approvals, learned } = useLive();
  const [rec, setRec] = useState(null);
  const apr = (approvals || []).find((a) => (approvalId ? a.id === approvalId : a.event_id === eventId));
  const evId = eventId || apr?.event_id;
  const brief = (events || []).find((e) => e.event_id === evId) || (rec ? { ...rec, decision: rec.final?.decision, reason_code: rec.final?.reason_code, summary: rec.input?.summary } : null);
  useEffect(() => {
    let off = false;
    if (evId) liveApi.event(evId).then((r) => { if (!off) setRec(r); }).catch(() => {});
    return () => { off = true; };
  }, [evId]);
  const pending = apr?.status === 'pending';
  const kind = pending ? 'pending' : brief?.decision || rec?.final?.decision || 'silent';
  const title = tidy(pending ? approvalTitle(apr) : brief ? liveTitle(brief) : '');
  const quotes = rec?.final?.evidence_quotes || apr?.evidence || [];
  const flow = rec ? steps(rec) : [];
  const draft = rec?.final?.draft || apr?.draft;
  const fact = brief ? liveFact(brief) : '';
  return (
    <Modal onClose={onClose} color={VERDICT_COLOR[kind]} className="wide" label={title}>
      <ModalHead title={title} tags={[when(brief?.at || apr?.created_at)]} sub={brief && liveTitle(brief) !== title ? liveTitle(brief) : ''} onClose={onClose} />
      <div className="settings-content">
        <div className="settings-panel">
          <section className="settings-section">
            {fact ? <p className="detail-text">{fact}</p> : null}
            {brief ? <p className="detail-text">{liveSay(brief)}</p> : null}
            {apr && !pending ? <p className="detail-text">{approvalSay(apr)}</p> : null}
            {apr?.decision?.message ? <p className="detail-quote">{who()}이 남긴 말: {end(tidy(apr.decision.message))}</p> : null}
          </section>
          {apr ? (
            <section className="settings-section">
              <h4>{pending ? '실행할 내용' : apr.status === 'rejected' ? '여쭸던 내용' : '실행한 내용'}</h4>
              <Args list={apr.display?.args} />
            </section>
          ) : null}
          {quotes.length ? (
            <section className="settings-section">
              <h4>원문 인용</h4>
              {quotes.map((q, i) => <p key={i} className="detail-quote">{argText(q)}</p>)}
            </section>
          ) : null}
          {flow.length ? (
            <section className="settings-section">
              <h4>판단 과정</h4>
              <ol className="detail-steps">{flow.map((s, i) => <li key={i}>{s}</li>)}</ol>
            </section>
          ) : null}
          <LearnedSections
            here={(rec?.learned_here?.length ? rec.learned_here : (brief?.learned_here || []).map((id) => (learned || []).find((p) => p.rule_id === id) || { rule_id: id }))}
            applied={[...(rec?.principles_applied || []), ...(rec?.action?.principles_applied || [])].length ? [...(rec?.principles_applied || []), ...(rec?.action?.principles_applied || [])] : brief?.principles_applied || []}
          />
          {draft ? (
            <section className="settings-section">
              <h4>보낸 알림</h4>
              <p className="detail-text">{end(tidy(draft))}</p>
            </section>
          ) : null}
        </div>
      </div>
      {pending ? <LiveDecide approval={apr} onDone={onDecided} /> : null}
    </Modal>
  );
}
