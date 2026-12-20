import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { api } from './api.js';
import { setPeople } from './phrases.js';

const Ctx = createContext(null);
const STEP_MS = 1400;

export function StoreProvider({ children }) {
  const [meta, setMeta] = useState(null);
  const [session, setSession] = useState(null);
  const [playing, setPlaying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(null);
  const [runMode, setRunModeState] = useState(() => localStorage.getItem('kj-run-mode'));
  const setRunMode = useCallback((m) => { localStorage.setItem('kj-run-mode', m); setRunModeState(m); }, []);
  const playRef = useRef(false);

  const run = useCallback(async (fn) => {
    setBusy(true);
    try {
      const s = await fn();
      setSession(s);
      setError('');
      return s;
    } catch (e) {
      setError(e.message);
      return null;
    } finally {
      setBusy(false);
    }
  }, []);

  const start = useCallback(async (profile) => {
    playRef.current = false;
    setPlaying(false);
    setSelected(null);
    return run(() => api.start(profile));
  }, [run]);

  useEffect(() => {
    api.meta().then((m) => {
      // 화면 호칭(민준 님)은 프로필 이름 하나로 통일한다
      setPeople(Object.fromEntries(Object.entries(m?.profiles || {}).map(([k, p]) => [k, p?.user?.name || p?.profile_name])));
      setMeta(m);
    }).catch((e) => setError(e.message));
    api.session().then((s) => (s ? setSession(s) : start('A')));
  }, [start]);

  const step = useCallback(async () => {
    const s = await run(api.step);
    if (s?.records?.length) setSelected(s.pending ? s.pending.event_id : s.records[s.records.length - 1].event_id);
    return s;
  }, [run]);

  const decide = useCallback(async (d) => {
    const s = await run(() => api.decide(d));
    if (s && playRef.current) loop();
    return s;
  }, [run]); // eslint-disable-line react-hooks/exhaustive-deps

  const loop = useCallback(async () => {
    while (playRef.current) {
      const s = await step();
      if (!s || s.pending || s.index >= s.total) {
        if (!s || s.index >= s.total) {
          playRef.current = false;
          setPlaying(false);
        }
        return;
      }
      await new Promise((r) => setTimeout(r, STEP_MS));
    }
  }, [step]);

  const play = useCallback(() => {
    if (playRef.current) return;
    playRef.current = true;
    setPlaying(true);
    loop();
  }, [loop]);

  const pause = useCallback(() => {
    playRef.current = false;
    setPlaying(false);
  }, []);

  return (
    <Ctx.Provider value={{ meta, session, runMode, setRunMode, playing, busy, error, selected, setSelected, start, step, decide, play, pause }}>
      {children}
    </Ctx.Provider>
  );
}

export const useStore = () => useContext(Ctx);
