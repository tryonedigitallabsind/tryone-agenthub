import { StrictMode, useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { AgentEditor, AgentLibrary } from './agents';
import { Builder, Workflows } from './builder';
import { api, Field, useAction } from './lib';
import { Approvals, Dashboard, Files, Memory, Models, Security, TaskDetail, Tasks, Tools } from './pages';
import type { User } from './types';
import './style.css';

const LINKS = [['', 'Dashboard'], ['agents', 'Agents'], ['builder', 'Orchestration'], ['tasks', 'Tasks'], ['approvals', 'Approvals'],
  ['tools', 'Tools'], ['memory', 'Memory'], ['files', 'Files'], ['models', 'Local models'], ['security', 'Security']];

function Auth({ setup, registration, onDone }: { setup: boolean; registration: boolean; onDone: () => void }) {
  const [create, setCreate] = useState(setup);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const { run, view } = useAction();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(async () => { await api(`auth/${create ? 'register' : 'login'}`, 'POST', { username, password }); onDone(); });
  };
  return (
    <main className="auth">
      <form className="card" onSubmit={submit}>
        <img className="logo" src="/logo.webp" alt="Tryone Digital Labs" />
        <h1>AgentHub</h1>
        <p className="muted">{setup ? 'Create the administrator account for this installation.' : 'Create. Connect. Orchestrate.'}</p>
        {view}
        <Field label="Username"><input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required minLength={3} /></Field>
        <Field label="Password" help={create ? 'At least 10 characters.' : undefined}>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={create ? 'new-password' : 'current-password'} required minLength={10} />
        </Field>
        <button className="primary">{create ? 'Create account' : 'Sign in'}</button>
        {registration && !setup && <div className="row links"><button type="button" className="link" onClick={() => setCreate(!create)}>{create ? 'I already have an account' : 'Create an account'}</button></div>}
      </form>
    </main>
  );
}

function App() {
  const [session, setSession] = useState<{ setup: boolean; registration: boolean; user: User | null }>();
  const [error, setError] = useState('');
  const [route, setRoute] = useState(window.location.hash.slice(2));
  const refresh = () => api('auth/state').then(setSession, (e) => setError(e.message));
  useEffect(() => {
    refresh();
    const change = () => setRoute(window.location.hash.slice(2));
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);

  if (error) return <p className="alert">{error}</p>;
  if (!session) return <p className="muted">Loading…</p>;
  const user = session.user;
  if (!user) return <Auth setup={session.setup} registration={session.registration} onDone={refresh} />;

  const [section, id] = route.split('/');
  const page = () => {
    switch (section) {
      case 'agents': return id ? <AgentEditor key={id} id={id} /> : <AgentLibrary />;
      case 'builder': return id ? <Builder key={id} id={id} /> : <Workflows />;
      case 'tasks': return id ? <TaskDetail key={id} id={id} /> : <Tasks />;
      case 'approvals': return <Approvals />;
      case 'tools': return <Tools admin={user.is_admin} />;
      case 'memory': return <Memory />;
      case 'files': return <Files />;
      case 'models': return <Models admin={user.is_admin} />;
      case 'security': return <Security admin={user.is_admin} />;
      default: return <Dashboard />;
    }
  };
  return (
    <div className="shell">
      <nav className="nav" aria-label="Main">
        <a className="brand" href="#/"><img src="/logo.webp" alt="Tryone Digital Labs" /><strong>AgentHub</strong></a>
        {LINKS.map(([key, label]) => <a key={label} href={`#/${key}`} aria-current={section === key ? 'page' : undefined}>{label}</a>)}
        <span className="spacer" />
        <small className="muted">{user.username}{user.is_admin ? ' · admin' : ''}</small>
        <button onClick={() => api('auth/logout', 'POST').then(() => window.location.assign('/'))}>Sign out</button>
      </nav>
      <main style={{ minWidth: 0 }}>{page()}</main>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
