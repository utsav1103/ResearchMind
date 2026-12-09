import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
function App() {
  const [status, setStatus] = useState('Checking backend…');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/v1/status', {signal: controller.signal}).then(async response => {
      if (!response.ok) throw new Error('Backend unavailable');
      const data = await response.json();
      setStatus(`Backend ${data.version} — ${data.phase} (${data.status})`);
    }).catch(() => { if (!controller.signal.aborted) setStatus('Backend unavailable. Start the API and retry.'); });
    return () => controller.abort();
  }, [attempt]);
  return <main className="space-y-4"><header>ResearchMind-AI</header><h1>Engineering foundation</h1><p>This checkpoint is not a working research platform yet.</p><p role="status">{status}</p><button onClick={() => {setStatus('Checking backend…');setAttempt(n => n+1);}}>Retry connection</button></main>;
}
createRoot(document.getElementById('root')!).render(<App/>);
