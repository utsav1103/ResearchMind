import { useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type User = { email: string; display_name: string };
type Workspace = { id: string; name: string };
type Paper = { identifier: string; title: string; authors: string[]; year: number | null; url: string };
type Results = { records: Paper[]; next_cursor: number | null };

class ApiError extends Error {
  constructor(readonly status: number) {
    super({
      401: 'The session or credentials are invalid.',
      403: 'The request was rejected. Check the configured frontend origin.',
      409: 'Registration is unavailable for this email.',
      422: 'Check the submitted values and try again.',
      429: 'Too many requests. Wait a moment and try again.',
      502: 'arXiv is unavailable right now.',
      503: 'The database is unavailable.',
    }[status] ?? 'The request failed. Try again.');
  }
}

async function request(path: string, options: RequestInit = {}) {
  const response = await fetch('/api/v1' + path, options);
  if (!response.ok) throw new ApiError(response.status);
  return response;
}

function write(method: string, body?: object): RequestInit {
  const token = document.cookie.split('; ').find(cookie => cookie.startsWith('rm_csrf='))?.slice('rm_csrf='.length);
  const headers = new Headers();
  if (body) headers.set('Content-Type', 'application/json');
  if (token) headers.set('X-CSRF-Token', token);
  return { method, headers, body: body ? JSON.stringify(body) : undefined };
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [register, setRegister] = useState(false);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceCursor, setWorkspaceCursor] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<Results | null>(null);

  function clearSession() {
    setUser(null);
    setWorkspaces([]);
    setWorkspaceCursor(null);
    setQuery('');
    setResults(null);
  }

  async function loadWorkspaces(after?: string, signal?: AbortSignal) {
    const suffix = after ? '?' + new URLSearchParams({ after }) : '';
    const response = await request('/workspaces' + suffix, { signal });
    const rows: Workspace[] = await response.json();
    setWorkspaces(previous => after ? [...previous, ...rows] : rows);
    setWorkspaceCursor(response.headers.get('X-Next-Cursor'));
  }

  function reportError(failure: unknown) {
    if (failure instanceof ApiError && failure.status === 401) clearSession();
    setError(failure instanceof ApiError ? failure.message : 'Could not reach the API. Try again.');
  }

  useEffect(() => {
    const controller = new AbortController();
    async function restore() {
      try {
        const response = await request('/users/me', { signal: controller.signal });
        setUser(await response.json());
        await loadWorkspaces(undefined, controller.signal);
      } catch (failure) {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) clearSession();
        else reportError(failure);
      } finally {
        if (!controller.signal.aborted) setBusy(false);
      }
    }
    void restore();
    return () => controller.abort();
  }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (failure) {
      reportError(failure);
    } finally {
      setBusy(false);
    }
  }

  function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const credentials = { email: String(form.get('email')), password: String(form.get('password')) };
    void run(async () => {
      if (register) {
        await request('/auth/register', write('POST', credentials));
        setRegister(false);
      }
      const response = await request('/auth/login', write('POST', credentials));
      setUser(await response.json());
      await loadWorkspaces();
    });
  }

  function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const name = String(new FormData(form).get('name')).trim();
    if (!name) return;
    void run(async () => {
      await request('/workspaces', write('POST', { name }));
      form.reset();
      await loadWorkspaces();
    });
  }

  function search(phrase: string, cursor = 0) {
    void run(async () => {
      if (!cursor) {
        setQuery(phrase);
        setResults(null);
      }
      const params = new URLSearchParams({ query: phrase, cursor: String(cursor) });
      const page: Results = await (await request('/discovery/search?' + params)).json();
      setResults(previous => {
        if (!cursor || !previous) return page;
        const unique = new Map([...previous.records, ...page.records].map(paper => [paper.identifier, paper]));
        return { ...page, records: [...unique.values()] };
      });
    });
  }

  return (
    <main>
      <header>
        <h1>ResearchMind AI</h1>
        {user && <div className="account">
          <span>{user.display_name || user.email}</span>
          <button disabled={busy} onClick={() => void run(async () => {
            await request('/auth/logout', write('POST'));
            clearSession();
          })}>Sign out</button>
        </div>}
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {busy && <p role="status">Working…</p>}
      {!user ? (
        <section className="panel auth" aria-labelledby="auth-heading">
          <h2 id="auth-heading">{register ? 'Create an account' : 'Sign in'}</h2>
          <form onSubmit={authenticate}>
            <label>Email<input name="email" type="email" autoComplete="email" maxLength={254} required /></label>
            <label>Password<input name="password" type="password" autoComplete={register ? 'new-password' : 'current-password'} minLength={12} maxLength={256} required /></label>
            <button disabled={busy}>{register ? 'Create account' : 'Sign in'}</button>
          </form>
          <button className="secondary" disabled={busy} onClick={() => { setError(''); setRegister(!register); }}>
            {register ? 'Use an existing account' : 'Create an account'}
          </button>
        </section>
      ) : (
        <div className="dashboard">
          <section className="panel" aria-labelledby="workspace-heading">
            <h2 id="workspace-heading">Workspaces</h2>
            <form onSubmit={createWorkspace}>
              <label>Workspace name<input name="name" maxLength={120} required /></label>
              <button disabled={busy}>Create workspace</button>
            </form>
            {workspaces.length > 0 && <ul>{workspaces.map(workspace => <li key={workspace.id}>{workspace.name}</li>)}</ul>}
            {workspaceCursor && <button className="secondary" disabled={busy} onClick={() => void run(() => loadWorkspaces(workspaceCursor))}>More workspaces</button>}
            <button className="secondary" disabled={busy} onClick={() => void run(() => loadWorkspaces())}>Refresh workspaces</button>
          </section>
          <section className="panel" aria-labelledby="search-heading">
            <h2 id="search-heading">Find papers</h2>
            <form onSubmit={event => {
              event.preventDefault();
              const phrase = String(new FormData(event.currentTarget).get('query')).trim();
              if (phrase) search(phrase);
            }}>
              <label>Search arXiv<input name="query" maxLength={200} required /></label>
              <button disabled={busy}>Search</button>
            </form>
            {results && (
              <>
                <p className="result-summary">Results for “{query}”</p>
                {results.records.length ? (
                  <ul className="papers">{results.records.map(paper => (
                    <li key={paper.identifier}>
                      <a href={paper.url} target="_blank" rel="noreferrer">{paper.title}</a>
                      <span>{[paper.authors.join(', '), paper.year].filter(Boolean).join(' · ')}</span>
                    </li>
                  ))}</ul>
                ) : <p>No papers found on this page.</p>}
                {results.next_cursor !== null && <button className="secondary" disabled={busy} onClick={() => search(query, results.next_cursor ?? 0)}>More results</button>}
              </>
            )}
          </section>
        </div>
      )}
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
