import { useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type User = { email: string; display_name: string };
type Workspace = { id: string; name: string };
type Paper = { identifier: string; title: string; authors: string[]; year: number | null; doi: string | null; url: string };
type Results = { records: Paper[]; next_cursor: number | null };
type View = 'discover' | 'library';

function PaperDetails({ paper }: { paper: Paper }) {
  const authors = paper.authors.slice(0, 4);
  const byline = authors.join(', ') + (authors.length < paper.authors.length ? ' et al.' : '');
  return <div>
    <a href={paper.url} target="_blank" rel="noreferrer">{paper.title}</a>
    <p>{[byline, paper.year].filter(Boolean).join(' · ')}</p>
  </div>;
}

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
  const [library, setLibrary] = useState<{ workspace: Workspace; papers: Paper[]; cursor: string | null } | null>(null);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<Results | null>(null);
  const [view, setView] = useState<View>('discover');
  const [sidebarOpen, setSidebarOpen] = useState(false);

  function clearSession() {
    setUser(null);
    setWorkspaces([]);
    setWorkspaceCursor(null);
    setLibrary(null);
    setQuery('');
    setResults(null);
    setView('discover');
    setSidebarOpen(false);
  }

  async function loadWorkspaces(after?: string, signal?: AbortSignal) {
    const suffix = after ? '?' + new URLSearchParams({ after }) : '';
    const response = await request('/workspaces' + suffix, { signal });
    const rows: Workspace[] = await response.json();
    setWorkspaces(previous => after ? [...previous, ...rows] : rows);
    setWorkspaceCursor(response.headers.get('X-Next-Cursor'));
    return rows;
  }

  function reportError(failure: unknown) {
    if (failure instanceof ApiError && failure.status === 401) clearSession();
    setError(failure instanceof ApiError ? failure.message : 'Could not reach the API. Try again.');
  }

  function libraryPath(workspace: Workspace) {
    return '/workspaces/' + workspace.id + '/library';
  }

  async function loadLibrary(workspace: Workspace, after?: string, signal?: AbortSignal) {
    const suffix = after ? '?' + new URLSearchParams({ after }) : '';
    const response = await request(libraryPath(workspace) + suffix, { signal });
    const papers: Paper[] = await response.json();
    const cursor = response.headers.get('X-Next-Cursor');
    setLibrary(previous => ({
      workspace, cursor,
      papers: after && previous?.workspace.id === workspace.id ? [...previous.papers, ...papers] : papers,
    }));
  }

  async function saveToLibrary(workspace: Workspace, paper: Paper) {
    const { identifier, title, authors, year, doi } = paper;
    await request(libraryPath(workspace), write('PUT', { identifier, title, authors, year, doi }));
    await loadLibrary(workspace);
  }

  useEffect(() => {
    const controller = new AbortController();
    async function restore() {
      try {
        const response = await request('/users/me', { signal: controller.signal });
        setUser(await response.json());
        const [first] = await loadWorkspaces(undefined, controller.signal);
        if (first) await loadLibrary(first, undefined, controller.signal);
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

  async function run(action: () => Promise<unknown>) {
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
      const [first] = await loadWorkspaces();
      if (first) await loadLibrary(first);
    });
  }

  function createWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const name = String(new FormData(form).get('name')).trim();
    if (!name) return;
    void run(async () => {
      const workspace: Workspace = await (await request('/workspaces', write('POST', { name }))).json();
      form.reset();
      await loadWorkspaces();
      await loadLibrary(workspace);
      setSidebarOpen(false);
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

  const options = library && !workspaces.some(workspace => workspace.id === library.workspace.id)
    ? [...workspaces, library.workspace]
    : workspaces;

  return (
    <div className={user ? 'site signed-in' : 'site signed-out'}>
      <header className="topbar">
        <div className="topbar-brand">
          <span>ResearchMind AI</span>
          {user && <button className="sidebar-toggle" type="button" aria-controls="workspace-sidebar"
            aria-expanded={sidebarOpen} onClick={() => setSidebarOpen(open => !open)}>Workspaces</button>}
        </div>
        {user && <nav className="navbar" aria-label="Paper views">
          <button aria-pressed={view === 'discover'} onClick={() => setView('discover')}>Find papers</button>
          <button aria-pressed={view === 'library'} onClick={() => setView('library')}>Saved papers</button>
        </nav>}
        {user && <div className="account">
          <span>{user.display_name || user.email}</span>
          <button disabled={busy} onClick={() => void run(async () => {
            await request('/auth/logout', write('POST'));
            clearSession();
          })}>Sign out</button>
        </div>}
      </header>

      {!user ? (
        <main className="auth">
          <h1>{register ? 'Create an account' : 'Sign in'}</h1>
          {error && <p className="error" role="alert">{error}</p>}
          {busy && <p role="status">Working…</p>}
          <form onSubmit={authenticate}>
            <label>Email address<input name="email" type="email" autoComplete="email" maxLength={254} required /></label>
            <label>Password<input name="password" type="password" autoComplete={register ? 'new-password' : 'current-password'} minLength={12} maxLength={256} required /></label>
            <button className="primary" disabled={busy}>{register ? 'Create account' : 'Sign in'}</button>
          </form>
          <button className="text-button" disabled={busy} onClick={() => { setError(''); setRegister(!register); }}>
            {register ? 'Use an existing account' : 'Create an account'}
          </button>
        </main>
      ) : (
        <div className="workspace-layout">
          <aside id="workspace-sidebar" className={sidebarOpen ? 'workspace-panel is-open' : 'workspace-panel'} aria-labelledby="workspace-heading">
            <h2 id="workspace-heading">Workspaces</h2>
            {options.length > 0 ? <ul className="workspace-list">
              {options.map(workspace => <li key={workspace.id}>
                <button aria-pressed={library?.workspace.id === workspace.id} disabled={busy}
                  onClick={() => void run(async () => {
                    await loadLibrary(workspace);
                    setSidebarOpen(false);
                  })}>{workspace.name}</button>
              </li>)}
            </ul> : <p>No workspaces yet.</p>}
            {workspaceCursor && <button className="text-button" disabled={busy}
              onClick={() => void run(() => loadWorkspaces(workspaceCursor))}>More workspaces</button>}
            <form className="workspace-form" onSubmit={createWorkspace}>
              <label>New workspace<input name="name" maxLength={120} required /></label>
              <button disabled={busy}>Create workspace</button>
            </form>
          </aside>

          <main className="papers-panel">
            {library && <p className="workspace-context">{library.workspace.name}</p>}
            {error && <p className="error" role="alert">{error}</p>}
            {busy && <p role="status">Working…</p>}
            {view === 'discover' ? (
              <section aria-label="Find papers">
                <h1>Find papers</h1>
                <form className="inline-form" onSubmit={event => {
                  event.preventDefault();
                  const phrase = String(new FormData(event.currentTarget).get('query')).trim();
                  if (phrase) search(phrase);
                }}>
                  <label>Search arXiv<input name="query" defaultValue={query} maxLength={200} required /></label>
                  <button className="primary" disabled={busy}>Search</button>
                </form>
                {results && <>
                  <h2>Results for “{query}”</h2>
                  {!library && results.records.length > 0 && <p>Choose or create a workspace to save papers.</p>}
                  {results.records.length ? <ul className="paper-list">{results.records.map(paper => {
                    const saved = library?.papers.some(item => item.identifier === paper.identifier);
                    return <li key={paper.identifier}>
                      <PaperDetails paper={paper} />
                      {library && <button disabled={busy || saved}
                        onClick={() => void run(() => saveToLibrary(library.workspace, paper))}>
                        {saved ? 'Saved' : 'Save to library'}
                      </button>}
                    </li>;
                  })}</ul> : <p>No papers found.</p>}
                  {results.next_cursor !== null && <button disabled={busy}
                    onClick={() => search(query, results.next_cursor ?? 0)}>More results</button>}
                </>}
              </section>
            ) : (
              <section aria-label="Saved papers">
                <h1>Saved papers</h1>
                {library?.papers.length ? <ul className="paper-list">{library.papers.map(paper => (
                  <li key={paper.identifier}>
                    <PaperDetails paper={paper} />
                    <button disabled={busy} onClick={() => void run(async () => {
                      const params = new URLSearchParams({ identifier: paper.identifier });
                      await request(libraryPath(library.workspace) + '?' + params, write('DELETE'));
                      await loadLibrary(library.workspace);
                    })}>Remove</button>
                  </li>
                ))}</ul> : <p>{library ? 'No saved papers yet.' : 'Choose a workspace to see its saved papers.'}</p>}
                {library?.cursor && <button disabled={busy}
                  onClick={() => void run(() => loadLibrary(library.workspace, library.cursor ?? undefined))}>More saved papers</button>}
              </section>
            )}
          </main>
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
