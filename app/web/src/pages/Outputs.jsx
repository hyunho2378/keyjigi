import { Eye, Maximize } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api.js';
import { useShell } from '../App.jsx';
import Canvas from '../canvas/Canvas.jsx';
import { COL_GAP, MEMO_W, ROW_GAP, estimate } from '../canvas/layout.js';
import { Modal, ModalHead } from '../components/Detail.jsx';
import Diff from '../components/Diff.jsx';
import Markdown from '../components/Markdown.jsx';
import { runSetName, useRunMode } from '../components/Settings.jsx';
import { fmtAt } from '../components/ui.jsx';
import { OUTPUT_KIND } from '../copy.js';
import { headline } from '../phrases.js';
import { useStore } from '../store.jsx';

// 결과물 3종을 큰 키워드로 나란히 두고, 파일 하나하나를 그 아래 메모로 이어 붙인다
const KINDS = ['runbook', 'pr_draft', 'cost_report'];
const KIND_COLOR = { runbook: 'purple', pr_draft: 'green', cost_report: 'orange' };

function placeTree(nodes, sizes) {
  const out = {};
  KINDS.forEach((k, c) => {
    const x = c * (MEMO_W + 64 + COL_GAP);
    const chip = nodes.find((n) => n.id === `kind:${k}`);
    if (!chip) return;
    const sc = sizes[chip.id] || { w: 280, h: 56 };
    out[chip.id] = { x, y: 0, w: sc.w, h: sc.h };
    let y = sc.h + ROW_GAP;
    nodes.filter((n) => n.kind === k && n.type === 'memo').forEach((n) => {
      const s = sizes[n.id] || estimate(n);
      out[n.id] = { x: x + 64, y, w: s.w, h: s.h };
      y += s.h + 32;
    });
  });
  return out;
}

export default function Outputs() {
  const { meta, session } = useStore();
  const { insetLeft, setTools, registerSearch, hits, openMenu } = useShell();
  const mode = useRunMode();
  const canvas = useRef(null);
  const [items, setItems] = useState(null);
  const [open, setOpen] = useState(null);
  useEffect(() => { if (mode) api.outputs(mode).then((d) => setItems(d.items)); }, [mode]);
  const pid = session?.profile || 'A';

  const { nodes, edges, files } = useMemo(() => {
    const ns = [];
    const es = [];
    const fs = {};
    for (const k of KINDS) ns.push({ id: `kind:${k}`, type: 'keyword', big: true, title: OUTPUT_KIND[k], kind: k, color: KIND_COLOR[k] });
    (items || []).filter((it) => !it.profile || it.profile === pid).forEach((it, n) => {
      (it.outputs || []).forEach((o, j) => {
        if (!KINDS.includes(o.kind)) return;
        const id = `f${n}-${j}`;
        fs[id] = { o, it };
        ns.push({ id, type: 'memo', kind: o.kind, color: KIND_COLOR[o.kind], meta: fmtAt(it.event?.at), title: o.title, say: headline({ event_id: it.event_id, event: it.event }) });
        es.push({ id: `e-${id}`, from: `kind:${o.kind}`, to: id, fh: 'bottom', th: 'left' });
      });
    });
    return { nodes: ns, edges: es, files: fs };
  }, [items, pid]);

  useEffect(() => {
    registerSearch(nodes.map((n) => ({ id: n.id, text: [n.title, n.say].filter(Boolean).join(' ') })), (id) => canvas.current?.focus(id));
  }, [nodes, registerSearch]);
  useEffect(() => { setTools(<span className="topbar-count">{runSetName(meta, mode)}</span>); }, [meta, mode, setTools]);
  useEffect(() => () => setTools(null), [setTools]);
  const onOpen = useCallback((id) => { if (files[id]) setOpen(id); }, [files]);

  const cur = open ? files[open] : null;
  return (
    <>
      <Canvas
        ref={canvas}
        nodes={nodes}
        edges={edges}
        place={placeTree}
        selected={open}
        onOpen={onOpen}
        onItemContext={(e, id) => (files[id] ? openMenu(e, [{ label: '열어 보기', icon: Eye, run: () => setOpen(id) }]) : null)}
        onCanvasContext={(e) => openMenu(e, [{ label: '화면에 맞추기', icon: Maximize, run: () => canvas.current?.fit() }])}
        insetLeft={insetLeft}
        search={hits}
      />
      {cur ? (
        <Modal onClose={() => setOpen(null)} className="wide" color={KIND_COLOR[cur.o.kind]} label={cur.o.title}>
          <ModalHead title={cur.o.title} sub={`${fmtAt(cur.it.event?.at)}, ${headline({ event_id: cur.it.event_id, event: cur.it.event })}`} onClose={() => setOpen(null)} />
          <div className="settings-content">
            <div className="settings-panel">
              {cur.o.format === 'diff' ? <Diff text={cur.o.content} /> : null}
              {cur.o.diff ? <Diff text={cur.o.diff} /> : null}
              {cur.o.format !== 'diff' ? <Markdown text={cur.o.content} /> : null}
            </div>
          </div>
        </Modal>
      ) : null}
    </>
  );
}
