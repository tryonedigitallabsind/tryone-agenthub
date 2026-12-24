import { Background, Controls, Handle, Position, ReactFlow, type Node, type NodeProps } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useEffect, useMemo, useState } from 'react';
import { makesLoop, newKey, removeNode } from './graph';
import { api, Badge, Field, go, Json, JsonBox, Loaded, Page, useAction, useLoad } from './lib';
import type { Agent, Task, Tool, WNode, Workflow } from './types';

const EMPTY: Workflow = { name: 'New workflow', description: '', max_steps: 30, max_seconds: 300, nodes: [], connections: [] };

export function Workflows() {
  const state = useLoad<Workflow[]>('workflows');
  const { run, view } = useAction();
  return (
    <Page title="Orchestration" actions={<button className="primary" onClick={() => go('/builder/new')}>New workflow</button>}>
      {view}
      <Loaded state={state}>{(rows) => rows.length ? <div className="grid">{rows.map((w) => (
        <article className="card" key={w.id}>
          <h2>{w.name}</h2><p>{w.description}</p><p className="muted">{w.nodes.length} nodes · {w.connections.length} connections</p>
          <div className="row"><button onClick={() => go(`/builder/${w.id}`)}>Open builder</button>
            <button className="danger" onClick={() => confirm(`Delete ${w.name}?`) && run(async () => { await api(`workflows/${w.id}`, 'DELETE'); await state.reload(); })}>Delete</button></div>
        </article>))}</div> : <p className="empty">No workflows yet.</p>}</Loaded>
    </Page>
  );
}

type FlowNode = Node<{ node: WNode; subtitle: string; status?: string }, 'step'>;

function StepNode({ data, selected }: NodeProps<FlowNode>) {
  const condition = data.node.type === 'condition';
  return (
    <div className={`step ${condition ? 'condition' : ''} ${selected ? 'selected' : ''}`}>
      <Handle type="target" position={Position.Left} />
      <small>{data.node.type}</small>
      <div>{data.node.label || data.node.key}</div>
      <small>{data.subtitle}</small>
      {data.status && <Badge status={data.status} />}
      {condition ? <>
        <Handle type="source" position={Position.Right} id="true" style={{ top: '30%' }} /><span className="branch" style={{ top: '18%' }}>yes</span>
        <Handle type="source" position={Position.Right} id="false" style={{ top: '70%' }} /><span className="branch" style={{ top: '62%' }}>no</span>
      </> : <Handle type="source" position={Position.Right} id="" />}
    </div>
  );
}
const nodeTypes = { step: StepNode };

export function Builder({ id }: { id: string }) {
  const tools = useLoad<Tool[]>('tools');
  const agents = useLoad<Agent[]>('agents');
  const [flow, setFlow] = useState<Workflow | null>(id === 'new' ? EMPTY : null);
  const [saved, setSaved] = useState(id === 'new' ? '' : null as string | null);
  const [selected, setSelected] = useState('');
  const [text, setText] = useState('');
  const [task, setTask] = useState<Task>();
  const [badJson, setBadJson] = useState(false);
  const { run, view } = useAction();

  useEffect(() => {
    if (id === 'new') return;
    run(async () => { const w = await api<Workflow & { updated_at?: string }>(`workflows/${id}`); delete w.updated_at; setFlow(w); setSaved(JSON.stringify(w)); });
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Follow a running test until it stops.
  useEffect(() => {
    if (!task || !['queued', 'running', 'waiting_approval'].includes(task.status)) return;
    const timer = setTimeout(() => api<Task>(`tasks/${task.id}`).then(setTask), 800);
    return () => clearTimeout(timer);
  }, [task]);

  const statuses = useMemo(() => Object.fromEntries((task?.steps ?? []).filter((s) => s.key.startsWith('n:')).map((s) => [s.key.slice(2).split('/')[0], s.status])), [task]);

  if (!flow) return <Page title="Builder">{view}<p className="muted">Loading…</p></Page>;
  const dirty = saved !== JSON.stringify(flow);
  const node = flow.nodes.find((n) => n.key === selected);
  const change = (patch: Partial<WNode>) => setFlow({ ...flow, nodes: flow.nodes.map((n) => (n.key === selected ? { ...n, ...patch } : n)) });
  const setting = (patch: Record<string, unknown>) => change({ settings: { ...node!.settings, ...patch } });
  const subtitle = (n: WNode) => n.type === 'agent' ? agents.data?.find((a) => a.id === n.settings.agent_id)?.name ?? 'choose an agent'
    : n.type === 'tool' ? n.settings.tool || 'choose a tool' : `${n.settings.value || ''} ${n.settings.op || ''} ${n.settings.expect || ''}`.slice(0, 40);

  const add = (type: WNode['type']) => {
    const key = newKey(type, flow.nodes);
    const settings = type === 'agent' ? { agent_id: agents.data?.[0]?.id, input: '{{previous}}' }
      : type === 'tool' ? { tool: 'text_format', args: { text: '{{input.text}}', operation: 'upper' } }
      : { value: '{{previous}}', op: 'not_empty', expect: '' };
    setFlow({ ...flow, nodes: [...flow.nodes, { key, type, label: '', settings, x: 60 + (flow.nodes.length % 4) * 240, y: 60 + Math.floor(flow.nodes.length / 4) * 140 }] });
    setSelected(key); setBadJson(false);
  };

  const save = async () => {
    let ok = false;
    await run(async () => {
      const w = await api<Workflow & { updated_at?: string }>(flow.id ? `workflows/${flow.id}` : 'workflows', flow.id ? 'PUT' : 'POST', { ...flow, id: undefined });
      delete w.updated_at;
      setFlow(w); setSaved(JSON.stringify(w)); ok = true;
      if (!flow.id) window.history.replaceState(null, '', `#/builder/${w.id}`);
    }, 'Workflow saved.');
    return ok;
  };
  const test = () => run(async () => {
    const created = await api<Task>('tasks', 'POST', { workflow_id: flow.id, input: { text } });
    setTask(await api<Task>(`tasks/${created.id}`));
  });

  const rfNodes: FlowNode[] = flow.nodes.map((n) => ({ id: n.key, type: 'step', position: { x: n.x, y: n.y }, selected: n.key === selected, data: { node: n, subtitle: subtitle(n), status: statuses[n.key] } }));
  const rfEdges = flow.connections.map((c) => ({ id: `${c.source}:${c.branch}:${c.target}`, source: c.source, target: c.target, sourceHandle: c.branch, label: c.branch ? (c.branch === 'true' ? 'yes' : 'no') : undefined }));

  return (
    <div className="editor">
      <div className="toolbar">
        <input className="title" aria-label="Workflow name" value={flow.name} onChange={(e) => setFlow({ ...flow, name: e.target.value })} />
        <span className="muted">{dirty ? 'unsaved changes' : 'saved'}</span><span className="spacer" />
        <input aria-label="Test input" placeholder="Test input text" value={text} onChange={(e) => setText(e.target.value)} />
        <button onClick={test} disabled={dirty || !flow.id}>Run</button>
        <button className="primary" onClick={save} disabled={badJson}>Save</button>
      </div>
      {view}
      <div className="workspace">
        <div className="palette" aria-label="Add nodes">
          <h3>Add</h3>
          <button onClick={() => add('agent')}>Agent node</button>
          <button onClick={() => add('tool')}>Tool node</button>
          <button onClick={() => add('condition')}>Condition node</button>
          <p className="muted">Drag from a right-hand dot to another node to set the order.</p>
        </div>
        <div className="canvas">
          <ReactFlow nodes={rfNodes} edges={rfEdges} nodeTypes={nodeTypes} colorMode="dark" fitView fitViewOptions={{ maxZoom: 1 }}
            onNodesChange={(changes) => setFlow((f) => f && changes.reduce((acc, c) => (c.type === 'position' && c.position
              ? { ...acc, nodes: acc.nodes.map((n) => (n.key === c.id ? { ...n, x: Math.round(c.position!.x), y: Math.round(c.position!.y) } : n)) } : acc), f))}
            onNodeClick={(_, n) => { setSelected(n.id); setBadJson(false); }} onPaneClick={() => { setSelected(''); setBadJson(false); }}
            onEdgeClick={(_, e) => setFlow({ ...flow, connections: flow.connections.filter((c) => `${c.source}:${c.branch}:${c.target}` !== e.id) })}
            onConnect={(c) => {
              const branch = (c.sourceHandle ?? '') as '' | 'true' | 'false';
              if (makesLoop(flow.connections, c.source, c.target)) { run(async () => { throw new Error('That connection would create a loop.'); }); return; }
              if (!flow.connections.some((x) => x.source === c.source && x.target === c.target && x.branch === branch))
                setFlow({ ...flow, connections: [...flow.connections, { source: c.source, target: c.target, branch }] });
            }}>
            <Background /><Controls />
          </ReactFlow>
          {!flow.nodes.length && <p className="hint">Add an agent or tool node to begin.</p>}
        </div>
        <aside className="config">
          {node ? <div key={node.key}>
            <h2>{node.key}</h2>
            <Field label="Label"><input value={node.label} onChange={(e) => change({ label: e.target.value })} /></Field>
            {node.type === 'agent' && <>
              <Field label="Agent"><select value={node.settings.agent_id ?? ''} onChange={(e) => setting({ agent_id: Number(e.target.value) })}>{agents.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
              <Field label="Agent input" help="{{input.text}}, {{previous}} or {{nodes.NAME.answer}}"><textarea rows={3} value={node.settings.input ?? ''} onChange={(e) => setting({ input: e.target.value })} /></Field>
            </>}
            {node.type === 'tool' && <>
              <Field label="Tool"><select value={node.settings.tool} onChange={(e) => setting({ tool: e.target.value })}>{tools.data?.filter((t) => t.id !== 'handoff').map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></Field>
              <JsonBox label="Arguments (JSON)" value={node.settings.args} onChange={(args, ok) => { setBadJson(!ok); if (ok) setting({ args }); }} />
              <label className="check"><input type="checkbox" checked={!!node.settings.require_approval} onChange={(e) => setting({ require_approval: e.target.checked })} /> Ask me before running</label>
            </>}
            {node.type === 'condition' && <>
              <Field label="Value"><input value={node.settings.value ?? ''} onChange={(e) => setting({ value: e.target.value })} /></Field>
              <Field label="Comparison"><select value={node.settings.op} onChange={(e) => setting({ op: e.target.value })}>{['equals', 'not_equals', 'contains', 'not_contains', 'greater', 'less', 'empty', 'not_empty'].map((o) => <option key={o}>{o}</option>)}</select></Field>
              <Field label="Compare with"><input value={node.settings.expect ?? ''} onChange={(e) => setting({ expect: e.target.value })} /></Field>
            </>}
            {node.type === 'tool' && <Field label="Retries if it fails"><input type="number" min={0} max={3} value={node.settings.retries ?? 0} onChange={(e) => setting({ retries: Number(e.target.value) })} /></Field>}
            {node.type !== 'condition' && <label className="check"><input type="checkbox" checked={!!node.settings.continue_on_error} onChange={(e) => setting({ continue_on_error: e.target.checked })} /> Continue if this node fails</label>}
            <button className="danger" onClick={() => { setFlow(removeNode(flow, node.key)); setSelected(''); setBadJson(false); }}>Delete node</button>
          </div> : <>
            <Field label="Description"><textarea rows={3} value={flow.description} onChange={(e) => setFlow({ ...flow, description: e.target.value })} /></Field>
            <Field label="Maximum steps"><input type="number" min={1} max={100} value={flow.max_steps} onChange={(e) => setFlow({ ...flow, max_steps: Number(e.target.value) })} /></Field>
            <Field label="Maximum seconds"><input type="number" min={5} max={1800} value={flow.max_seconds} onChange={(e) => setFlow({ ...flow, max_seconds: Number(e.target.value) })} /></Field>
            <p className="muted">Click a node to configure it. Click a connection to remove it.</p>
          </>}
          {task && <section data-testid="run">
            <h3>Last run</h3>
            <p><Badge status={task.status} /> <a href={`#/tasks/${task.id}`}>open execution #{task.id}</a></p>
            {task.error && <p className="alert">{task.error}</p>}
            {task.output && <><p className="muted">Path: {task.output.ran?.join(' → ')}</p><Json value={task.output.results} /></>}
          </section>}
        </aside>
      </div>
    </div>
  );
}
