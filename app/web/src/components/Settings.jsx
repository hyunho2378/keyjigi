import { Database, Palette, User } from 'lucide-react';
import { useStore } from '../store.jsx';
import { Modal, ModalHead } from './Detail.jsx';
import { profileShort } from './ui.jsx';

// KnotPad 설정 모달: 머리, 탭 3개, 항목마다 h4 와 선택 단추 묶음
export function useRunMode() {
  const { meta, runMode } = useStore();
  return runMode || meta?.run_sets?.[0]?.mode || null;
}
export function runSetName(meta, mode) {
  const s = (meta?.run_sets || []).find((x) => x.mode === mode);
  if (!s) return mode || '';
  return s.mode === 'local' && s.model ? `${s.name} ${s.model.replace(/^ollama:/, '')}` : s.name;
}

function Options({ value, options, onChange, label }) {
  return (
    <div className="settings-option-group" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} className={`settings-option-btn ${value === o.value ? 'active' : ''}`} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

const TABS = [
  { id: 'profile', label: '프로필', icon: User },
  { id: 'view', label: '화면', icon: Palette },
  { id: 'runs', label: '재생 기록', icon: Database },
];

export default function Settings({ tab, setTab, onClose, theme, setTheme }) {
  const { meta, session, start, setRunMode } = useStore();
  const mode = useRunMode();
  const ids = Object.keys(meta?.profiles || {});
  return (
    <Modal onClose={onClose} label="설정">
      <ModalHead title="설정" onClose={onClose} />
      <div className="settings-tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} className={`settings-tab ${tab === t.id ? 'active' : ''}`} onClick={() => setTab(t.id)}><t.icon size={16} />{t.label}</button>
        ))}
      </div>
      <div className="settings-content">
        {tab === 'profile' ? (
          <div className="settings-panel" key="profile">
            <section className="settings-section">
              <h4>누구의 원칙으로 볼까요?</h4>
              <Options label="프로필" value={session?.profile} onChange={(id) => { if (id !== session?.profile) start(id); }} options={ids.map((id) => ({ value: id, label: profileShort(meta.profiles[id], id) }))} />
            </section>
            {ids.map((id) => (
              <section key={id} className="settings-section">
                <h4>{profileShort(meta.profiles[id], id)}의 원칙</h4>
                {(meta.profiles[id].rules || []).map((r) => <p key={r.id} className="settings-description" style={{ marginBottom: 4 }}>{r.label || r.summary || r.text || r.explain || r.type}</p>)}
              </section>
            ))}
          </div>
        ) : null}
        {tab === 'view' ? (
          <div className="settings-panel" key="view">
            <section className="settings-section">
              <h4>테마</h4>
              <Options label="테마" value={theme} onChange={setTheme} options={[{ value: 'dark', label: '어두운 테마' }, { value: 'light', label: '밝은 테마' }]} />
            </section>
            <section className="settings-section">
              <h4>판정 색 표시</h4>
            </section>
          </div>
        ) : null}
        {tab === 'runs' ? (
          <div className="settings-panel" key="runs">
            <section className="settings-section">
              <h4>프로필 비교와 결과물 그리고 정확도에 쓸 기록</h4>
              <Options label="재생 기록" value={mode} onChange={setRunMode} options={(meta?.run_sets || []).map((s) => ({ value: s.mode, label: runSetName(meta, s.mode) }))} />
            </section>
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
