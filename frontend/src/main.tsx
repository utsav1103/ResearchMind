import { useEffect, useState, type FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { ApiError, request, write } from './api';
import { Research } from './research';
import { Icon } from './icons';
import './style.css';

type User = { email: string; display_name: string };
type Workspace = { id: string; name: string };
type Paper = { provider: string; identifier: string; title: string; authors: string[]; year: number | null; doi: string | null; url: string };
type Results = { records: Paper[]; next_cursor: number | null };
type View = 'discover' | 'library' | 'research';
type Filters = { provider: string; author: string; year: string };

function PaperDetails({ paper }: { paper: Paper }) {
  const authors = paper.authors.slice(0, 4);
  const byline = authors.join(', ') + (authors.length < paper.authors.length ? ' et al.' : '');
  const providers: Record<string, string> = { arxiv: 'arXiv', openalex: 'OpenAlex', semantic_scholar: 'Semantic Scholar' };
  return <div className="paper-details">
    <span className="paper-icon"><Icon name="document" /></span>
    <div className="paper-info">
      <div className="paper-meta">
        <span>{providers[paper.provider] ?? paper.provider}</span>
        {paper.year && <span>{paper.year}</span>}
      </div>
      <a href={paper.url} target="_blank" rel="noreferrer">{paper.title} <Icon name="external" /></a>
      {byline && <p>{byline}</p>}
    </div>
  </div>;
}

type DocumentStatus = { id: string; title: string; state: string | null; progress: number | null };

function DocumentLabels({ path }: { path: string }) {
  const [labels, setLabels] = useState<{kind: string; name: string}[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function change(method: string, body?: object) {
    setBusy(true);
    setError('');
    try {
      if (method !== 'GET') await request(path, write(method, body));
      setLabels(await (await request(path)).json());
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not update labels.');
    } finally {
      setBusy(false);
    }
  }

  return <details onToggle={event => { if (event.currentTarget.open) void change('GET'); }}>
    <summary>Tags and collections</summary>
    {error && <p className="error" role="alert">{error}</p>}
    <ul>{labels.map(label => <li key={label.kind + ':' + label.name}>
      {label.kind}: {label.name}
      <button disabled={busy} onClick={() => void change('DELETE', label)}>Remove</button>
    </li>)}</ul>
    <form className="inline-form" onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      void change('PUT', { kind: form.get('kind'), name: form.get('name') });
    }}>
      <label>Label type<select name="kind"><option value="tag">Tag</option>
        <option value="collection">Collection</option></select></label>
      <label>Name<input name="name" required maxLength={120} /></label>
      <button disabled={busy}>Add</button>
    </form>
  </details>;
}

function WorkspaceDocuments({ path, revision, busy, upload }: {
  path: string; revision: number; busy: boolean; upload: (file: File) => void;
}) {
  const [documents, setDocuments] = useState<DocumentStatus[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [filter, setFilter] = useState('');
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await request(path + (filter ? '?' + filter : ''), { signal: controller.signal });
        const rows: DocumentStatus[] = await response.json();
        if (controller.signal.aborted) return;
        setDocuments(rows);
        setCursor(response.headers.get('X-Next-Cursor'));
        setError('');
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Could not load PDFs.');
      }
    }
    void load();
    return () => controller.abort();
  }, [path, revision, refresh, filter]);

  async function more() {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const params = new URLSearchParams(filter);
      params.set('after', cursor);
      const response = await request(path + '?' + params);
      const rows: DocumentStatus[] = await response.json();
      setDocuments(previous => [...previous, ...rows]);
      setCursor(response.headers.get('X-Next-Cursor'));
      setError('');
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not load PDFs.');
    } finally {
      setLoadingMore(false);
    }
  }

  return <section aria-label="Workspace PDFs">
    <h2>Workspace PDFs</h2>
    <form className="inline-form" onSubmit={event => {
      event.preventDefault();
      const file = new FormData(event.currentTarget).get('pdf');
      if (file instanceof File && file.name) upload(file);
    }}>
      <label>Choose PDF<input name="pdf" type="file" accept=".pdf,application/pdf" required /></label>
      <button className="primary" disabled={busy}><Icon name="upload" />Upload PDF</button>
    </form>
    <form className="inline-form" onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const name = String(form.get('name')).trim();
      setFilter(name ? new URLSearchParams({ [String(form.get('kind'))]: name }).toString() : '');
    }}>
      <label>Filter PDFs by<select name="kind"><option value="tag">Tag</option>
        <option value="collection">Collection</option></select></label>
      <label>Exact label<input name="name" maxLength={120} /></label>
      <button disabled={busy || loadingMore}>Filter</button>
      {filter && <button type="button" onClick={() => setFilter('')}>Clear filter</button>}
    </form>
    <button disabled={busy || loadingMore} onClick={() => setRefresh(value => value + 1)}>Refresh ingestion status</button>
    {error && <p className="error" role="alert">{error}</p>}
    {documents.length > 0 && <ul className="paper-list">{documents.map(item => (
      <li key={item.id}><div>
        <a href={'/api/v1' + path + '/' + item.id + '/pdf'} target="_blank" rel="noreferrer">{item.title}</a>
        <p>{item.state === 'succeeded' ? 'Text ready'
          : item.state === 'failed' ? 'Extraction failed' : item.state ?? 'No ingestion job'}</p>
        <DocumentLabels path={path + '/' + item.id + '/labels'} />
      </div></li>
    ))}</ul>}
    {cursor && <button disabled={busy || loadingMore} onClick={() => void more()}>More PDFs</button>}
  </section>;
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [register, setRegister] = useState(false);
  const [visible, setVisible] = useState(false);
  const [restoring, setRestoring] = useState(true);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [workspaceCursor, setWorkspaceCursor] = useState<string | null>(null);
  const [library, setLibrary] = useState<{ workspace: Workspace; papers: Paper[]; cursor: string | null } | null>(null);
  const [query, setQuery] = useState('');
  const [filters, setFilters] = useState<Filters>({ provider: 'arxiv', author: '', year: '' });
  const [results, setResults] = useState<Results | null>(null);
  const [view, setView] = useState<View>('discover');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [documentRevision, setDocumentRevision] = useState(0);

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

  function documentsPath(workspace: Workspace) {
    return '/workspaces/' + workspace.id + '/documents';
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
        if (!controller.signal.aborted) {
          setRestoring(false);
          setBusy(false);
        }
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
    setVisible(false);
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

  function search(phrase: string, cursor = 0, selected = filters) {
    void run(async () => {
      if (!cursor) {
        setQuery(phrase);
        setFilters(selected);
        setResults(null);
      }
      const params = new URLSearchParams({ query: phrase, cursor: String(cursor), provider: selected.provider });
      if (selected.author) params.set('author', selected.author);
      if (selected.year) params.set('year', selected.year);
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
          <span className="brand-mark"><Icon name="brand" /></span>
          <span className="brand-name">ResearchMind AI</span>
          {user && <button className="sidebar-toggle" type="button" aria-controls="workspace-sidebar"
            aria-expanded={sidebarOpen} onClick={() => setSidebarOpen(open => !open)}>
            <Icon name="folder" /><span>Workspaces</span>
          </button>}
        </div>
        {user && <nav className="navbar" aria-label="Paper views">
          <button aria-pressed={view === 'discover'} onClick={() => setView('discover')}><Icon name="search" />Find papers</button>
          <button aria-pressed={view === 'library'} onClick={() => setView('library')}><Icon name="bookmark" />Saved papers</button>
          <button aria-pressed={view === 'research'} onClick={() => setView('research')}><Icon name="research" />Research</button>
        </nav>}
        {user && <div className="account">
          <span>{user.display_name || user.email}</span>
          <button disabled={busy} onClick={() => void run(async () => {
            await request('/auth/logout', write('POST'));
            clearSession();
          })}><Icon name="logout" />Sign out</button>
        </div>}
      </header>

      {!user ? (
        <main className="auth">
          {restoring ? <p className="auth-status" role="status"><span className="spinner" />Checking your session…</p> : <>
          <div className="auth-heading">
            <span className="auth-mark"><Icon name="brand" /></span>
            <h1>{register ? 'Create your account' : 'Welcome back'}</h1>
            <p>{register ? 'Save papers and organize your research.' : 'Sign in to your research workspace.'}</p>
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          <form onSubmit={authenticate} onInput={() => setError('')}>
            <label>Email address
              <input name="email" type="email" placeholder="you@example.com" autoComplete="username" maxLength={254} readOnly={busy} required />
            </label>
            <div className="password-field">
              <label htmlFor="password">Password</label>
              <div className="password-control">
                <input id="password" name="password" type={visible ? 'text' : 'password'}
                  placeholder={register ? 'Create a password' : 'Enter your password'}
                  autoComplete={register ? 'new-password' : 'current-password'}
                  aria-describedby={register ? 'password-help' : undefined}
                  minLength={8} maxLength={256} readOnly={busy} required />
                <button type="button" disabled={busy} aria-label={visible ? 'Hide password' : 'Show password'}
                  onClick={() => setVisible(value => !value)}>
                  <Icon name={visible ? 'eyeOff' : 'eye'} />
                </button>
              </div>
              {register && <p id="password-help">Use at least 8 characters.</p>}
            </div>
            <button className="primary" disabled={busy}>
              {busy && <span className="spinner" />}
              <span role="status">{busy ? (register ? 'Creating account…' : 'Signing in…') :
                (register ? 'Create account' : 'Sign in')}</span>
            </button>
          </form>
          <p className="auth-switch">
            {register ? 'Already have an account?' : 'New to ResearchMind AI?'}
            <button className="text-button" disabled={busy} onClick={() => {
              setError('');
              setVisible(false);
              setRegister(!register);
            }}>{register ? 'Sign in' : 'Create an account'}</button>
          </p>
          </>}
        </main>
      ) : (
        <div className="workspace-layout">
          <aside id="workspace-sidebar" className={sidebarOpen ? 'workspace-panel is-open' : 'workspace-panel'} aria-labelledby="workspace-heading">
            <h2 id="workspace-heading"><Icon name="folder" />Workspaces</h2>
            {options.length > 0 ? <ul className="workspace-list">
              {options.map(workspace => <li key={workspace.id}>
                <button aria-pressed={library?.workspace.id === workspace.id} disabled={busy}
                  onClick={() => void run(async () => {
                    await loadLibrary(workspace);
                    setSidebarOpen(false);
                  })}><Icon name="folder" /><span>{workspace.name}</span></button>
              </li>)}
            </ul> : <p>No workspaces yet.</p>}
            {workspaceCursor && <button className="text-button" disabled={busy}
              onClick={() => void run(() => loadWorkspaces(workspaceCursor))}>More workspaces</button>}
            <form className="workspace-form" onSubmit={createWorkspace}>
              <label>New workspace<input name="name" maxLength={120} required /></label>
              <button className="accent" disabled={busy}><Icon name="plus" />Create workspace</button>
            </form>
          </aside>

          <main className="papers-panel">
            {library && <p className="workspace-context"><Icon name="folder" />{library.workspace.name}</p>}
            {error && <p className="error" role="alert">{error}</p>}
            {busy && <p role="status">Working…</p>}
            {view === 'discover' ? (
              <section aria-label="Find papers">
                <form className="search-form" onSubmit={event => {
                  event.preventDefault();
                  const fields = new FormData(event.currentTarget);
                  const phrase = String(fields.get('query')).trim();
                  if (phrase) search(phrase, 0, {
                    provider: String(fields.get('provider')),
                    author: String(fields.get('author')).trim(),
                    year: String(fields.get('year')).trim(),
                  });
                }}>
                  <div className="search-intro">
                    <span className="search-mark"><Icon name="search" /></span>
                    <h1>Find papers</h1>
                  </div>
                  <label className="search-query">Search papers<input name="query" defaultValue={query} placeholder="Keywords, topics, or a paper title" maxLength={200} required /></label>
                  <label>Provider<select name="provider" defaultValue={filters.provider}>
                    <option value="arxiv">arXiv</option><option value="openalex">OpenAlex</option>
                    <option value="semantic_scholar">Semantic Scholar</option>
                  </select></label>
                  <label>Author<input name="author" defaultValue={filters.author} maxLength={100} /></label>
                  <label>Year<input name="year" type="number" defaultValue={filters.year} min={1000} max={9999} /></label>
                  <button className="primary" disabled={busy}><Icon name="search" />Search</button>
                </form>
                {results && <>
                  <h2 className="results-heading">Results for “{query}”</h2>
                  {!library && results.records.length > 0 && <p>Choose or create a workspace to save papers.</p>}
                  {results.records.length ? <ul className="paper-list publication-list">{results.records.map(paper => {
                    const saved = library?.papers.some(item => item.identifier === paper.identifier);
                    return <li key={paper.identifier}>
                      <PaperDetails paper={paper} />
                      {library && <button className="accent" disabled={busy || saved}
                        onClick={() => void run(() => saveToLibrary(library.workspace, paper))}>
                        <Icon name={saved ? 'check' : 'bookmark'} />{saved ? 'Saved' : 'Save to library'}
                      </button>}
                    </li>;
                  })}</ul> : <p>No papers found.</p>}
                  {results.next_cursor !== null && <button disabled={busy}
                    onClick={() => search(query, results.next_cursor ?? 0)}>More results</button>}
                </>}
              </section>
            ) : view === 'research' ? (
              library ? <Research key={library.workspace.id} workspace={library.workspace.id} />
                : <p>Choose a workspace to start research.</p>
            ) : (
              <section aria-label="Saved papers">
                <h1>Saved papers</h1>
                {library && <a className="action-link" href={'/api/v1/workspaces/' + library.workspace.id + '/research/bibliography'}><Icon name="download" />Download BibTeX</a>}
                {library?.papers.length ? <ul className="paper-list publication-list">{library.papers.map(paper => (
                  <li key={paper.identifier}>
                    <PaperDetails paper={paper} />
                    <div className="paper-actions">
                    {paper.provider === 'arxiv' && <button disabled={busy} onClick={() => void run(async () => {
                      const params = new URLSearchParams({ identifier: paper.identifier });
                      await request(documentsPath(library.workspace) + '/import?' + params, write('POST'));
                      setDocumentRevision(value => value + 1);
                    })}><Icon name="download" />Import PDF</button>}
                    <button className="danger" disabled={busy} onClick={() => void run(async () => {
                      const params = new URLSearchParams({ identifier: paper.identifier });
                      await request(libraryPath(library.workspace) + '?' + params, write('DELETE'));
                      await loadLibrary(library.workspace);
                    })}>Remove</button>
                    </div>
                  </li>
                ))}</ul> : <p>{library ? 'No saved papers yet.' : 'Choose a workspace to see its saved papers.'}</p>}
                {library?.cursor && <button disabled={busy}
                  onClick={() => void run(() => loadLibrary(library.workspace, library.cursor ?? undefined))}>More saved papers</button>}
                {library && <WorkspaceDocuments key={library.workspace.id}
                  path={documentsPath(library.workspace)} revision={documentRevision} busy={busy}
                  upload={file => void run(async () => {
                    const options = write('POST');
                    const headers = new Headers(options.headers);
                    headers.set('Content-Type', 'application/pdf');
                    const params = new URLSearchParams({ title: file.name });
                    await request(documentsPath(library.workspace) + '/upload?' + params,
                      { ...options, headers, body: file });
                    setDocumentRevision(value => value + 1);
                  })} />}
              </section>
            )}
          </main>
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
