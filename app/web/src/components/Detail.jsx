import { X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { principleTypes } from '../copy.js';
import { VERDICT_COLOR } from '../tokens.js';
import { argText, ask, done, end, fact, headline, say, steps, tidy, who } from '../phrases.js';
import { useStore } from '../store.jsx';
import { appliedPrinciples, fmtAt, sourceLabel } from './ui.jsx';
import { LearnedSections } from './Learned.jsx';

// KnotPad 설정 모달 문법(머리, 탭 없는 내용, 아래 단추)으로 사건 하나를 보여 준다.
// 승인 대기면 승인, 수정, 거절을 아래에 둔다. 결정은 /api/session/decide 로 그대로 보낸다

export function Modal({ onClose, children, className = '', color, label }) {
  useEffect(() => {
    const k = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', k);
    return () => window.removeEventListener('keydown', k);
  }, [onClose]);
  return (
    <div className="modal" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label={label} className={`modal-box settings-modal-box ${color ? 'has-color' : ''} ${className}`} style={color ? { '--tag-color': `var(--tag-${color})` } : undefined}>
        {children}
      </div>
    </div>
  );
}

// 날짜와 종류처럼 서로 다른 값은 쉼표로 잇지 않고 작은 꼬리표로 나눠 보여 준다
export function ModalHead({ title, sub, tags, onClose }) {
  const t = (tags || []).filter(Boolean);
  return (
    <div className="settings-header">
      <div>
        <h3>{title}</h3>
        {t.length ? <div className="modal-tags">{t.map((x, i) => <span key={i} className="modal-tag">{x}</span>)}</div> : null}
        {sub ? <p>{sub}</p> : null}
      </div>
      <button type="button" className="settings-close-btn" aria-label="닫기" onClick={onClose}><X size={18} /></button>
    </div>
  );
}

function Decide({ pending, onDone }) {
  const { decide, busy } = useStore();
  const [mode, setMode] = useState('view');
  const [args, setArgs] = useState(pending.args || {});
  const [reason, setReason] = useState('');
  useEffect(() => { setMode('view'); setArgs(pending.args || {}); setReason(''); }, [pending.event_id, pending.tool]); // eslint-disable-line
  const go = async (d) => { const s = await decide(d); if (s) onDone?.(d.type); };
  const editable = Object.entries(pending.args || {}).filter(([k, v]) => {
    if (!(typeof v === 'string' || typeof v === 'number')) return false;
    const d = pending.display?.args?.find((x) => x.name === k);
    // 제공사 코드처럼 화면용 값이 원래 값과 다른 글 인자는 고치지 않는다
    return !(d && typeof v === 'string' && d.value !== v && !/^\d+$/.test(v));
  });
  if (mode === 'edit') {
    return (
      <div className="settings-footer">
        {editable.map(([k]) => {
          const d = pending.display?.args?.find((x) => x.name === k);
          return (
            <div key={k}>
              <label className="detail-field" htmlFor={`arg-${k}`}>{d?.label || pending.params?.[k] || k}</label>
              <textarea id={`arg-${k}`} className="modal-input" rows={String(args[k] ?? '').length > 60 ? 3 : 1} value={args[k] ?? ''} onChange={(e) => setArgs({ ...args, [k]: e.target.value })} />
            </div>
          );
        })}
        <div className="modal-actions">
          <button type="button" className="modal-btn modal-btn-cancel" onClick={() => setMode('view')}>취소</button>
          <button type="button" className="modal-btn modal-btn-submit" disabled={busy} onClick={() => go({ type: 'edit', args: Object.fromEntries(Object.entries(args).filter(([k, v]) => v !== pending.args[k])) })}>고쳐서 승인</button>
        </div>
      </div>
    );
  }
  if (mode === 'reject') {
    return (
      <div className="settings-footer">
        <label className="detail-field" htmlFor="reject-reason">거절하는 이유</label>
        <textarea id="reject-reason" className="modal-input" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus />
        <div className="modal-actions">
          <button type="button" className="modal-btn modal-btn-cancel" onClick={() => setMode('view')}>취소</button>
          <button type="button" className="modal-btn modal-btn-danger" disabled={busy} onClick={() => go({ type: 'reject', message: reason })}>거절</button>
        </div>
      </div>
    );
  }
  return (
    <div className="settings-footer">
      <div className="modal-actions">
        <button type="button" className="modal-btn modal-btn-cancel" disabled={busy} onClick={() => setMode('reject')}>거절</button>
        <button type="button" className="modal-btn modal-btn-cancel" disabled={busy} onClick={() => setMode('edit')}>수정</button>
        <button type="button" className="modal-btn modal-btn-submit" disabled={busy} onClick={() => go({ type: 'approve' })}>승인</button>
      </div>
    </div>
  );
}

function Args({ list }) {
  if (!list?.length) return null;
  return (
    <dl className="detail-args">
      {list.map(([k, v]) => (
        <div key={k} style={{ display: 'contents' }}>
          <dt>{k}</dt>
          <dd>{typeof v === 'string' ? argText(v) : typeof v === 'number' ? v : JSON.stringify(v)}</dd>
        </div>
      ))}
    </dl>
  );
}
const argList = (display, args, params = {}) => (display?.length ? display.map((d) => [d.label, d.value]) : Object.entries(args || {}).map(([k, v]) => [params[k] || k, v]));

// 판정 상세(final.judgment): 위험 신호, 원칙 대조, 반대 근거, 가만히 있으면 예상 손실, 확신도, 결정 이유, 한 문장, 확인 질문
const won = (n) => `${Math.round(Number(n) || 0).toLocaleString('ko-KR')}원`;
const metText = (m) => (m === true ? '충족' : m === false ? '미충족' : '해당 없음');

function JudgmentSections({ j }) {
  if (!j || j.error) return null;
  const loss = j.expected_loss_if_silent || {};
  return (
    <>
      <section className="settings-section">
        <h4>판단 요약</h4>
        {j.user_message ? <p className="detail-text">{end(tidy(j.user_message))}</p> : null}
        <p className="detail-text">결정 이유: {end(tidy(j.decision_reason)) || '-'}</p>
        <p className="detail-text">확신도: {Math.round((Number(j.confidence) || 0) * 100)}%</p>
        {j.confirm_question ? <p className="detail-quote">확인 질문: {end(tidy(j.confirm_question))}</p> : null}
      </section>
      {j.checklist?.length ? (
        <section className="settings-section">
          <h4>판단 전에 세운 확인 항목</h4>
          <ol className="detail-steps">{j.checklist.map((c, i) => <li key={i}>{tidy(c)}</li>)}</ol>
        </section>
      ) : null}
      {j.risk_signals?.length ? (
        <section className="settings-section">
          <h4>위험 신호</h4>
          {j.risk_signals.map((r, i) => (
            <div key={i}>
              <p className="detail-text">{r.signal}: {end(tidy(Array.isArray(r.value) ? r.value.join(' 그리고 ') : r.value))}</p>
              {r.quote ? <p className="detail-quote">{tidy(r.quote)}</p> : null}
            </div>
          ))}
        </section>
      ) : null}
      {j.principle_checks?.length ? (
        <section className="settings-section">
          <h4>내 원칙 대조</h4>
          {j.principle_checks.map((c, i) => (
            <div key={i}>
              <p className="detail-text">{metText(c.met)}: {end(tidy(c.principle))}</p>
              {c.note ? <p className="detail-quote">{end(tidy(c.note))}</p> : null}
            </div>
          ))}
        </section>
      ) : null}
      {j.counter_evidence?.length ? (
        <section className="settings-section">
          <h4>알리지 않는 쪽으로 본 사실</h4>
          {j.counter_evidence.map((c, i) => <p key={i} className="detail-text">{end(tidy(c))}</p>)}
        </section>
      ) : null}
      <section className="settings-section">
        <h4>그대로 둘 때 손실</h4>
        <p className="detail-text">{loss.hours ?? 0}시간 동안 그대로 두면 예상 손실은 {won(loss.krw)}이에요.</p>
        {loss.basis ? <p className="detail-text">{end(tidy(loss.basis))}</p> : null}
      </section>
    </>
  );
}

export default function Detail({ rec, pending, onClose, onDecided }) {
  const { meta } = useStore();
  const [raw, setRaw] = useState(false);
  if (!rec) return null;
  const isPending = pending && pending.event_id === rec.event_id;
  const kind = isPending ? 'pending' : rec.final?.decision || 'silent';
  const extra = meta?.reason_labels;
  const f = rec.final || {};
  const quotes = (isPending ? pending.record?.final?.evidence_quotes : null) || f.evidence_quotes || [];
  const rules = appliedPrinciples(meta, rec.profile, rec, principleTypes(rec));
  const flow = steps(rec, extra);
  const act = rec.action;
  const spec = (meta?.actions || []).find((a) => a.name === (isPending ? pending.tool : act?.tool));
  const ev = rec.event || pending?.event || {};
  return (
    <Modal onClose={onClose} color={VERDICT_COLOR[kind]} className="wide" label={headline(rec)}>
      <ModalHead title={isPending ? ask(pending.tool, f.reason_code) : headline(rec)} tags={[fmtAt(rec.at), sourceLabel(rec.source)]} onClose={onClose} />
      <div className="settings-content">
        <div className="settings-panel">
          {isPending ? (
            <section className="settings-section">
              <h4>{headline(rec)}</h4>
              {fact(rec) ? <p className="detail-text">{fact(rec)}</p> : null}
              <p className="detail-text">{say(f.reason_code, extra)}</p>
            </section>
          ) : (
            <section className="settings-section">
              {fact(rec) ? <p className="detail-text">{fact(rec)}</p> : null}
              <p className="detail-text">{say(f.reason_code, extra)}</p>
              {act ? <p className="detail-text">{done(act)}</p> : null}
              {act?.human?.message ? <p className="detail-quote">{who(rec.profile)}이 남긴 말: {end(tidy(act.human.message))}</p> : null}
            </section>
          )}
          {isPending ? (
            <section className="settings-section">
              <h4>실행할 내용</h4>
              <Args list={argList(pending.display?.args, pending.args, spec?.params)} />
            </section>
          ) : act ? (
            <section className="settings-section">
              <h4>{act.approval === 'reject' ? '여쭸던 내용' : '실행한 내용'}</h4>
              <Args list={argList(act.display?.edited_args || act.display?.args, act.edited_args || act.requested_args, spec?.params)} />
            </section>
          ) : null}
          {quotes.length ? (
            <section className="settings-section">
              <h4>원문 인용</h4>
              {quotes.map((q, i) => <p key={i} className="detail-quote">{argText(q)}</p>)}
            </section>
          ) : null}
          <JudgmentSections j={(isPending ? pending.record?.final?.judgment : null) || f.judgment} />
          {flow.length ? (
            <section className="settings-section">
              <h4>판단 과정</h4>
              <ol className="detail-steps">{flow.map((s, i) => <li key={i}>{s}</li>)}</ol>
            </section>
          ) : null}
          {rules.length ? (
            <section className="settings-section">
              <h4>따른 내 원칙</h4>
              {rules.map((r) => <p key={r.id} className="detail-text">{end(tidy(r.text))}</p>)}
            </section>
          ) : null}
          <LearnedSections applied={[...(rec.principles_applied || []), ...(act?.principles_applied || [])]} />
          {f.draft && !isPending ? (
            <section className="settings-section">
              <h4>보낸 알림</h4>
              <p className="detail-text">{end(tidy(f.draft))}</p>
            </section>
          ) : null}
          {ev.text ? (
            <section className="settings-section">
              <button type="button" className="detail-raw-toggle" aria-expanded={raw} onClick={() => setRaw((x) => !x)}>{raw ? '원문 접기' : '원문 보기'}</button>
              {raw ? <p className="detail-raw">{ev.text}</p> : null}
            </section>
          ) : null}
        </div>
      </div>
      {isPending ? <Decide pending={pending} onDone={onDecided} /> : null}
    </Modal>
  );
}
