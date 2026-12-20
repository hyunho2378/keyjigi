// 실시간 감시 화면의 표시 문장. 백엔드 값은 바꾸지 않고 화면에서만 사람 말로 바꾼다
import { fmtAt } from './components/ui.jsx';
import { SAY, ask, end, who } from './phrases.js';

export const CONNECTORS = ['github_secret_scanning', 'git_commits', 'openai_usage', 'anthropic_usage', 'gemini_usage', 'deprecations', 'calendar_ics'];

export const CONNECTOR = {
  github_secret_scanning: 'GitHub 비밀값 경보',
  git_commits: '내 저장소 커밋',
  openai_usage: 'OpenAI 사용량',
  anthropic_usage: 'Anthropic 사용량',
  gemini_usage: 'Gemini 사용량',
  deprecations: '모델 폐기 공지',
  calendar_ics: '캘린더',
  inventory: '내 키 목록',
  webhook: '웹훅',
};

const STATUS = {
  ok: '잘 읽고 있어요.',
  idle: '아직 읽기 전이에요.',
  polling: '지금 읽는 중이에요.',
  error: '읽다가 실패했어요.',
  unavailable: '이 기능이 꺼져 있어요.',
  forbidden: '읽을 권한이 없어요.',
  disabled: '꺼 두었어요.',
};

// 커넥터 상태 색: 잘 읽음 초록, 실패 빨강, 권한과 기능 문제 노랑, 읽는 중 파랑, 꺼짐 무채색
export const SOURCE_COLOR = { ok: 'green', error: 'red', unavailable: 'yellow', forbidden: 'yellow', polling: 'blue', idle: 'blue', disabled: null };

const sameDay = (a, b) => String(a || '').slice(0, 10) === String(b || '').slice(0, 10);
export const when = (iso) => (iso ? (sameDay(iso, new Date().toISOString()) ? fmtAt(iso, false) : fmtAt(iso)) : '');

export function sourceLines(s) {
  const on = !!s.enabled && s.status !== 'disabled';
  const http = s.last_http_status ? `마지막 응답 코드는 HTTP ${s.last_http_status}예요.` : '아직 받은 응답이 없어요.';
  const next = on && s.next_poll_at ? `다음 폴링은 ${when(s.next_poll_at)}에 해요.` : '다음 폴링 예정이 없어요.';
  const why = end(String(s.reason || s.last_error || '').replace(/\(.*\)$/, '').replace(/(?<!\d),\s*|,(?!\d{3})\s*/g, ' ').trim());
  return { on, onText: on ? '켜짐' : '꺼짐', http, next, status: STATUS[s.status] || end(s.status), why };
}

const SRC_TITLE = {
  secret_scan: '코드에서 키가 보였어요.',
  calendar: '일정을 읽었어요.',
  key_inventory: '키 목록을 읽었어요.',
  platform_notice: '플랫폼 공지가 왔어요.',
  external_alert: '다른 도구가 경보를 보냈어요.',
  alert_tick: '경보 시간을 확인했어요.',
  user_reply: '답장이 왔어요.',
};

export function liveTitle(ev) {
  const parts = String(ev.issue_key || '').split(':');
  if (ev.source === 'deprecation_notice' && parts[0] === 'model') return `${parts[1]} 종료 공지`;
  if (ev.source === 'usage_snapshot') {
    const key = parts[0] === 'key' && parts[1] ? `${parts[1]} ` : '';
    return ev.decision === 'silent' ? `${key}사용량을 읽었어요.` : `${key}사용량이 크게 늘었어요.`;
  }
  return SRC_TITLE[ev.source] || (ev.summary ? end(ev.summary) : ev.event_id);
}

export function liveFact(ev) {
  const parts = String(ev.issue_key || '').split(':');
  if (ev.source === 'deprecation_notice' && parts[2]) return `${parts[2]} 저장소`;
  return ev.summary && end(ev.summary) !== liveTitle(ev) ? end(ev.summary) : '';
}

// 사전에 없는 이유 코드는 내부 이름이 화면에 보이지 않게 비워 둔다(사실 줄이 이미 사건을 설명한다)
export const liveSay = (ev) => (SAY[ev.reason_code] || '');

const APPROVAL_SAY = {
  pending: '답을 기다려요.',
  deciding: '처리하는 중이에요.',
  approved: '승인해서 실행했어요.',
  edited: '고쳐서 승인했어요.',
  rejected: '거절했어요.',
  blocked: '허용 목록 밖이라 막았어요.',
};
export const approvalSay = (a) => APPROVAL_SAY[a.status] || a.status;
export const approvalTitle = (a) => (a.status === 'pending' ? ask(a.tool, a.reason_code) : a.display?.tool || a.tool);

const AUDIT = {
  'watch.start': '감시를 시작했어요.',
  'watch.stop': '감시를 멈췄어요.',
  'watch.once': '모든 원천을 1번 읽었어요.',
  'source.poll': '지금 폴링을 눌렀어요.',
  'approval.requested': '승인을 여쭸어요.',
  'approval.approve': '승인해서 실행했어요.',
  'approval.edit': '고쳐서 승인했어요.',
  'approval.reject': '거절했어요.',
  'action.blocked': '허용 목록 밖이라 막았어요.',
  'profile.change': '원칙을 바꿨어요.',
  'event.accepted': '웹훅 사건을 받았어요.',
  'event.rejected': '서명이 틀린 웹훅을 막았어요.',
};
export const auditTitle = (r) => AUDIT[r.action] || r.action;
const ACTOR = { system: '키지기', agent: '키지기 판단 모델', webhook: '웹훅' };
export const actorName = (a) => (a === 'user' ? who() : ACTOR[a] || a);
// 행동 기록(실행, 거절, 막음)만 원색 띠를 단다
export const AUDIT_COLOR = { 'approval.approve': 'red', 'approval.edit': 'red', 'approval.requested': 'blue', 'approval.reject': 'yellow', 'action.blocked': 'yellow', 'profile.change': 'purple' };

const OP = { init: '처음 불러왔어요.', add: '원칙을 더했어요.', update: '원칙을 고쳤어요.', delete: '원칙을 뺐어요.', settings: '판정 설정을 바꿨어요.', rollback: '지난 버전으로 되돌렸어요.' };
export const versionTitle = (v) => (v.change?.op === 'rollback' ? `${v.change.to}번째 버전으로 되돌렸어요.` : OP[v.change?.op] || '원칙을 바꿨어요.');
// 이 버전이 어느 사건에서 배웠는지: 원칙이나 변경 기록에 남은 사건 번호
export const learnedFrom = (v) => v.change?.source_event || v.change?.after?.source_event || v.change?.event_id || v.change?.after?.event_id || null;
