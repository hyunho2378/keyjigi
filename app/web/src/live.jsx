import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { liveApi } from './api.js';

// 실시간 감시 상태. 처음에 각 목록을 읽고, SSE(/api/live/stream)가 오면 바뀐 목록만 다시 읽는다
const Live = createContext(null);
export const useLive = () => useContext(Live);

const KINDS = {
  sources: ['source_polled', 'source_status'],
  events: ['decision', 'event_failed', 'approval_requested', 'approval_decided', 'action_blocked'],
  approvals: ['approval_requested', 'approval_decided', 'action_blocked'],
  profile: ['profile_changed'],
  learned: ['principle_changed', 'approval_decided'],
  audit: ['audit'],
};

export function LiveProvider({ children }) {
  const [sources, setSources] = useState(null);
  const [events, setEvents] = useState(null);
  const [approvals, setApprovals] = useState(null);
  const [profile, setProfile] = useState(null);
  const [audit, setAudit] = useState(null);
  const [learned, setLearned] = useState(null);
  const [online, setOnline] = useState(null);
  const [connected, setConnected] = useState(false);
  const [last, setLast] = useState(null);
  const listeners = useRef(new Set());
  const timers = useRef({});

  const load = useMemo(() => ({
    sources: () => liveApi.sources().then(setSources),
    events: () => liveApi.events().then((d) => setEvents(d.events || [])),
    approvals: () => liveApi.approvals().then((d) => setApprovals(d.approvals || [])),
    profile: () => Promise.all([liveApi.profile(), liveApi.history()]).then(([p, h]) => setProfile({ ...p, versions: h.versions || [] })),
    audit: () => liveApi.audit().then(setAudit),
    learned: () => liveApi.learned().then((d) => setLearned(d.principles || [])),
  }), []);

  const refresh = useCallback((what) => {
    clearTimeout(timers.current[what]);
    timers.current[what] = setTimeout(() => {
      load[what]().then(() => setOnline(true)).catch((e) => { if (e.code === 'live_offline' || e.status >= 500) setOnline(false); });
    }, 250);
  }, [load]);

  const refreshAll = useCallback(() => Object.keys(load).forEach(refresh), [load, refresh]);

  useEffect(() => {
    refreshAll();
    let es;
    let warm = false;
    let warmTimer;
    let retry;
    const open = () => {
      es = new EventSource('/api/live/stream');
      es.onopen = () => { setConnected(true); setOnline(true); warmTimer = setTimeout(() => { warm = true; }, 1500); };
      es.onerror = () => {
        setConnected(false);
        if (es.readyState === EventSource.CLOSED) { clearTimeout(retry); retry = setTimeout(open, 3000); }
      };
      const names = [...new Set(Object.values(KINDS).flat()), 'watch_error'];
      names.forEach((name) => es.addEventListener(name, (m) => {
        let data = {};
        try { data = JSON.parse(m.data); } catch { /* 무시 */ }
        Object.entries(KINDS).forEach(([what, list]) => { if (list.includes(name)) refresh(what); });
        if (warm) {
          const msg = { type: name, data, id: m.lastEventId };
          setLast(msg);
          listeners.current.forEach((fn) => fn(msg));
        }
      }));
    };
    open();
    // 페이지를 떠날 때 흐름을 닫아 브라우저의 같은 주소 연결 수(6개)를 묶어 두지 않는다
    const hide = () => { es?.close(); clearTimeout(retry); };
    const show = (e) => { if (e.persisted) open(); };
    window.addEventListener('pagehide', hide);
    window.addEventListener('pageshow', show);
    return () => { es?.close(); clearTimeout(warmTimer); clearTimeout(retry); window.removeEventListener('pagehide', hide); window.removeEventListener('pageshow', show); };
  }, [refresh, refreshAll]);

  const subscribe = useCallback((fn) => { listeners.current.add(fn); return () => listeners.current.delete(fn); }, []);

  const value = { sources, events, approvals, profile, audit, learned, online, connected, last, refresh, refreshAll, subscribe };
  return <Live.Provider value={value}>{children}</Live.Provider>;
}
