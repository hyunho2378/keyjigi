export default function Diff({ text }) {
  const lines = (text || '').replace(/\n$/, '').split('\n');
  return (
    <pre className="diff">
      {lines.map((l, i) => {
        let cls = '';
        if (/^(\+\+\+|---|diff |index )/.test(l)) cls = 'file';
        else if (l.startsWith('@@')) cls = 'hunk';
        else if (l.startsWith('+')) cls = 'add';
        else if (l.startsWith('-')) cls = 'del';
        return <div key={i} className={cls}>{l || ' '}</div>;
      })}
    </pre>
  );
}
