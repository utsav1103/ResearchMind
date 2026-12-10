import { useEffect, useState, type FormEvent } from 'react';
import { request, write } from './api';

type Document = { id: string; title: string; state: string | null };
type Source = { id: string; document_id: string; title: string; page: number };
type Finding = { text: string; quote: string; source: Source };
type Answer = { findings: Finding[]; abstained: boolean; dropped_claims: number };
type Job = { id: string; objective: string; state: string; progress: number; attempts: number };
type Mode = 'answer' | 'summary' | 'comparison';

function Evidence({ findings, base }: { findings: Finding[]; base: string }) {
  return <ol>{findings.map((finding, index) => <li key={finding.source.id + ':' + index}>
    <p>{finding.text}</p>
    <a href={'/api/v1' + base + '/documents/' + finding.source.document_id + '/pdf#page=' + finding.source.page}
      target="_blank" rel="noreferrer">{finding.source.title} · page {finding.source.page}</a>
    <blockquote>{finding.quote}</blockquote>
  </li>)}</ol>;
}

function Findings({ answer, base, comparison }: { answer: Answer; base: string; comparison?: boolean }) {
  if (answer.abstained) return <p>Insufficient evidence in the selected documents.</p>;
  const papers = [...new Map(answer.findings.map(row => [row.source.document_id, row.source.title])).entries()];
  return <div className="research-answer">
    {comparison ? <table><caption>Evidence by paper</caption><thead><tr><th>Paper</th><th>Findings</th></tr></thead>
      <tbody>{papers.map(([id, title]) => <tr key={id}><th scope="row">{title}</th><td>
        <Evidence findings={answer.findings.filter(row => row.source.document_id === id)} base={base} />
      </td></tr>)}</tbody></table> : <Evidence findings={answer.findings} base={base} />}
    <p>{answer.dropped_claims > 0 && 'Some claims were excluded because their citations could not be checked. '}
      Review the cited pages to confirm the interpretation.</p>
  </div>;
}

export function Research({ workspace }: { workspace: string }) {
  const base = '/workspaces/' + workspace;
  const path = base + '/research';
  const [documents, setDocuments] = useState<Document[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [mode, setMode] = useState<Mode>('answer');
  const [selected, setSelected] = useState<string[]>([]);
  const [cloud, setCloud] = useState(false);
  const [turns, setTurns] = useState<{ question: string; mode: Mode; answer: Answer }[]>([]);
  const [report, setReport] = useState<Answer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    Promise.all([request(base + '/documents?limit=100', options), request(path + '/settings', options)])
      .then(async ([documentResponse, settings]) => {
        const rows: Document[] = await documentResponse.json();
        const config = await settings.json();
        if (!controller.signal.aborted) {
          setDocuments(rows.filter(row => row.state === 'succeeded'));
          setCloud(config.gemini_configured);
        }
      }).catch(failure => { if (!controller.signal.aborted) setError(String(failure.message)); });

    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const rows: Job[] = await (await request(path + '/jobs', options)).json();
        if (!controller.signal.aborted) setJobs(rows);
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Cannot load jobs.');
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(() => void poll(), 3000);
      }
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [base, path]);

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    try { await action(); }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Research request failed.'); }
    finally { setBusy(false); }
  }

  async function refreshJobs() {
    setJobs(await (await request(path + '/jobs')).json());
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const question = String(form.get('question') ?? '').trim();
    const queued = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'job';
    const spec = {
      question, mode, documents: selected, allow_cloud: form.get('cloud') === 'on',
      previous_question: form.get('follow-up') === 'on' ? turns.at(-1)?.question ?? '' : '',
    };
    void perform(async () => {
      if (queued) {
        await request(path + '/jobs', write('POST', spec));
        await refreshJobs();
      } else {
        const answer: Answer = await (await request(path + '/answer', write('POST', spec))).json();
        setTurns(previous => [...previous, { question, mode, answer }].slice(-10));
      }
    });
  }

  return <section className="research-panel" aria-label="Research">
    <h1>Research</h1>
    <p>{documents.length} PDFs ready for research</p>
    {error && <p className="error" role="alert">{error}</p>}
    {busy && <p role="status">Working…</p>}
    <form className="research-form" onSubmit={submit}>
      <label>Task<select value={mode} onChange={event => { setMode(event.target.value as Mode); setSelected([]); }}>
        <option value="answer">Ask a question</option>
        <option value="summary">Summarize a paper</option>
        <option value="comparison">Compare papers</option>
      </select></label>
      <label>Question or objective<textarea name="question" required minLength={2} maxLength={1200} rows={3} /></label>
      <fieldset><legend>Source PDFs</legend>
        {mode === 'answer' && <p>Leave empty to search all PDFs you can access.</p>}
        {mode === 'summary' && <p>Choose one PDF.</p>}
        {mode === 'comparison' && <p>Choose two to four PDFs.</p>}
        {documents.map(doc => <label key={doc.id} className="check">
          <input type="checkbox" checked={selected.includes(doc.id)}
            disabled={busy || (selected.length === 4 && !selected.includes(doc.id))}
            onChange={event => setSelected(values => event.target.checked
              ? mode === 'summary' ? [doc.id] : [...values, doc.id] : values.filter(id => id !== doc.id))} />
          {doc.title}
        </label>)}
      </fieldset>
      {mode === 'answer' && turns.length > 0 && <label className="check">
        <input type="checkbox" name="follow-up" />Use the previous question as context</label>}
      {cloud && <label className="check"><input type="checkbox" name="cloud" />
        Send the question and retrieved excerpts to Gemini for this request</label>}
      <div className="research-actions">
        <button className="primary" name="action" value="answer" disabled={busy}>Run research</button>
        <button name="action" value="job" disabled={busy}>Prepare report job</button>
      </div>
    </form>
    {turns.map((turn, index) => <article key={index}><h2>{turn.question}</h2>
      <Findings answer={turn.answer} base={base} comparison={turn.mode === 'comparison'} />
    </article>)}
    <section aria-label="Research jobs">
      <h2>Research jobs</h2>
      {jobs.length === 0 && <p>No jobs yet.</p>}
      <ul className="paper-list">{jobs.map(job => {
        const root = path + '/jobs/' + job.id;
        const actions = job.state === 'awaiting_approval' ? ['approve', 'cancel']
          : job.state === 'failed' ? ['retry']
          : ['queued', 'retrying', 'running'].includes(job.state) ? ['cancel'] : [];
        return <li key={job.id}>
          <div><strong>{job.objective}</strong><p>{job.state.replaceAll('_', ' ')} · {job.progress}%</p></div>
          <div className="research-actions">
            {actions.map(action => <button key={action} disabled={busy} onClick={() => void perform(async () => {
              await request(root + '/' + action, write('POST'));
              await refreshJobs();
            })}>{action[0].toUpperCase() + action.slice(1)}</button>)}
            {job.state === 'succeeded' && <>
              <button disabled={busy} onClick={() => void perform(async () => {
                setReport(await (await request(root + '/report/json')).json());
              })}>View report</button>
              <a href={'/api/v1' + root + '/report/md'}>Markdown</a>
              <a href={'/api/v1' + root + '/report/pdf'}>PDF</a>
            </>}
          </div>
        </li>;
      })}</ul>
      {report && <Findings answer={report} base={base} />}
    </section>
  </section>;
}
