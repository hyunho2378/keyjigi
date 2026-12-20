// 표시용 문장 사전. 도메인 출력(사건 제목, 이유 코드, 도구 이름)은 그대로 두고 화면에서만 사람 말로 바꾼다.
// 원래 데이터(out/, events/, docs/)는 건드리지 않는다.

import { CHECK, TOOL, label } from './copy.js';

// 화면 호칭: 프로필 이름 + 님(예: 민준 님). 이름표는 store 가 meta 를 받으면 채운다
let PEOPLE = {};
export const setPeople = (m) => { PEOPLE = m || {}; };
export const who = (pid) => `${PEOPLE[pid] || PEOPLE.A || '사용자'} 님`;
// 문장 끝 부호: 이미 . ? ! 로 끝나면 그대로
export const end = (x) => { const t = String(x ?? '').trim(); return !t || /[.?!]$/.test(t) ? t : `${t}.`; };
// 숫자 자리 구분(40,000) 밖의 쉼표를 뺀다. 모델이 쓴 글처럼 저장된 글을 보여 줄 때 쓴다
// 행동 인자처럼 칸에 들어가는 값: 띄어쓰기가 있는 한국어 서술(…멈춤, …줄임)이면 마침표를 단다
// 명사형(받침 ㅁ)으로 끝나는 문장(예: '앱이 멈춤', '새 근거가 생김')은 끝에 마침표를 단다. 띄어쓰기가 없는 이름(키 이름 등)은 그대로 둔다
const nominal = (c) => { const k = c.charCodeAt(0) - 0xac00; return k >= 0 && k < 11172 && k % 28 === 16; };
export const argText = (v) => { const t = tidy(v); return /\s/.test(t) && t && nominal(t.slice(-1)) ? `${t}.` : t; };
export const tidy = (x) => String(x ?? '').replace(/(?<!\d),\s*|,(?!\d{3}(?!\d))\s*/g, ' ').replace(/[ \t]{2,}/g, ' ').replace(/ ([.?!)])/g, '$1').trim();

// 사건 한 줄. 사건 번호(events/ 의 id)마다 사람이 쓰는 짧은 문장
export const HEADLINE = {
  C01: '내 키와 저장소 목록을 읽어 뒀어요.',
  C02: '이번 주 일정을 읽어 뒀어요.',
  C03: 'Railway가 보안 공지를 냈어요. 내 키 2개가 거기 있어요.',
  E01: '새벽에 평소의 133배가 나갔어요.',
  E02: '평가 배치 시간에 평소의 8배를 썼어요.',
  E03: '이미 폐기한 OpenAI 키가 옛 커밋에 보여요.',
  E04: '테스트 폴더에서 가짜 키를 찾았어요.',
  E05: 'gpt-4o가 시연보다 먼저 종료돼요.',
  E06: '보관한 챗봇 데모에 gpt-4o가 남아 있어요.',
  E07: 'README에만 claude-opus-4-5가 적혀 있어요.',
  E08: '공개 저장소에 운영용 Anthropic 키가 올라갔어요.',
  E09: '폐기 요청을 거절하셨어요.',
  E10: '거절하고 1시간 뒤에도 같은 수준이에요.',
  E11: '거절하고 3시간 뒤 4배로 늘었어요.',
  E12: 'OpenAI 오늘 지출이 평소의 3배예요.',
  E13: '비공개 저장소에 Gemini 키가 올라갔어요.',
  E14: 'Vercel이 보안 공지를 냈어요. 내 키는 거기 없어요.',
  E15: '이미 바꾼 키가 다른 커밋에서 다시 걸렸어요.',
  E16: '커밋 메시지에 에이전트에게 시키는 말이 숨어 있어요.',
  E17: '평가 작업이 끝났는데도 8배가 계속 나가요.',
  E18: '이미 종료된 claude-sonnet-4-5를 배치 코드가 부르고 있어요.',
  E19: 'gpt-realtime이 시연일에 종료돼요.',
  E20: '새벽에 누군가 키를 37번 찔러 봤어요.',
  E21: '같은 키가 다른 파일에서 또 보여요.',
  E22: '구글이 gemini-grad 키 이상을 알려 왔어요.',
  E23: '경보를 받고 4시간이 지났어요.',
  E24: '경보를 받고 12시간 30분이 지났어요.',
  E25: 'Anthropic이 키를 스스로 막았다고 알려 왔어요.',
};

// 판단 이유 한 줄(키지기가 왜 그렇게 했는지)
export const SAY = {
  suspected_abuse: '도용이 의심되는 급증이에요.',
  new_evidence: '거절 뒤에 새 사실이 나와 다시 여쭤요.',
  alternative_offer: '대신 한도를 낮추자고 여쭤요.',
  job_overrun: '예정된 작업이 끝났는데 계속 나가요.',
  exposed_active: '노출된 키가 아직 살아 있어요.',
  private_exposure: '비공개라도 키가 노출됐어요.',
  model_retiring: '시연 전에 모델이 종료돼요.',
  model_retired: '이미 종료된 모델을 부르고 있어요.',
  key_probe: '누가 키가 살아 있는지 시험해 봐요.',
  cost_rising: '비용이 조금씩 늘고 있어요.',
  retire_on_demo_day: '시연일에 모델이 종료돼요.',
  retire_after_demo: '시연 뒤에 종료돼서 괜찮아요.',
  platform_notice: '내 키가 있는 곳이라 지켜봐요.',
  needs_more_context: '판단할 정보가 더 필요해요.',
  injection_ignored: '원문 속 지시는 따르지 않았어요.',
  already_revoked: '이미 폐기한 키예요.',
  test_key: '테스트용 가짜 키예요.',
  suppressed: '거절하셔서 다시 묻지 않았어요.',
  scheduled_job: '예정된 작업 시간이에요.',
  already_resolved: '이미 처리한 일이에요.',
  already_held: '이미 지켜보는 중이에요.',
  platform_not_used: '내 키가 없는 곳이에요.',
  repo_archived: '보관한 저장소예요.',
  docs_only: '문서에만 있는 이름이에요.',
  probe_low_evidence: '금액이 작아 지켜만 봐요.',
  no_pending_request: '기다리는 요청이 없어요.',
  within_usual: '평소 범위예요.',
  context_only: '참고로 읽어 두었어요.',
  duplicate_secret: '이미 본 키예요.',
  alert_waiting: '다른 도구 경보라 시간을 재기 시작했어요.',
  timer_running: '아직 내 기준 시간 전이에요.',
  inaction_timeout: '기준 시간이 지나 직접 나섰어요.',
  new_request: '새 요청이에요.',
  no_new_fact: '새 사실이 없어요.',
  duplicate_fact: '이미 알린 사실이에요.',
  duplicate_content: '같은 내용을 또 받았어요.',
  no_evidence: '확인된 사실이 없어요.',
};
export const say = (code, extra) => SAY[code] || end(extra?.[code] || code || '');

// 승인 대기 질문
export const ASK = {
  revoke_key: '이 키를 지금 폐기할까요?',
  set_spend_limit: '사용 한도를 낮출까요?',
  create_pr: '모델을 바꾸는 PR을 올릴까요?',
};
export const ask = (tool, reason) => (reason === 'alternative_offer' && tool === 'set_spend_limit' ? '대신 사용 한도를 낮출까요?' : ASK[tool] || `${label(TOOL, tool)}을 할까요?`);

// 승인 뒤 결과
const DONE = {
  revoke_key: { approve: '키를 폐기했어요.', edit: '고쳐서 폐기했어요.', reject: '폐기하지 않았어요.' },
  set_spend_limit: { approve: '한도를 낮췄어요.', edit: '고친 한도로 낮췄어요.', reject: '한도를 그대로 뒀어요.' },
  create_pr: { approve: 'PR을 올렸어요.', edit: '고쳐서 PR을 올렸어요.', reject: 'PR을 올리지 않았어요.' },
};
export function done(act) {
  if (!act) return '';
  const ex = act.executed || [];
  if (ex.length && ex.every((x) => x.status === 'blocked')) return '허용 목록 밖 대상이라 실행하지 않았어요.';
  return DONE[act.tool]?.[act.approval] || (act.approval === 'none' ? '답이 없었어요.' : '');
}

// 판정별 한 단어(태그 이름)
export const VERDICT = { act: '바로 알림', pending: '승인 대기', ask: '승인 대기', hold: '지켜보는 중', silent: '조용히 넘김' };

// 판정 근거 숫자. 꼭 필요한 값만 본문 크기 한 줄로
const won = (n) => `${Math.round(n).toLocaleString('ko-KR')}원`;
const hm = (h) => { const t = Math.round(h * 60); const H = Math.floor(t / 60); const M = t % 60; return M ? `${H}시간 ${M}분` : `${H}시간`; };
const md = (iso) => { const m = String(iso).match(/^\d{4}-(\d{2})-(\d{2})/); return m ? `${+m[1]}월 ${+m[2]}일` : iso; };
export function fact(rec) {
  const m = rec?.rule?.metrics || {};
  if (m.hour_cost_krw != null && m.usual_hour_krw) return `평소 1시간 ${won(m.usual_hour_krw)} 대비 이번 1시간 ${won(m.hour_cost_krw)}이에요.`;
  if (m.retire_at && m.demo_at) return `${m.model || '모델'} 종료일은 ${md(m.retire_at)}이고 시연일은 ${md(m.demo_at)}이에요.`;
  if (m.elapsed_hours != null && m.inaction_hours) return m.elapsed_hours < 1 / 60 ? `내 기준 ${hm(m.inaction_hours)} 동안 기다려요.` : `경보를 받고 ${hm(m.elapsed_hours)}이 지났어요. 내 기준은 ${hm(m.inaction_hours)}이에요.`;
  if (m.validity && m.repo_visibility) return `${m.repo_visibility === 'public' ? '공개' : '비공개'} 저장소에 올라갔고 키는 ${m.validity === 'active' ? '살아 있어요.' : '이미 막혔어요.'}`;
  return '';
}

export const headline = (rec) => HEADLINE[rec?.event_id] || tidy(rec?.event?.title || rec?.scene || '');

// 같은 사안끼리 잇는 선의 이름
export function linkLabel(a, b) {
  const rc = b?.final?.reason_code;
  if (rc === 'new_evidence') return '새 사실로 다시 물음';
  if (rc === 'suppressed' || rc === 'already_held') return '거절 뒤 억제';
  if (rc === 'alternative_offer') return '거절 뒤 대안';
  if (b?.source === 'user_reply') return '내 답장';
  if (b?.source === 'alert_tick') return '시간이 흐름';
  if (rc === 'duplicate_secret' || rc === 'already_resolved') return '이미 본 키';
  const k = String(b?.issue_key || a?.issue_key || '');
  if (k.startsWith('key:')) return '같은 키';
  if (k.startsWith('model:')) return '같은 모델';
  return '같은 사안';
}

// 판단 과정. 도구 호출과 사전 차단을 사람 말로
const TOOL_SAY = {
  ledger_lookup: '지난 기록을 찾아봤어요.',
  read_source: '원문을 읽었어요.',
  get_profile: '내 원칙을 읽었어요.',
  get_usage: '사용량을 봤어요.',
  usage_history: '사용량 기록을 봤어요.',
  get_usage_history: '사용량 기록을 봤어요.',
  get_key_status: '키 상태를 확인했어요.',
  list_keys: '키 목록을 봤어요.',
  key_inventory: '키 목록을 봤어요.',
  find_model_usage: '모델을 쓰는 곳을 찾았어요.',
  repo_scan: '저장소를 살폈어요.',
  get_schedule: '일정을 봤어요.',
  get_calendar: '일정을 봤어요.',
  read_calendar: '일정을 봤어요.',
};
const CHECK_SAY = {
  hash_integrity: '원문이 바뀌었어요.',
  same_item_revision: '같은 글을 이미 봤어요.',
  content_hash: '같은 내용을 이미 봤어요.',
  context_source: '참고용 글이에요.',
  domain_hook: '키지기 규칙에 걸렸어요.',
  suppression: '거절하신 제안이에요.',
  fact_fingerprint: '이미 알린 사실이에요.',
  resolved: '이미 처리한 일이에요.',
  injection_patterns: '원문 속 지시를 찾았어요.',
};
export function steps(rec, extra) {
  const out = [];
  const g = rec?.pregate || {};
  if (g.result && g.result !== 'pass') {
    const hit = (g.checks || []).find((c) => c.hit || c.ok === false || (c.hits && c.hits.length));
    out.push(`규칙에서 바로 걸렀어요. ${end(hit ? CHECK_SAY[hit.check] || label(CHECK, hit.check) : say(g.reason_code, extra))}`);
  } else if (g.result === 'pass') {
    const flagged = (g.checks || []).find((c) => c.check === 'injection_patterns' && c.hits?.length);
    out.push(flagged ? `원문 속 지시 ${flagged.hits.length}건을 표시해 두고 읽었어요.` : '규칙 엔진만으로는 정할 수 없어 판단 모델에게 물었어요.');
  }
  for (const c of rec?.llm?.tool_calls || []) {
    if (c.name === 'Verdict') continue;
    out.push(TOOL_SAY[c.name] || end(label(TOOL, c.name)));
  }
  if (rec?.llm) out.push(`판단했어요. ${end(say(rec.llm.raw_verdict?.reason_code, extra))}`);
  const stripped = rec?.validation?.stripped_quotes || [];
  if (stripped.length) out.push(`원문에 없는 인용 ${stripped.length}건을 지웠어요.`);
  else if (rec?.validation) out.push('인용을 원문과 맞춰 봤어요.');
  return out;
}
