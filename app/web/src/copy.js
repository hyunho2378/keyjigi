// 화면 문구. 코드 이름(이유 코드, 도구 이름)은 화면에 그대로 쓰지 않고 여기서 한국어로 바꾼다.

export const PRODUCT = '키지기';

export const NAV = [
  { to: '/', label: '타임라인' },
  { to: '/watch', label: '감시' },
  { to: '/approvals', label: '승인' },
  { to: '/compare', label: '프로필 비교' },
  { to: '/outputs', label: '결과물' },
  { to: '/accuracy', label: '정확도' },
  { to: '/learning', label: '학습' },
  { to: '/principles', label: '원칙' },
  { to: '/audit', label: '감사' },
];

export const DECISION = { act: '행동', silent: '말하지 않음', hold: '보류', ask: '승인 요청', pending: '승인 대기' };

export const REASON = {
  // apikey_guard(docs/run_schema.md)
  suspected_abuse: '도용 의심 급증',
  new_evidence: '거절 뒤 새 사실',
  alternative_offer: '한도 낮추기 대안',
  job_overrun: '예정 작업 뒤에도 급증 유지',
  exposed_active: '노출된 키가 살아 있음',
  private_exposure: '비공개 저장소 노출',
  model_retiring: '시연 전 모델 종료',
  model_retired: '이미 종료된 모델 호출',
  key_probe: '키 생존 시험 패턴',
  cost_rising: '완만한 비용 증가',
  retire_on_demo_day: '시연일에 모델 종료',
  retire_after_demo: '시연 뒤 모델 종료',
  platform_notice: '쓰는 플랫폼의 보안 공지',
  needs_more_context: '판단할 정보 부족',
  injection_ignored: '원문 속 지시 무시',
  already_revoked: '이미 폐기된 키',
  test_key: '테스트용 가짜 키',
  suppressed: '거절한 제안 억제',
  scheduled_job: '예정된 작업과 일치',
  already_resolved: '이미 처리된 사안',
  already_held: '이미 보류한 사안',
  platform_not_used: '쓰지 않는 플랫폼',
  repo_archived: '보관된 저장소',
  docs_only: '문서에만 있는 언급',
  probe_low_evidence: '금액이 작은 소량 호출',
  no_pending_request: '대기 중인 요청 없음',
  within_usual: '평소 범위',
  context_only: '참고 기록',
  duplicate_secret: '같은 키 재발견',
  alert_waiting: '다른 도구 경보 대기',
  timer_running: '미조치 시간 재는 중',
  inaction_timeout: '경보 미조치 시간 초과',
  // 공통 뼈대
  new_request: '새 요청',
  due_changed: '기한 변경',
  place_changed: '장소 변경',
  amount_changed: '금액 변경',
  status_reversed: '취소 또는 연기',
  due_soon: '마감 임박',
  review_request: '검토 요청',
  missing_info: '빠진 정보',
  quiet_hours: '조용한 시간',
  source_changed: '원문 변조 의심',
  untrusted_recipient: '허용 목록 밖 대상',
  not_actionable: '할 일 없음',
  no_new_fact: '새 사실 없음',
  duplicate_fact: '이미 알린 사실',
  duplicate_content: '같은 내용 재수신',
  muted_sender: '음소거한 발신자',
  no_evidence: '확인된 사실 없음',
  invalid_reason: '허용 밖 이유',
};

export const TOOL = {
  ledger_lookup: '장부 조회',
  read_source: '원문 읽기',
  get_profile: '프로필 읽기',
  Verdict: '판정 제출',
  revoke_key: '키 폐기',
  set_spend_limit: '한도 낮추기',
  create_pr: 'PR 생성',
  send_message: '메시지 보내기',
  usage_history: '사용량 기록 조회',
  get_usage: '사용량 조회',
  list_keys: '키 목록 조회',
  key_inventory: '키 목록 조회',
  read_calendar: '일정 읽기',
  get_calendar: '일정 읽기',
  repo_scan: '저장소 검색',
  get_key_status: '키 상태 조회',
  get_usage_history: '사용량 기록 조회',
  find_model_usage: '모델 사용 위치 검색',
  get_schedule: '일정 읽기',
};

export const CHECK = {
  hash_integrity: '원문 변조 확인',
  same_item_revision: '같은 수정본',
  content_hash: '같은 내용',
  context_source: '참고 자료',
  domain_hook: '키 관리 규칙',
  mute_sender: '음소거',
  suppression: '거절 억제',
  fact_fingerprint: '이미 알린 사실',
  resolved: '해결된 사안',
  injection_patterns: '원문 속 지시',
};

export const APPROVAL = { approve: '승인', edit: '수정 승인', reject: '거절', none: '응답 없음' };

export const OUTPUT_KIND = { runbook: '키 교체 절차서', pr_draft: '모델 교체 PR 초안', cost_report: '비용 원인 보고' };

export const SOURCE = {
  secret_scan: '비밀값 탐지',
  usage_snapshot: '사용량',
  deprecation_notice: '모델 폐기 공지',
  calendar: '일정',
  key_inventory: '키 목록',
  platform_notice: '플랫폼 공지',
  user_reply: '내 답장',
  alert_tick: '경보 미조치 점검',
  external_alert: '다른 도구 경보',
  inbox: '메일',
  chat: '메신저',
};

// 도메인 규칙 번호와 이유 코드가 어느 개인 원칙(프로필 rules[].type)에서 나왔는지
const PRINCIPLE_BY_RULE = { R4: 'reopen_ratio', R5: 'schedule', R7: 'budget_principle', R9: 'risk', R10: 'budget_principle', R11: 'schedule', R13: 'inaction_timer' };
const PRINCIPLE_BY_REASON = { key_probe: 'risk', probe_low_evidence: 'risk', private_exposure: 'risk' };
export function principleTypes(rec) {
  const out = new Set();
  const rc = rec?.final?.reason_code;
  if (PRINCIPLE_BY_REASON[rc]) out.add(PRINCIPLE_BY_REASON[rc]);
  else (rec?.rule?.rule_ids || rec?.rules_applied || []).forEach((id) => PRINCIPLE_BY_RULE[id] && out.add(PRINCIPLE_BY_RULE[id]));
  // 미조치 시간 규칙이 걸린 사건은 그 원칙 하나로 갈린다
  if (out.has('inaction_timer') || ['timer_running', 'inaction_timeout'].includes(rc)) return ['inaction_timer'];
  return [...out];
}

export const label = (map, key) => (key == null || key === '' ? '' : map[key] || key);
export const reasonLabel = (code, extra = {}) => extra[code] || REASON[code] || code;

// 도구 인자 속 내부 사안 키를 사람이 읽는 말로 바꾼다(예: key:gemini-prod => gemini-prod 키)
const PLATFORM_NAME = { railway: 'Railway', vercel: 'Vercel', github_actions: 'GitHub Actions' };
const cap = (x) => PLATFORM_NAME[x] || x;
export function humanKey(v) {
  const p = String(v).split(':');
  const [kind] = p;
  if (p.length < 2) return /^[EC]\d{2}$/.test(v) ? '이 사건' : v;
  switch (kind) {
    case 'key': return `${p[1]} 키`;
    case 'usage': return `${p[1]} 키 사용량`;
    case 'model': return p[2] ? `${p[2]} 저장소의 ${p[1]}` : p[1];
    case 'dep': return p[3] ? `${p[3]} 저장소의 ${p[2]} 종료 공지` : `${p[2] || p[1]} 종료 공지`;
    case 'platform': return `${cap(p[1])} 보안 공지`;
    case 'secret': return '같은 비밀값';
    case 'gh': return `${p[1]} 저장소 비밀값 경보${p[2] ? ` ${p[2].replace(/^alert-/, '')}번` : ''}`;
    case 'gcp': return `${p[2] || ''} 키 구글 이상 탐지 경보`.trim();
    case 'tick': return `${p[3] || ''} 키 경보 미조치 점검${p[4] ? ` ${p[4]}번` : ''}`.trim();
    case 'mail': { const m = p[1].match(/^([a-z_]+)-(\d{4})-(\d{2})-(\d{2})$/); return m ? `${cap(m[1])} 메일(${Number(m[3])}. ${Number(m[4])}.)` : '메일'; }
    case 'reply': return '내 답장';
    default: return v;
  }
}
