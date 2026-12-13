export type User = {
  id: number; name: string; username: string; role: 'admin' | 'member'
  ai_enabled: boolean; disabled: boolean
}

export type Doc = {
  id: number; owner_id: number; title: string; doc_type: string; correspondent: string
  doc_date: string | null; expiry_date: string | null; amount: string; summary: string
  mime: string; size: number; pages: number; status: 'queued' | 'processing' | 'ready' | 'failed'
  error: string; sorted_by: string; created_at: number; deleted_at: number | null
  private: boolean; folder_private?: boolean; tags: string[]; notes?: string; text?: string; original_name?: string
}

export type Overview = {
  total: number; types: Record<string, number>; years: string[]
  expiring: Doc[]; attention: Doc[]; processing: number; recent: Doc[]
}

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message) }
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const init: RequestInit = { method, credentials: 'same-origin' }
  if (body instanceof FormData) init.body = body
  else if (body !== undefined) {
    init.body = JSON.stringify(body)
    init.headers = { 'Content-Type': 'application/json' }
  }
  let res: Response
  try {
    res = await fetch(`/api${path}`, init)
  } catch {
    throw new ApiError("Can't reach DOCO. Check your connection.", 0)
  }
  if (!res.ok) {
    const detail = (await res.json().catch(() => null))?.detail
    const message = typeof detail === 'string' ? detail
      : Array.isArray(detail) ? detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join(', ')
      : `Something went wrong (${res.status}).`
    if (res.status === 401 && path !== '/login') window.dispatchEvent(new Event('doco:signed-out'))
    throw new ApiError(message, res.status)
  }
  return res
}

export const api = {
  get: <T,>(path: string) => send('GET', path).then((r) => r.json() as Promise<T>),
  post: <T,>(path: string, body?: unknown) => send('POST', path, body).then((r) => r.json() as Promise<T>),
  patch: <T,>(path: string, body: unknown) => send('PATCH', path, body).then((r) => r.json() as Promise<T>),
  put: <T,>(path: string, body: unknown) => send('PUT', path, body).then((r) => r.json() as Promise<T>),
  del: <T,>(path: string) => send('DELETE', path).then((r) => r.json() as Promise<T>),
  blob: (path: string, body: unknown) => send('POST', path, body).then((r) => r.blob()),
}

export function upload(files: Iterable<File>, keepPrivate = false) {
  const form = new FormData()
  for (const f of files) form.append('files', f)
  form.append('private', String(keepPrivate))
  return api.post<{ id: number; duplicate: boolean }[]>('/documents', form)
}
