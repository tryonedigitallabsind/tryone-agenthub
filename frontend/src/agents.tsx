import { useEffect, useState } from 'react';
import { api, Badge, Field, go, Json, JsonBox, Loaded, Page, useAction, useLoad, when } from './lib';
import type { Agent, PlayStep, Tool } from './types';

export const ROLES = ['Research', 'Writing', 'Coding Assistant', 'Data Analyst', 'Document Assistant', 'Planning', 'Customer Support', 'Coordinator'];
const BLANK: Omit<Agent, 'id'> = {
  name: '', role: '', instructions: '', capabilities: [], mode: 'rules', active: true, tools: [], playbook: [], output_template: '',
  max_steps: 8, max_seconds: 120, memory_enabled: false, remember_history: false, retention_days: 30, model_id: null,
};

export function AgentLibrary() {
  const state = useLoad<Agent[]>('agents');
  const { run, view } = useAction();
  const post = (path: string) => run(async () => { await api(path, 'POST'); await state.reload(); });
  return (
    <Page title="Agent library" actions={<button className="primary" onClick={() => go('/agents/new')}>New agent</button>}>
      {view}
      <Loaded state={state}>{(rows) => rows.length ? <div className="grid">{rows.map((a) => (
        <article className="card" key={a.id}>
          <div className="row"><h2>{a.name}</h2><span className="spacer" /><Badge status={a.active ? 'active' : 'paused'} /></div>
          <p className="muted">{a.role || 'No role'} · {a.mode === 'llm' ? 'local model' : 'rules'} · {a.tools.length} tools</p>
          <p>{a.instructions}</p>
          <div className="row">
            <button onClick={() => go(`/agents/${a.id}`)}>Configure</button>
            <button onClick={() => post(`agents/${a.id}/duplicate`)}>Duplicate</button>
            <button onClick={() => post(`agents/${a.id}/${a.active ? 'deactivate' : 'activate'}`)}>{a.active ? 'Deactivate' : 'Activate'}</button>
            <button className="danger" onClick={() => confirm(`Delete ${a.name}?`) && run(async () => { await api(`agents/${a.id}`, 'DELETE'); await state.reload(); })}>Delete</button>
          </div>
        </article>))}</div> : <p className="empty">No agents yet.</p>}</Loaded>
    </Page>
  );
}

export function AgentEditor({ id }: { id: string }) {
  const isNew = id === 'new';
  const tools = useLoad<Tool[]>('tools');
  const models = useLoad<{ items: { id: number; name: string }[] }>('models');
  const [agent, setAgent] = useState<Omit<Agent, 'id'> | null>(isNew ? BLANK : null);
  const [history, setHistory] = useState<any>();
  const [invalid, setInvalid] = useState<Record<number, boolean>>({});
  const [version, setVersion] = useState(0); // remounts JSON boxes when steps move
  const { run, view } = useAction();

  useEffect(() => {
    if (isNew) return;
    run(async () => {
      const { id: _id, updated_at: _u, ...rest } = await api(`agents/${id}`);
      setAgent(rest);
      setHistory(await api(`agents/${id}/history`));
    });
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!agent) return <Page title="Agent">{view}<p className="muted">Loading…</p></Page>;
  const set = (patch: Partial<Agent>) => setAgent({ ...agent, ...patch });
  const setStep = (i: number, patch: Partial<PlayStep>) => set({ playbook: agent.playbook.map((s, n) => (n === i ? { ...s, ...patch } : s)) });
  const granted = new Map(agent.tools.map((t) => [t.tool_id, t]));
  const toggle = (toolId: string, on: boolean) => set({ tools: on ? [...agent.tools, { tool_id: toolId, require_approval: false }] : agent.tools.filter((t) => t.tool_id !== toolId) });
  const save = () => run(async () => {
    const saved = await api<Agent>(isNew ? 'agents' : `agents/${id}`, isNew ? 'POST' : 'PUT', agent);
    if (isNew) go(`/agents/${saved.id}`);
  }, 'Agent saved.');
  const number = (key: 'max_steps' | 'max_seconds' | 'retention_days', label: string) => (
    <Field label={label}><input type="number" min={1} value={agent[key]} onChange={(e) => set({ [key]: Number(e.target.value) })} /></Field>
  );

  return (
    <Page title={isNew ? 'Create agent' : `Configure ${agent.name}`} actions={<button className="primary" onClick={save} disabled={Object.values(invalid).some(Boolean)}>Save agent</button>}>
      {view}
      <div className="grid two">
        <section className="card">
          <h2>Identity</h2>
          <Field label="Name"><input value={agent.name} onChange={(e) => set({ name: e.target.value })} maxLength={80} required /></Field>
          <Field label="Role"><input value={agent.role} list="roles" onChange={(e) => set({ role: e.target.value })} /></Field>
          <datalist id="roles">{ROLES.map((r) => <option key={r} value={r} />)}</datalist>
          <Field label="System instructions" help="A local model reads these. In rules mode they describe the agent."><textarea rows={4} value={agent.instructions} onChange={(e) => set({ instructions: e.target.value })} /></Field>
          <Field label="Capabilities" help="One per line."><textarea rows={2} value={agent.capabilities.join('\n')} onChange={(e) => set({ capabilities: e.target.value.split('\n') })} /></Field>
        </section>
        <section className="card">
          <h2>Behaviour and limits</h2>
          <Field label="Mode">
            <select value={agent.mode} onChange={(e) => set({ mode: e.target.value as Agent['mode'] })}>
              <option value="rules">Rules — follows the steps below, no model needed</option>
              <option value="llm">Local model — Ollama chooses the tools</option>
            </select>
          </Field>
          {agent.mode === 'llm' && <Field label="Model" help="Add models under Local models.">
            <select value={agent.model_id ?? ''} onChange={(e) => set({ model_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="">Choose…</option>{models.data?.items.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select></Field>}
          {number('max_steps', 'Maximum steps')}
          {number('max_seconds', 'Maximum seconds')}
          <label className="check"><input type="checkbox" checked={agent.memory_enabled} onChange={(e) => set({ memory_enabled: e.target.checked })} /> Allow this agent to use and save memory</label>
          <label className="check"><input type="checkbox" checked={agent.remember_history} onChange={(e) => set({ remember_history: e.target.checked })} /> Keep conversation history (model mode)</label>
          {number('retention_days', 'Keep memory for (days)')}
        </section>
      </div>
      <section className="card">
        <h2>Approved tools</h2>
        <p className="muted">The agent can use only what you tick.</p>
        <div className="grid">{tools.data?.map((t) => (
          <div key={t.id}>
            <label className="check"><input type="checkbox" checked={granted.has(t.id)} onChange={(e) => toggle(t.id, e.target.checked)} /> {t.name}{!t.enabled && ' (disabled)'}</label>
            {granted.has(t.id) && <label className="check muted"><input type="checkbox" aria-label={`Ask me before ${t.name}`} checked={granted.get(t.id)!.require_approval} onChange={(e) => set({ tools: agent.tools.map((g) => (g.tool_id === t.id ? { ...g, require_approval: e.target.checked } : g)) })} /> ask me every time</label>}
          </div>))}</div>
      </section>
      {agent.mode === 'rules' && <section className="card">
        <h2>Steps</h2>
        <p className="muted">Use {'{{input.text}}'} for the task text and {'{{steps.NAME.field}}'} for an earlier result.</p>
        {agent.playbook.map((s, i) => (
          <fieldset key={`${version}-${i}`}>
            <legend>Step {i + 1}</legend>
            <Field label="Tool">
              <select value={s.tool} onChange={(e) => setStep(i, { tool: e.target.value })}>
                {agent.tools.map((g) => <option key={g.tool_id}>{g.tool_id}</option>)}
                {!granted.has(s.tool) && <option>{s.tool}</option>}
              </select>
            </Field>
            <JsonBox label="Arguments (JSON)" value={s.args} onChange={(args, ok) => { setInvalid((v) => ({ ...v, [i]: !ok })); if (ok) setStep(i, { args }); }} />
            <p className="muted">Fields: {Object.keys(tools.data?.find((t) => t.id === s.tool)?.input_schema.properties ?? {}).join(', ') || 'none'}</p>
            <Field label="Retries if it fails"><input type="number" min={0} max={3} value={s.retries} onChange={(e) => setStep(i, { retries: Number(e.target.value) })} /></Field>
            <Field label="Save result as"><input value={s.save_as} onChange={(e) => setStep(i, { save_as: e.target.value })} /></Field>
            {s.when && <p className="muted">Only when “{s.when.value}” {s.when.op} “{s.when.expect}” <button type="button" className="link" onClick={() => setStep(i, { when: null })}>remove condition</button></p>}
            {!s.when && <button type="button" onClick={() => setStep(i, { when: { value: '{{input.text}}', op: 'contains', expect: '' } })}>Add condition</button>}
            {s.when && <div className="row"><input aria-label="Condition value" value={s.when.value} onChange={(e) => setStep(i, { when: { ...s.when!, value: e.target.value } })} />
              <select aria-label="Condition operator" value={s.when.op} onChange={(e) => setStep(i, { when: { ...s.when!, op: e.target.value } })}>{['equals', 'not_equals', 'contains', 'not_contains', 'greater', 'less', 'empty', 'not_empty'].map((o) => <option key={o}>{o}</option>)}</select>
              <input aria-label="Condition expected" value={s.when.expect} onChange={(e) => setStep(i, { when: { ...s.when!, expect: e.target.value } })} /></div>}
            <button type="button" className="danger" onClick={() => { set({ playbook: agent.playbook.filter((_, n) => n !== i) }); setInvalid({}); setVersion(version + 1); }}>Remove step</button>
          </fieldset>))}
        <button type="button" disabled={!agent.tools.length} onClick={() => set({ playbook: [...agent.playbook, { tool: agent.tools[0].tool_id, args: {}, save_as: '', when: null, retries: 0 }] })}>Add step</button>
        <Field label="Answer template" help="Leave empty to return the last step's result."><textarea rows={2} value={agent.output_template} onChange={(e) => set({ output_template: e.target.value })} /></Field>
      </section>}
      {history && <section className="card">
        <h2>Execution history</h2>
        {history.tasks.length === 0 && <p className="muted">No runs yet.</p>}
        <ul className="plain scroll">{history.tasks.map((t: any) => <li key={t.id}><a href={`#/tasks/${t.id}`}>#{t.id} {t.title}</a><Badge status={t.status} /><span className="muted">{when(t.created_at)}</span></li>)}</ul>
        {history.conversations.length > 0 && <><h3>Saved conversation</h3><Json value={history.conversations.map((c: any) => ({ you: c.message, agent: c.reply }))} />
          <button className="danger" onClick={() => run(async () => { await api(`agents/${id}/history`, 'DELETE'); setHistory(await api(`agents/${id}/history`)); })}>Delete saved conversation</button></>}
      </section>}
    </Page>
  );
}
