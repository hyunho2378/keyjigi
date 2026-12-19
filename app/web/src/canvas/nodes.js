// 사건 기록 1건을 캔버스 아이템 1개로 바꾼다. 판정은 KnotPad 태그 색으로 보인다
import { VERDICT_COLOR } from '../tokens.js';
import { ask, done, fact, headline, say } from '../phrases.js';
import { fmtAt } from '../components/ui.jsx';

export function recNode(rec, { pending, extra, id, quietSilent = true, color, tag } = {}) {
  const isPending = pending && pending.event_id === rec.event_id;
  const kind = isPending ? 'pending' : rec.final?.decision || 'silent';
  const base = { id: id || rec.event_id, at: rec.at, issue: rec.issue_key, kind, rec };
  if (kind === 'silent' && quietSilent) {
    return { ...base, type: 'keyword', title: headline(rec), color: color ?? null, tag };
  }
  let line;
  if (isPending) line = ask(pending.tool, rec.final?.reason_code);
  else if (rec.action) line = done(rec.action) || say(rec.final?.reason_code, extra);
  else line = say(rec.final?.reason_code, extra);
  return {
    ...base,
    type: 'memo',
    meta: fmtAt(rec.at),
    title: headline(rec),
    fact: fact(rec),
    say: line,
    tag,
    color: color !== undefined ? color : VERDICT_COLOR[kind],
  };
}

export const VERDICT_FILTERS = [
  { value: 'red', label: '바로 알림' },
  { value: 'blue', label: '승인 대기' },
  { value: 'yellow', label: '지켜보는 중' },
  { value: 'none', label: '조용히 넘김' },
];
