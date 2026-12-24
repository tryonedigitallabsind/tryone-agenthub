import { useState, type FormEvent } from 'react';
import { api, Badge, Field, go, Json, JsonBox, Loaded, Page, useAction, useLoad, when } from './lib';
import type { Agent, Approval, Task, Tool, Workflow } from './types';

const Bars = ({ rows }: { rows: { name: string; count: number }[] }) => {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return rows.length === 0 ? <p className="muted">Nothing yet.</p> : (
    <ul className="plain bars">{rows.map((r) => <li key={r.name}><span>{r.name}</span><i style={{ width: `${(r.count / max) * 100}%` }} /><span>{r.count}</span></li>)}</ul>
  );
};

function TaskTable({ tasks }: { tasks: Task[] }) {
  if (!tasks.length) return <p className="empty">No tasks yet. Run an agent or a workflow to see it here.</p>;
  return (
    <div className="card table-wrap"><table>
      <thead><tr><th>Task</th><th>Status</th><th>Created</th><th>Duration</th></tr></thead>
      <tbody>{tasks.map((t) => <tr key={t.id}><td><a href={`#/tasks/${t.id}`}>#{t.id} {t.title}</a></td><td><Badge status={t.status} /></td><td>{when(t.created_at)}</td><td>{t.duration_seconds}s</td></tr>)}</tbody>
    </table></div>
  );
}

export function Dashboard() {
  const state = useLoad<any>('dashboard', 5000);
  return (
    <Page title="Dashboard">
      <Loaded state={state}>{(d) => <>
        <div className="stats">
          {[['Agents', d.agents], ['Active agents', d.active_agents], ['Tasks', d.tasks], ['Running', d.by_status.running || 0],
            ['Completed', d.by_status.completed || 0], ['Failed', d.by_status.failed || 0], ['Pending approvals', d.pending_approvals], ['Avg. duration', `${d.average_seconds}s`]]
            .map(([label, value]) => <div className="card stat" key={label}><span>{label}</span><strong>{value}</strong></div>)}
        </div>
        <div className="grid two">
          <section className="card"><h2>Tool usage</h2><Bars rows={d.tool_usage} /></section>
          <section className="card"><h2>Agent activity</h2><Bars rows={d.agent_activity} /></section>
        </div>
        <h2>Recent executions</h2>
        <TaskTable tasks={d.recent} />
      </>}</Loaded>
    </Page>
  );
}

export function Tasks() {
  const [status, setStatus] = useState('');
  const tasks = useLoad<Task[]>(`tasks?status=${status}`, 3000);
  const agents = useLoad<Agent[]>('agents');
  const flows = useLoad<Workflow[]>('workflows');
  const [target, setTarget] = useState('');
  const [text, setText] = useState('');
  const { run, view } = useAction();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const [kind, id] = target.split(':');
    run(async () => {
      const task = await api<Task>('tasks', 'POST', { [kind]: Number(id), input: { text } });
      go(`/tasks/${task.id}`);
    });
  };
  return (
    <Page title="Task manager">
      <form className="card" onSubmit={submit}>
        <h2>Run something</h2>{view}
        <Field label="Agent or workflow">
          <select value={target} onChange={(e) => setTarget(e.target.value)} required>
            <option value="">Choose…</option>
            <optgroup label="Agents">{agents.data?.filter((a) => a.active).map((a) => <option key={a.id} value={`agent_id:${a.id}`}>{a.name}</option>)}</optgroup>
            <optgroup label="Workflows">{flows.data?.map((w) => <option key={w.id} value={`workflow_id:${w.id}`}>{w.name}</option>)}</optgroup>
          </select>
        </Field>
        <Field label="Task text" help="Agents read this as {{input.text}}."><textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} /></Field>
        <button className="primary">Run task</button>
      </form>
      <div className="row filters">
        <select aria-label="Status filter" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {['queued', 'running', 'waiting_approval', 'paused', 'completed', 'failed', 'cancelled'].map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}
        </select>
      </div>
      <Loaded state={tasks}>{(rows) => <TaskTable tasks={rows} />}</Loaded>
    </Page>
  );
}

function ApprovalCard({ a, onDone }: { a: Approval; onDone: () => void }) {
  const { run, view } = useAction();
  const decide = (approve: boolean) => run(async () => { await api(`approvals/${a.id}`, 'POST', { approve }); onDone(); });
  return (
    <section className="card" data-testid="approval">
      <div className="row"><h2>{a.reason}</h2><span className="spacer" /><Badge status={a.status} /></div>
      <p className="muted">Tool {a.tool_id} · <a href={`#/tasks/${a.task_id}`}>task #{a.task_id}</a> · asked {when(a.created_at)}{a.decided_by && ` · ${a.status} by ${a.decided_by} ${when(a.decided_at)}`}</p>
      <Json value={a.args} />{view}
      {a.status === 'pending' && <div className="row"><button className="primary" onClick={() => decide(true)}>Approve</button><button className="danger" onClick={() => decide(false)}>Reject</button></div>}
    </section>
  );
}

export function Approvals() {
  const state = useLoad<Approval[]>('approvals', 4000);
  return (
    <Page title="Approval queue">
      <Loaded state={state}>{(rows) => rows.length ? <>{rows.map((a) => <ApprovalCard key={a.id} a={a} onDone={state.reload} />)}</> : <p className="empty">Nothing is waiting. Actions that send data outside or delete and overwrite files appear here first.</p>}</Loaded>
    </Page>
  );
}

export function TaskDetail({ id }: { id: string }) {
  const state = useLoad<Task>(`tasks/${id}`, 1500);
  const { run, view } = useAction();
  const act = (action: string) => run(async () => {
    const task = await api<Task>(`tasks/${id}/${action}`, 'POST');
    if (action === 'retry') go(`/tasks/${task.id}`); else await state.reload();
  });
  return (
    <Page title={`Execution #${id}`}>
      {view}
      <Loaded state={state}>{(t) => <>
        <div className="row">
          <strong>{t.title}</strong><Badge status={t.status} /><span className="muted">{t.duration_seconds}s</span><span className="spacer" />
          {['queued', 'running'].includes(t.status) && <button onClick={() => act('pause')}>Pause</button>}
          {t.status === 'paused' && <button onClick={() => act('resume')}>Start / resume</button>}
          {['queued', 'running', 'paused', 'waiting_approval'].includes(t.status) && <button className="danger" onClick={() => act('cancel')}>Cancel</button>}
          {['failed', 'cancelled'].includes(t.status) && <button onClick={() => act('retry')}>Retry</button>}
        </div>
        {t.error && <p className="alert">{t.error}</p>}
        {t.approvals?.filter((a) => a.status === 'pending').map((a) => <ApprovalCard key={a.id} a={a} onDone={state.reload} />)}
        {t.output && <section className="card" data-testid="result"><h2>Result</h2><Json value={t.output.answer ?? t.output.results} /></section>}
        <section className="card"><h2>Input</h2><Json value={t.input} /></section>
        <h2>Steps</h2>
        {!t.steps?.length && <p className="muted">No steps yet.</p>}
        {t.steps?.map((s) => (
          <details className="card step-log" key={s.key}>
            <summary>{s.number}. {s.tool_id || s.kind} <Badge status={s.status} /> <span className="muted">{s.duration_ms} ms</span></summary>
            {s.error && <p className="alert">{s.error}</p>}
            <div className="split"><div><h3>Input</h3><Json value={s.args} /></div><div><h3>Output</h3><Json value={s.output} /></div></div>
          </details>))}
      </>}</Loaded>
    </Page>
  );
}

function ToolCard({ tool, admin, reload }: { tool: Tool; admin: boolean; reload: () => void }) {
  const [args, setArgs] = useState<unknown>({});
  const [valid, setValid] = useState(true);
  const [out, setOut] = useState<unknown>();
  const { run, view } = useAction();
  return (
    <article className="card">
      <div className="row"><h2>{tool.name}</h2><span className="spacer" /><Badge status={tool.enabled ? 'active' : 'paused'} /></div>
      <p>{tool.description}</p>
      <p className="muted"><code>{tool.id}</code> · {tool.source} · {tool.timeout_seconds}s limit · {tool.permissions.join(', ') || 'no permissions'}</p>
      <details><summary>Input and output schema</summary><Json value={{ input: tool.input_schema, output: tool.output_schema }} /></details>
      {tool.triable && tool.enabled && <details><summary>Try it</summary>
        <JsonBox label={`Arguments for ${tool.name}`} value={{}} onChange={(v, ok) => { setArgs(v); setValid(ok); }} />
        <button disabled={!valid} onClick={() => run(async () => setOut((await api(`tools/${tool.id}/run`, 'POST', { args })).output))}>Run tool</button>
        {out !== undefined && <Json value={out} />}
      </details>}
      {view}
      {admin && <button onClick={() => run(async () => { await api(`tools/${tool.id}`, 'PATCH', { enabled: !tool.enabled }); reload(); })}>{tool.enabled ? 'Disable' : 'Enable'}</button>}
    </article>
  );
}

export function Tools({ admin }: { admin: boolean }) {
  const state = useLoad<Tool[]>('tools');
  return <Page title="Tool registry"><Loaded state={state}>{(rows) => <div className="grid">{rows.map((t) => <ToolCard key={t.id} tool={t} admin={admin} reload={state.reload} />)}</div>}</Loaded></Page>;
}

export function Memory() {
  const [q, setQ] = useState('');
  const state = useLoad<any[]>(`memory?q=${encodeURIComponent(q)}`);
  const agents = useLoad<Agent[]>('agents');
  const blank = { id: 0, agent_id: null as number | null, key: '', content: '', expires_days: '' };
  const [form, setForm] = useState(blank);
  const { run, view } = useAction();
  const save = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      await api(form.id ? `memory/${form.id}` : 'memory', form.id ? 'PUT' : 'POST', { agent_id: form.agent_id, key: form.key, content: form.content, expires_days: form.expires_days ? Number(form.expires_days) : null });
      setForm(blank); await state.reload();
    }, 'Saved.');
  };
  const name = (id: number | null) => (id ? agents.data?.find((a) => a.id === id)?.name ?? `#${id}` : 'Shared knowledge');
  return (
    <Page title="Memory manager" actions={<a href="/api/export" download>Download backup (JSON)</a>}>
      <form className="card" onSubmit={save}>
        <h2>{form.id ? 'Edit memory' : 'Add memory'}</h2>{view}
        <Field label="Who can read it" help="Agents only see their own notes and shared knowledge you add here.">
          <select value={form.agent_id ?? ''} onChange={(e) => setForm({ ...form, agent_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">All my agents (shared knowledge)</option>{agents.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </Field>
        <Field label="Title"><input value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value })} required maxLength={120} /></Field>
        <Field label="Content"><textarea rows={3} value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} required maxLength={5000} /></Field>
        <Field label="Delete after (days)" help="Leave empty to keep it."><input type="number" min={1} value={form.expires_days} onChange={(e) => setForm({ ...form, expires_days: e.target.value })} /></Field>
        <div className="row"><button className="primary">Save memory</button>{form.id > 0 && <button type="button" onClick={() => setForm(blank)}>Cancel edit</button>}</div>
      </form>
      <input type="search" placeholder="Search memory" aria-label="Search memory" value={q} onChange={(e) => setQ(e.target.value)} />
      <Loaded state={state}>{(rows) => rows.length ? <>{rows.map((m) => (
        <article className="card" key={m.id}>
          <div className="row"><h2>{m.key}</h2><span className="spacer" /><span className="muted">{name(m.agent_id)}</span></div>
          <p>{m.content}</p>
          <div className="row"><small className="muted">updated {when(m.updated_at)}{m.expires_at && ` · expires ${when(m.expires_at)}`}</small><span className="spacer" />
            <button onClick={() => setForm({ id: m.id, agent_id: m.agent_id, key: m.key, content: m.content, expires_days: '' })}>Edit</button>
            <button className="danger" onClick={() => confirm('Delete this memory?') && run(async () => { await api(`memory/${m.id}`, 'DELETE'); await state.reload(); })}>Delete</button></div>
        </article>))}</> : <p className="empty">No memory entries{q && ' match your search'}.</p>}</Loaded>
    </Page>
  );
}

export function Files() {
  const state = useLoad<{ name: string; size: number }[]>('files');
  const [name, setName] = useState('');
  const [content, setContent] = useState('');
  const { run, view } = useAction();
  const save = (n: string, c: string) => run(async () => { await api('files', 'POST', { name: n, content: c }); setName(''); setContent(''); await state.reload(); }, `Saved ${n}.`);
  return (
    <Page title="Approved folder">
      <p className="muted">File tools can only touch the files listed here. Text types: txt, md, csv, json, log.</p>
      <form className="card" onSubmit={(e) => { e.preventDefault(); save(name, content); }}>
        {view}
        <Field label="Upload a text file"><input type="file" accept=".txt,.md,.csv,.json,.log" onChange={async (e) => { const f = e.target.files?.[0]; if (f) await save(f.name, await f.text()); e.target.value = ''; }} /></Field>
        <Field label="Or create one — file name"><input value={name} onChange={(e) => setName(e.target.value)} placeholder="notes.txt" required /></Field>
        <Field label="Content"><textarea rows={4} value={content} onChange={(e) => setContent(e.target.value)} /></Field>
        <button className="primary">Save file</button>
      </form>
      <Loaded state={state}>{(rows) => rows.length ? <div className="card table-wrap"><table><tbody>{rows.map((f) => <tr key={f.name}><td>{f.name}</td><td>{f.size} bytes</td><td><button className="danger" onClick={() => confirm(`Delete ${f.name}?`) && run(async () => { await api(`files/${encodeURIComponent(f.name)}`, 'DELETE'); await state.reload(); })}>Delete</button></td></tr>)}</tbody></table></div> : <p className="empty">The folder is empty.</p>}</Loaded>
    </Page>
  );
}

export function Models({ admin }: { admin: boolean }) {
  const state = useLoad<{ default_url: string; items: any[] }>('models');
  const [status, setStatus] = useState<any>();
  const [form, setForm] = useState({ name: '', base_url: '', model: '', temperature: 0.2, max_tokens: 800, timeout_seconds: 90 });
  const { run, view } = useAction();
  const check = (id?: number) => run(async () => setStatus(await api(`models/status${id ? `?model_id=${id}` : ''}`)));
  return (
    <Page title="Local model settings" actions={<button onClick={() => check()}>Check Ollama</button>}>
      <p className="muted">AgentHub ships no language model. Agents in rules mode work without one. To use model mode, install Ollama yourself, download a model, and add it here.</p>
      {view}
      {status && <p className={status.available ? 'note' : 'alert'} role="status">{status.available ? `Ollama is running at ${status.base_url}. Installed models: ${status.models.join(', ') || 'none yet'}` : `${status.error} at ${status.base_url}`}</p>}
      <Loaded state={state}>{(d) => <>
        {d.items.map((m) => <article className="card row" key={m.id}><strong>{m.name}</strong><span className="muted">{m.model} at {m.base_url} · temperature {m.temperature} · {m.max_tokens} tokens · {m.timeout_seconds}s</span><span className="spacer" />
          <button onClick={() => check(m.id)}>Status</button>{admin && <button className="danger" onClick={() => run(async () => { await api(`models/${m.id}`, 'DELETE'); await state.reload(); })}>Delete</button>}</article>)}
        {!d.items.length && <p className="empty">No model configured.</p>}
        {admin && <form className="card" onSubmit={(e) => { e.preventDefault(); run(async () => { await api('models', 'POST', { ...form, base_url: form.base_url || d.default_url }); setForm({ ...form, name: '', model: '' }); await state.reload(); }, 'Model saved.'); }}>
          <h2>Add an Ollama model</h2>
          <Field label="Name"><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></Field>
          <Field label="Model" help="As shown by: ollama list"><input value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} required placeholder="llama3.2" /></Field>
          <Field label="Endpoint"><input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder={d.default_url} /></Field>
          <Field label="Temperature"><input type="number" step="0.1" min={0} max={2} value={form.temperature} onChange={(e) => setForm({ ...form, temperature: Number(e.target.value) })} /></Field>
          <Field label="Token limit"><input type="number" min={16} max={8000} value={form.max_tokens} onChange={(e) => setForm({ ...form, max_tokens: Number(e.target.value) })} /></Field>
          <Field label="Timeout (seconds)"><input type="number" min={5} max={600} value={form.timeout_seconds} onChange={(e) => setForm({ ...form, timeout_seconds: Number(e.target.value) })} /></Field>
          <button className="primary">Add model</button>
        </form>}
      </>}</Loaded>
    </Page>
  );
}

export function Security({ admin }: { admin: boolean }) {
  const settings = useLoad<any>('settings');
  const tokens = useLoad<any[]>('auth/tokens');
  const trail = useLoad<any[]>('audit');
  const [label, setLabel] = useState('');
  const [token, setToken] = useState('');
  const [days, setDays] = useState('');
  const { run, view } = useAction();
  return (
    <Page title="Security settings">
      {view}
      <Loaded state={settings}>{(s) => <section className="card">
        <h2>How this installation is protected</h2>
        <ul>
          <li>Allowed host names: {s.allowed_hosts.join(', ')}</li>
          <li>Private addresses the HTTP tool may reach: {s.allowed_private_hosts.join(', ') || 'none'}</li>
          <li>New account registration: {s.registration_open ? 'open' : 'closed'}</li>
          <li>Plugins loaded: {s.plugins.join(', ') || 'none'}</li>
          <li>There is no tool that runs shell commands or code.</li>
        </ul>
        {admin && <div className="row"><label>Keep execution logs for <input type="number" min={1} aria-label="Log retention days" style={{ width: 90 }} value={days || s.log_retention_days} onChange={(e) => setDays(e.target.value)} /> days</label>
          <button onClick={() => run(() => api('settings/retention', 'PUT', { log_retention_days: Number(days || s.log_retention_days) }), 'Saved.')}>Save</button></div>}
      </section>}</Loaded>
      <section className="card">
        <h2>API tokens</h2>
        <p className="muted">For scripts. A token can run tasks but can never approve actions.</p>
        <div className="row"><input aria-label="Token name" placeholder="Token name" value={label} onChange={(e) => setLabel(e.target.value)} /><button disabled={!label} onClick={() => run(async () => { setToken((await api('auth/tokens', 'POST', { label })).token); setLabel(''); await tokens.reload(); })}>Create token</button></div>
        {token && <p className="note">Copy it now, it is not shown again: <code>{token}</code></p>}
        <ul className="plain">{tokens.data?.map((t) => <li key={t.id}>{t.label}<span className="muted">expires {when(t.expires_at)}</span><button className="danger" onClick={() => run(async () => { await api(`auth/tokens/${t.id}`, 'DELETE'); await tokens.reload(); })}>Revoke</button></li>)}</ul>
      </section>
      <h2>Audit log</h2>
      <Loaded state={trail}>{(rows) => <div className="card table-wrap"><table><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Detail</th></tr></thead><tbody>{rows.map((a) => <tr key={a.id}><td>{when(a.created_at)}</td><td>{a.username}</td><td>{a.action}</td><td>{a.detail}</td></tr>)}</tbody></table></div>}</Loaded>
    </Page>
  );
}
