// 서버가 페이지를 열 때 준 세션 토큰(SameSite=Strict 쿠키)을 쓰기 요청 헤더로 다시 보낸다
const csrf = () => (document.cookie.match(/(?:^|;\s*)kj_csrf=([^;]+)/) || [])[1] || '';

async function req(path, opts = {}) {
  const r = await fetch(path, {
    method: opts.body ? 'POST' : opts.method || 'GET',
    headers: { 'Content-Type': 'application/json', 'X-Keyjigi-CSRF': csrf() },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

export const api = {
  meta: () => req('/api/meta'),
  session: () => req('/api/session'),
  start: (profile) => req('/api/session', { body: { profile } }),
  step: () => req('/api/session/step', { method: 'POST', body: {} }),
  decide: (d) => req('/api/session/decide', { body: d }),
  compare: (mode) => req(`/api/compare${mode ? `?mode=${mode}` : ''}`),
  score: (mode) => req(`/api/score${mode ? `?mode=${mode}` : ''}`),
  whatif: (body) => req('/api/whatif', { body }),
  whatifState: (id) => req(`/api/whatif/${id}`),
  outputs: (mode) => req(`/api/artifacts${mode ? `?mode=${mode}` : ''}`),
};

// 실시간 감시 API. app/server.py 가 /api/live/* 를 127.0.0.1:7441 /v1/* 로 넘기며 토큰을 붙인다
async function live(path, { method = 'GET', body, key } = {}) {
  const headers = { 'Content-Type': 'application/json', 'X-Keyjigi-CSRF': csrf() };
  if (key) headers['Idempotency-Key'] = key;
  const r = await fetch(`/api/live${path}`, { method, headers, body: body ? JSON.stringify(body) : method === 'POST' ? '{}' : undefined });
  let data = {};
  try { data = await r.json(); } catch { data = {}; }
  if (!r.ok) {
    const e = new Error(data.detail || data.error || r.statusText);
    e.status = r.status;
    e.code = data.error;
    throw e;
  }
  return data;
}

export const liveApi = {
  sources: () => live('/sources'),
  poll: (name) => live(`/sources/${encodeURIComponent(name)}/poll`, { method: 'POST' }),
  events: (limit = 60) => live(`/events?limit=${limit}`),
  event: (id) => live(`/events/${encodeURIComponent(id)}`),
  approvals: () => live('/approvals?status=all'),
  decide: (id, kind, body, key) => live(`/approvals/${encodeURIComponent(id)}/${kind}`, { method: 'POST', body, key }),
  profile: () => live('/profile'),
  principles: () => live('/profile/principles'),
  history: () => live('/profile/history'),
  rollback: (v, reason) => live(`/profile/rollback/${v}`, { method: 'POST', body: { change_reason: reason, actor: 'user' } }),
  audit: (limit = 200) => live(`/audit?limit=${limit}`),
  learned: () => live('/principles'),
};

export const learningApi = { get: (mode) => req(`/api/learning${mode ? `?mode=${mode}` : ''}`) };
