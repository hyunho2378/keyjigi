import { end, tidy } from '../phrases.js';

// 사건 상세의 배운 원칙 칸: 이 사건이 따른 원칙과 이 사건에서 생긴 원칙
export function LearnedSections({ here = [], applied = [] }) {
  const a = applied.filter((p) => p && p.applied !== false);
  return (
    <>
      {a.length ? (
        <section className="settings-section">
          <h4>이번에 따른 배운 원칙</h4>
          {a.map((p, i) => <p key={p.rule_id || i} className="detail-text">{p.text ? end(tidy(p.text)) : p.rule_id}</p>)}
        </section>
      ) : null}
      {here.length ? (
        <section className="settings-section">
          <h4>이 일로 키지기가 새로 배운 원칙</h4>
          {here.map((p, i) => <p key={p.rule_id || i} className="detail-text">{p.text ? end(tidy(p.text)) : p.rule_id}</p>)}
        </section>
      ) : null}
    </>
  );
}

