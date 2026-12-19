import { AlertTriangle, ChevronRight, Clock, Minus, Pause } from 'lucide-react';
import { DECISION, SOURCE, label } from '../copy.js';

// 판정 칩: 레퍼런스 chip 문법(작은 면, 글자 색으로 상태). 행동은 빨강, 승인 대기는 파랑, 나머지는 무채색
const CHIP = { act: 'error', pending: 'accent', ask: 'accent', hold: 'strong', silent: '' };
const GLYPH = { act: AlertTriangle, pending: Clock, ask: Clock, hold: Pause, silent: Minus };
export const TONE = { act: 'bad', pending: 'good', ask: 'good', hold: '', silent: '' };

export function Chip({ kind, children }) {
  const Icon = GLYPH[kind] || Minus;
  return <span className={`chip ${CHIP[kind] ?? ''}`}><Icon aria-hidden />{children || DECISION[kind] || kind}</span>;
}
export const Badge = Chip;
export function Glyph({ kind }) {
  const Icon = GLYPH[kind] || Minus;
  return <span className={`row-glyph ${TONE[kind] || ''}`}><Icon aria-hidden /></span>;
}

export function decisionOf(rec, pending) {
  if (pending && pending.event_id === rec?.event_id) return 'pending';
  return rec?.final?.decision || 'silent';
}

const WD = ['일', '월', '화', '수', '목', '금', '토'];
export function fmtAt(iso, withDate = true) {
  if (!iso) return '';
  const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  if (!m) return iso;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  const hm = `${m[4]}:${m[5]}`;
  return withDate ? `${+m[2]}. ${+m[3]}. (${WD[d.getUTCDay()]}) ${hm}` : hm;
}

export const sourceLabel = (s) => label(SOURCE, s);

// 검사 패널 섹션: 레퍼런스 Inspector 의 접는 칸
export function Section({ title, meta, metaTone, open = true, children }) {
  return (
    <details className="section" open={open}>
      <summary><ChevronRight className="chev" aria-hidden />{title}{meta != null ? <span className={`meta ${metaTone || ''}`}>{meta}</span> : null}</summary>
      <div className="section-body">{children}</div>
    </details>
  );
}

export function Segmented({ value, options, onChange, label: aria, block }) {
  return (
    <div role="radiogroup" aria-label={aria} className={`seg ${block ? 'block' : 'inline'}`}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

export function profileName(p, id) {
  const n = p?.profile_name || p?.user?.name || p?.name;
  return n && n !== '사용자' ? `${id} ${n}` : `프로필 ${id}`;
}
export function profileShort(p, id) {
  const n = p?.profile_name || p?.user?.name || p?.name;
  return n && n !== '사용자' ? n : `프로필 ${id}`;
}

export function ruleText(r) {
  if (!r) return { text: '', reason: '' };
  let text = r.label || r.summary || r.text || r.explain || '';
  if (!text) {
    if (r.type === 'quiet_hours') text = `${r.start}부터 ${r.end}까지 조용한 시간`;
    else if (r.type === 'mute_sender') text = `${r.sender} 알림 끔`;
    else text = Object.entries(r).filter(([k]) => !['id', 'type', 'source', 'reason'].includes(k)).map(([k, v]) => `${k} ${v}`).join(', ');
  }
  let reason = r.reason || r.source || '';
  reason = reason.replace(/^사용자 발화 [\d-]+ [\d:]+:\s*/, '');
  return { text, reason };
}

export function profileRules(meta, pid) {
  const p = meta?.profiles?.[pid];
  return (p?.rules || []).map((r) => ({ id: r.id, type: r.type, ...ruleText(r) }));
}

// 기록 1건에 걸린 내 원칙(프로필 규칙 id 가 직접 걸렸거나, 도메인 규칙 번호로 이어진 원칙)
export function appliedPrinciples(meta, pid, rec, types) {
  const ids = new Set(rec?.rules_applied || []);
  const want = new Set(types || []);
  return profileRules(meta, pid).filter((r) => ids.has(r.id) || want.has(r.type));
}
