// 토큰: KnotPad style.css 의 :root 와 :root.light 값을 그대로 옮겼다(2026. 12. 19.).
// main.jsx 가 cssText() 를 문서 맨 앞에 심고, styles.css 는 변수 이름만 쓴다.
// 테마는 KnotPad 처럼 html 요소의 light 클래스로 바꾼다.

export const dark = {
  'bg-primary': '#09090b',
  'bg-secondary': '#18181b',
  'bg-card': '#1f1f23',
  'bg-hover': 'rgba(255, 255, 255, 0.06)',
  'bg-hover-solid': '#212126',
  'border-subtle': 'rgba(255, 255, 255, 0.08)',
  'border-active': 'rgba(255, 255, 255, 0.16)',
  'text-primary': '#fafafa',
  'text-secondary': 'rgba(255, 255, 255, 0.64)',
  'text-tertiary': 'rgba(255, 255, 255, 0.50)',
  'text-muted': 'rgba(255, 255, 255, 0.40)',
  'text-placeholder': 'rgba(255, 255, 255, 0.32)',
  'border-input': 'rgba(255, 255, 255, 0.28)',
  accent: '#3b82f6',
  'accent-solid': '#2563eb',
  'accent-glow': 'rgba(59, 130, 246, 0.24)',
  'accent-dim': 'rgba(59, 130, 246, 0.4)',
  'shadow-md': '0 1px 2px rgba(0,0,0,0.30), 0 4px 12px rgba(0,0,0,0.35), 0 8px 24px rgba(0,0,0,0.28)',
  'shadow-lg': '0 2px 4px rgba(0,0,0,0.30), 0 8px 20px rgba(0,0,0,0.40), 0 16px 48px rgba(0,0,0,0.40)',
  'grid-color': 'rgba(255, 255, 255, 0.03)',
  scrollbar: 'rgba(255, 255, 255, 0.16)',
  danger: '#ef4444',
  'radius-sm': '6px',
  'radius-md': '8px',
  'radius-lg': '14px',
  transition: '0.15s ease',
  'ease-smooth': 'cubic-bezier(0.2, 0, 0, 1)',
  'ease-spring': 'cubic-bezier(0.32, 0.72, 0, 1)',
  'tag-red': '#ef4444',
  'tag-orange': '#f97316',
  'tag-yellow': '#eab308',
  'tag-green': '#22c55e',
  'tag-blue': '#3b82f6',
  'tag-purple': '#8b5cf6',
  'tag-pink': '#ec4899',
  'conn-default': 'rgba(255, 255, 255, 0.35)',
  'conn-hover': 'rgba(255, 255, 255, 0.6)',
  'bg-thumbnail': '#1f1f23',
  'label-bg': '#1f1f23',
  'modal-scrim': 'rgba(9, 9, 11, 0.88)',
};

export const light = {
  'bg-primary': '#f4f4f5', 'bg-secondary': '#ffffff', 'bg-card': '#ffffff',
  'bg-hover': 'rgba(0, 0, 0, 0.04)',
  'bg-hover-solid': '#f5f5f5',
  'border-subtle': 'rgba(0, 0, 0, 0.08)', 'border-active': 'rgba(0, 0, 0, 0.16)',
  'text-primary': '#18181b', 'text-secondary': 'rgba(0, 0, 0, 0.56)',
  'text-tertiary': 'rgba(0, 0, 0, 0.45)', 'text-muted': 'rgba(0, 0, 0, 0.40)',
  'text-placeholder': 'rgba(0, 0, 0, 0.32)', 'border-input': 'rgba(0, 0, 0, 0.28)',
  accent: '#2563eb', 'accent-solid': '#2563eb', 'accent-glow': 'rgba(37, 99, 235, 0.16)', 'accent-dim': 'rgba(37, 99, 235, 0.3)',
  'shadow-md': '0 1px 2px rgba(0,0,0,0.04), 0 4px 12px rgba(0,0,0,0.06), 0 8px 24px rgba(0,0,0,0.05)',
  'shadow-lg': '0 2px 4px rgba(0,0,0,0.05), 0 8px 20px rgba(0,0,0,0.08), 0 16px 48px rgba(0,0,0,0.08)',
  'grid-color': 'rgba(0, 0, 0, 0.04)', scrollbar: 'rgba(0, 0, 0, 0.16)', danger: '#dc2626',
  'conn-default': 'rgba(0, 0, 0, 0.42)',
  'conn-hover': 'rgba(0, 0, 0, 0.5)',
  'bg-thumbnail': '#ececee',
  'tag-red': '#dc2626', 'tag-orange': '#c2410c', 'tag-yellow': '#a16207',
  'tag-green': '#15803d', 'tag-blue': '#2563eb', 'tag-purple': '#7c3aed', 'tag-pink': '#db2777',
  'label-bg': '#ffffff',
  'modal-scrim': 'rgba(0, 0, 0, 0.48)',
};

const block = (sel, t) => `${sel}{${Object.entries(t).map(([k, v]) => `--${k}:${v};`).join('')}}`;
export const cssText = () => block(':root', dark) + block(':root.light', light);

// 판정 색: KnotPad color_flag 태그 7색 가운데 4가지를 쓴다. 침묵은 색 없음
export const VERDICT_COLOR = { act: 'red', pending: 'blue', ask: 'blue', hold: 'yellow', silent: null };
