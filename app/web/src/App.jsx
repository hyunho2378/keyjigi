import { BookOpen, GraduationCap, ChevronDown, ChevronUp, ClipboardCheck, FileText, GitCompare, ListOrdered, Menu, Moon, Pin, Radar, Search, Settings as Gear, ShieldCheck, Sun, Target, X } from 'lucide-react';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { NavLink, Route, Routes, useLocation } from 'react-router-dom';
import { NAV, PRODUCT } from './copy.js';
import Settings from './components/Settings.jsx';
import { profileShort } from './components/ui.jsx';
import { useStore } from './store.jsx';
import Timeline from './pages/Timeline.jsx';
import Compare from './pages/Compare.jsx';
import Outputs from './pages/Outputs.jsx';
import Accuracy from './pages/Accuracy.jsx';
import Watch from './pages/Watch.jsx';
import LiveApprovals from './pages/LiveApprovals.jsx';
import Principles from './pages/Principles.jsx';
import Audit from './pages/Audit.jsx';
import Learning from './pages/Learning.jsx';
import { useLive } from './live.jsx';

// KnotPad 뼈대: 왼쪽 사이드바(캔버스 목록 자리에 화면 5개), 가운데 위 막대, 아래 도구 막대, 검색, 오른쪽 클릭 메뉴, 알림, 설정 모달
const ICON = { '/': ListOrdered, '/watch': Radar, '/approvals': ClipboardCheck, '/compare': GitCompare, '/outputs': FileText, '/accuracy': Target, '/learning': GraduationCap, '/principles': BookOpen, '/audit': ShieldCheck };
const I18 = { size: 18, strokeWidth: 2 };

const Shell = createContext(null);
export const useShell = () => useContext(Shell);

function useMeta(session, meta) {
  const live = useLive();
  const livePending = (live.approvals || []).filter((a) => a.status === 'pending').length;
  const pending = (session?.pending ? 1 : 0) + livePending;
  const done = session?.records?.length || 0;
  return {
    '/': session ? `${session.total}건 중 ${Math.min(session.index, session.total)}건` : '',
    '/watch': live.online === false ? '감시 서버 꺼짐' : live.connected ? '실시간 연결됨' : '연결하는 중',
    '/approvals': pending ? `답을 기다리는 일 ${pending}건` : '기다리는 일 없음',
    '/learning': '학습 전후 판정',
    '/principles': '버전 이력과 되돌리기',
    '/audit': live.audit?.chain ? (live.audit.chain.ok ? '기록 사슬 이어짐' : '기록 사슬 끊김') : '해시 사슬 검증',
    '/compare': Object.keys(meta?.profiles || {}).map((id) => profileShort(meta.profiles[id], id)).join('와 '),
    '/outputs': '절차서와 PR 초안 그리고 비용 보고',
    '/accuracy': done ? '기대한 판정과 맞춰 보기' : '기대한 판정과 맞춰 보기',
  };
}

function Sidebar({ open, pinned, setPinned, onSettings }) {
  const { session, meta } = useStore();
  const metaText = useMeta(session, meta);
  return (
    <nav className={`sidebar ${open ? 'open' : ''}`} aria-label="화면">
      <div className="sidebar-header">
        <span className="sidebar-title">{PRODUCT}</span>
        <div className="sidebar-header-actions">
          <button type="button" className={`sidebar-pin-btn ${pinned ? 'pinned' : ''}`} title="사이드바 고정" aria-label="사이드바 고정" aria-pressed={pinned} onClick={() => setPinned(!pinned)}><Pin size={14} /></button>
        </div>
      </div>
      <div className="canvas-list">
        {NAV.map((n) => {
          const Icon = ICON[n.to];
          return (
            <NavLink key={n.to} to={n.to} end className={({ isActive }) => `canvas-item-entry ${isActive ? 'active' : ''}`}>
              <span className="canvas-icon"><Icon size={16} /></span>
              <span className="canvas-info">
                <span className="canvas-name" style={{ display: 'block' }}>{n.label}</span>
                <span className="canvas-meta" style={{ display: 'block' }}>{metaText[n.to]}</span>
              </span>
            </NavLink>
          );
        })}
      </div>
      <div className="sidebar-footer">
        <button type="button" className="sidebar-settings-btn" onClick={onSettings}><Gear size={18} /><span>설정</span></button>
      </div>
    </nav>
  );
}

function SearchBar({ open, onClose, items, onHits, focus }) {
  const [q, setQ] = useState('');
  const [k, setK] = useState(0);
  const input = useRef(null);
  const hits = useMemo(() => (q.trim() ? items.filter((x) => x.text.toLowerCase().includes(q.trim().toLowerCase())).map((x) => x.id) : []), [q, items]);
  useEffect(() => { onHits(open ? hits : []); setK(0); }, [hits, open]); // eslint-disable-line
  useEffect(() => { if (open) setTimeout(() => input.current?.focus(), 50); }, [open]);
  useEffect(() => { if (hits[k]) focus?.(hits[k]); }, [k, hits]); // eslint-disable-line
  const move = (d) => hits.length && setK((x) => (x + d + hits.length) % hits.length);
  return (
    <div className={`search-bar ${open ? 'active' : ''}`} role="search">
      <Search size={16} />
      <input ref={input} type="text" placeholder="사건 찾기" aria-label="사건 찾기" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') move(e.shiftKey ? -1 : 1); if (e.key === 'Escape') onClose(); }} tabIndex={open ? 0 : -1} />
      <div className="search-nav">
        <button type="button" aria-label="이전" tabIndex={open ? 0 : -1} onClick={() => move(-1)}><ChevronUp size={14} /></button>
        <span>{hits.length ? `${k + 1}/${hits.length}` : '0/0'}</span>
        <button type="button" aria-label="다음" tabIndex={open ? 0 : -1} onClick={() => move(1)}><ChevronDown size={14} /></button>
      </div>
      <button type="button" className="search-close" aria-label="검색 닫기" tabIndex={open ? 0 : -1} onClick={onClose}><X size={16} /></button>
    </div>
  );
}

function ContextMenu({ menu, onClose }) {
  useEffect(() => {
    if (!menu) return undefined;
    const c = () => onClose();
    const k = (e) => { if (e.key === 'Escape') onClose(); };
    setTimeout(() => window.addEventListener('pointerdown', c), 0);
    window.addEventListener('keydown', k);
    return () => { window.removeEventListener('pointerdown', c); window.removeEventListener('keydown', k); };
  }, [menu, onClose]);
  if (!menu) return null;
  const x = Math.min(menu.x, window.innerWidth - 220);
  const y = Math.min(menu.y, window.innerHeight - menu.items.length * 40 - 16);
  return (
    <div className="context-menu" role="menu" style={{ left: x, top: y }} onPointerDown={(e) => e.stopPropagation()}>
      {menu.items.map((it, i) => (it === '-' ? <div key={i} className="context-menu-sep" /> : (
        <button key={i} type="button" role="menuitem" className={`context-menu-item ${it.danger ? 'danger' : ''}`} onClick={() => { onClose(); it.run(); }}>
          {it.icon ? <it.icon size={14} /> : null}{it.label}
        </button>
      )))}
    </div>
  );
}

// 승인 화면은 재생 기록과 실시간 승인 큐를 오간다
function Approvals() {
  const [mode, setMode] = useState(() => localStorage.getItem('kj-approvals-mode') || 'replay');
  useEffect(() => { localStorage.setItem('kj-approvals-mode', mode); }, [mode]);
  const sw = (
    <div className="topbar-seg" role="radiogroup" aria-label="승인 모드">
      {[['replay', '재생'], ['live', '실시간']].map(([v, l]) => (
        <button key={v} type="button" role="radio" aria-checked={mode === v} className={mode === v ? 'on' : ''} onClick={() => setMode(v)}>{l}</button>
      ))}
    </div>
  );
  return mode === 'live' ? <LiveApprovals modeSwitch={sw} /> : <Timeline only="approvals" modeSwitch={<>{sw}<div className="topbar-sep" /></>} />;
}

export default function App() {
  const { session, meta, error } = useStore();
  const { pathname } = useLocation();
  const [theme, setTheme] = useState(() => localStorage.getItem('kj-theme') || 'dark');
  const wide = typeof window !== 'undefined' && window.innerWidth >= 1100;
  const [pinned, setPinned] = useState(() => (localStorage.getItem('kj-pinned') ?? (wide ? '1' : '0')) === '1');
  const [open, setOpen] = useState(pinned && wide);
  const [settings, setSettings] = useState(null);
  const [search, setSearch] = useState(false);
  const [searchItems, setSearchItems] = useState([]);
  const [hits, setHits] = useState([]);
  const focusRef = useRef(null);
  const [tools, setTools] = useState(null);
  const [menu, setMenu] = useState(null);
  const [toastState, setToastState] = useState({ msg: '', type: 'success', show: false });
  const toastTimer = useRef(null);

  useEffect(() => { document.documentElement.classList.toggle('light', theme === 'light'); localStorage.setItem('kj-theme', theme); }, [theme]);
  useEffect(() => { localStorage.setItem('kj-pinned', pinned ? '1' : '0'); }, [pinned]);
  useEffect(() => { if (!pinned) setOpen(false); }, [pathname]); // eslint-disable-line
  useEffect(() => { setHits([]); setSearch(false); setMenu(null); }, [pathname]);
  useEffect(() => {
    const k = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'f') { e.preventDefault(); setSearch(true); }
      if (e.key === 'Escape') setSearch(false);
    };
    window.addEventListener('keydown', k);
    return () => window.removeEventListener('keydown', k);
  }, []);

  const toast = useCallback((msg, type = 'success') => {
    clearTimeout(toastTimer.current);
    setToastState({ msg, type, show: false });
    requestAnimationFrame(() => setToastState({ msg, type, show: true }));
    toastTimer.current = setTimeout(() => setToastState((t) => ({ ...t, show: false })), 2400);
  }, []);
  useEffect(() => { if (error) toast(error, 'error'); }, [error, toast]);

  const openMenu = useCallback((e, items) => setMenu({ x: e.clientX, y: e.clientY, items }), []);
  const registerSearch = useCallback((items, focus) => { setSearchItems(items); focusRef.current = focus; }, []);
  const insetLeft = open ? 280 : 0;
  const who = session ? profileShort(meta?.profiles?.[session.profile], session.profile) : '';
  const page = NAV.find((n) => n.to === pathname)?.label || PRODUCT;

  const shell = { insetLeft, toast, openMenu, setTools, registerSearch, hits, openSettings: setSettings, theme };

  return (
    <Shell.Provider value={shell}>
      <Routes>
        <Route path="/" element={<Timeline />} />
        <Route path="/watch" element={<Watch />} />
        <Route path="/approvals" element={<Approvals />} />
        <Route path="/learning" element={<Learning />} />
        <Route path="/principles" element={<Principles />} />
        <Route path="/audit" element={<Audit />} />
        <Route path="/compare" element={<Compare />} />
        <Route path="/outputs" element={<Outputs />} />
        <Route path="/accuracy" element={<Accuracy />} />
        <Route path="*" element={<Timeline />} />
      </Routes>

      <Sidebar open={open} pinned={pinned} setPinned={(p) => { setPinned(p); if (p) setOpen(true); }} onSettings={() => setSettings('profile')} />
      <button type="button" className="sidebar-toggle" title="사이드바" aria-label="사이드바 열기와 닫기" aria-expanded={open} onClick={() => { setOpen(!open); if (open) setPinned(false); }}><Menu {...I18} /></button>

      <header className="topbar">
        <div className="topbar-group">
          <h1 className="topbar-canvas-name">{page}</h1>
          {who ? <button type="button" className="topbar-count" style={{ background: 'none', border: 'none', cursor: 'pointer' }} title="프로필 바꾸기" onClick={() => setSettings('profile')}>{who}</button> : null}
          {tools ? <><div className="topbar-sep" />{tools}</> : null}
          <div className="topbar-sep" />
          <button type="button" id="themeToggle" className={`topbar-btn ${theme === 'light' ? 'is-light' : ''}`} title="테마" aria-label={theme === 'light' ? '어두운 테마' : '밝은 테마'} onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}>
            <Moon className="moon" {...I18} />
            <Sun className="sun" {...I18} />
          </button>
          <div className="topbar-sep" />
          <button type="button" className="topbar-btn" title="찾기" aria-label="찾기" onClick={() => setSearch((s) => !s)}><Search {...I18} /></button>
        </div>
      </header>

      <SearchBar open={search} onClose={() => setSearch(false)} items={searchItems} onHits={setHits} focus={(id) => focusRef.current?.(id)} />
      <ContextMenu menu={menu} onClose={() => setMenu(null)} />
      <div className={`toast ${toastState.type} ${toastState.show ? 'show' : ''}`} role="status" aria-live="polite">{toastState.msg}</div>
      {settings ? <Settings tab={settings} setTab={setSettings} onClose={() => setSettings(null)} theme={theme} setTheme={setTheme} /> : null}
    </Shell.Provider>
  );
}
