// 사건 상세의 배운 원칙 칸: 이 사건이 따른 원칙과 이 사건에서 생긴 원칙
export function LearnedSections({ here = [], applied = [] }) {
  const a = applied.filter((p) => p && p.applied !== false);
  return (
    <>
      {a.length ? (
        <section className="settings-section">
          <h4>따른 배운 원칙</h4>
          {a.map((p, i) => <p key={p.rule_id || i} className="detail-text">{p.text || p.rule_id}</p>)}
        </section>
      ) : null}
      {here.length ? (
        <section className="settings-section">
          <h4>여기서 배운 원칙</h4>
          {here.map((p, i) => <p key={p.rule_id || i} className="detail-text">{p.text || p.rule_id}</p>)}
        </section>
      ) : null}
    </>
  );
}

