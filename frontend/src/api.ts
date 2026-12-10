export class ApiError extends Error {
  constructor(readonly status: number) {
    super({
      401: 'The session or credentials are invalid.',
      403: 'The request was rejected. Check the configured frontend origin.',
      408: 'The upload timed out. Try again.',
      409: 'The requested change conflicts with an existing record.',
      413: 'The PDF exceeds the 50 MB limit.',
      415: 'Choose a PDF file.',
      422: 'Check the submitted values and try again.',
      429: 'Too many requests. Wait a moment and try again.',
      502: 'The requested provider is unavailable right now.',
      503: 'The database is unavailable.',
    }[status] ?? 'The request failed. Try again.');
  }
}

export async function request(path: string, options: RequestInit = {}) {
  const response = await fetch('/api/v1' + path, options);
  if (!response.ok) throw new ApiError(response.status);
  return response;
}

export function write(method: string, body?: object): RequestInit {
  const token = document.cookie.split('; ').find(cookie => cookie.startsWith('rm_csrf='))?.slice('rm_csrf='.length);
  const headers = new Headers();
  if (body) headers.set('Content-Type', 'application/json');
  if (token) headers.set('X-CSRF-Token', token);
  return { method, headers, body: body ? JSON.stringify(body) : undefined };
}
