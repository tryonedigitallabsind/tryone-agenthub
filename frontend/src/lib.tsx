import { useCallback, useEffect, useState, type ReactNode } from 'react';

export async function api<T = any>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const res = await fetch('/api/' + path, {
    method,
    credentials: 'same-origin',
    headers: { 'X-AgentHub-Client': 'web', ...(method !== 'GET' && { 'Content-Type': 'application/json' }) },
    body: method === 'GET' ? undefined : JSON.stringify(body ?? {}),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((e: { loc: string[]; msg: string }) => `${e.loc.slice(1).join('.')}: ${e.msg}`).join('; ')
      : data.detail;
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return data as T;
}

export function useLoad<T>(path: string, every = 0) {
  const [state, set] = useState<{ data?: T; error: string }>({ error: '' });
  const reload = useCallback(
    () => api<T>(path).then((data) => set({ data, error: '' }), (e) => set((s) => ({ ...s, error: e.message }))),
    [path],
  );
  useEffect(() => {
    reload();
    if (!every) return;
    const timer = setInterval(reload, every);
    return () => clearInterval(timer);
  }, [reload, every]);
  return { ...state, reload };
}

/** Runs an action and shows its error instead of losing it. */
export function useAction() {
  const [message, set] = useState<{ text: string; bad: boolean } | null>(null);
  const run = async (action: () => Promise<unknown>, done = '') => {
    set(null);
    try {
      await action();
      if (done) set({ text: done, bad: false });
      return true;
    } catch (e) {
      set({ text: (e as Error).message, bad: true });
      return false;
    }
  };
  const view = message && <p className={message.bad ? 'alert' : 'note'} role={message.bad ? 'alert' : 'status'}>{message.text}</p>;
  return { run, view };
}

export const go = (path: string) => { window.location.hash = path; };
export const when = (iso: string | null) => (iso ? new Date(iso + 'Z').toLocaleString() : '—');
export const Badge = ({ status }: { status: string }) => <span className={`badge ${status}`}>{status.replace('_', ' ')}</span>;
export const Field = ({ label, help, children }: { label: string; help?: string; children: ReactNode }) => (
  <label className="field"><span>{label}</span>{children}{help && <small>{help}</small>}</label>
);
export const Page = ({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) => (
  <div className="page"><header><h1>{title}</h1><div className="row">{actions}</div></header>{children}</div>
);

export function Loaded<T>({ state, children }: { state: { data?: T; error: string }; children: (data: T) => ReactNode }) {
  if (state.data !== undefined) return <>{state.error && <p className="alert">{state.error}</p>}{children(state.data)}</>;
  if (state.error) return <p className="alert" role="alert">{state.error}</p>;
  return <p className="muted">Loading…</p>;
}

export const Json = ({ value }: { value: unknown }) => <pre>{typeof value === 'string' ? value : JSON.stringify(value, null, 2)}</pre>;

/** A textarea holding JSON; reports the parsed value only when it is valid. */
export function JsonBox({ label, value, onChange }: { label: string; value: unknown; onChange: (v: any, valid: boolean) => void }) {
  const [text, setText] = useState(() => JSON.stringify(value ?? {}, null, 2));
  const [bad, setBad] = useState(false);
  return (
    <Field label={label} help={bad ? 'Not valid JSON yet — the last valid value is kept.' : undefined}>
      <textarea rows={5} value={text} aria-invalid={bad} onChange={(e) => {
        setText(e.target.value);
        try { const parsed = JSON.parse(e.target.value); setBad(false); onChange(parsed, true); } catch { setBad(true); onChange(value, false); }
      }} />
    </Field>
  );
}
