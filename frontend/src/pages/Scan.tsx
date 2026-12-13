import { Camera, ChevronLeft, ChevronRight, Images, RotateCw, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type ChangeEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, upload } from '../api'
import CornerEditor, { type Point } from '../components/CornerEditor'
import { useApp } from '../context'

type Page = { id: string; corners: Point[]; filter: string; rotate: number; width: number; height: number; found: boolean }

const FILTERS = [['auto', 'Colour'], ['grey', 'Grey'], ['bw', 'B&W'], ['original', 'Photo']]
const isPhoto = (f: File) => f.type.startsWith('image/') || /\.(heic|heif)$/i.test(f.name)

export default function Scan() {
  const { toast } = useApp()
  const navigate = useNavigate()
  const [pages, setPages] = useState<Page[]>([])
  const [current, setCurrent] = useState(0)
  const [view, setView] = useState<'edges' | 'result'>('edges')
  const [preview, setPreview] = useState('')
  const [title, setTitle] = useState('')
  const [keepPrivate, setKeepPrivate] = useState(false)
  const [busy, setBusy] = useState('')
  const camera = useRef<HTMLInputElement>(null)
  const gallery = useRef<HTMLInputElement>(null)
  const page = pages[current]

  const change = (patch: Partial<Page>) => setPages((all) => all.map((p, i) => (i === current ? { ...p, ...patch } : p)))

  useEffect(() => {
    if (view !== 'result' || !page) return
    let url = ''
    let stale = false
    setPreview('')
    api.blob('/scan/preview', page).then((blob) => {
      if (stale) return
      url = URL.createObjectURL(blob)
      setPreview(url)
    }).catch((e) => toast(e.message))
    return () => { stale = true; if (url) URL.revokeObjectURL(url) }
  }, [view, page?.id, page?.filter, page?.rotate, page?.corners])

  async function add(event: ChangeEvent<HTMLInputElement>) {
    const files = [...(event.target.files ?? [])]
    event.target.value = ''
    if (!files.length) return
    const photos = files.filter(isPhoto)
    const others = files.filter((f) => !isPhoto(f))
    try {
      if (others.length) {
        setBusy('Adding files…')
        const [first] = await upload(others, keepPrivate)
        toast(`Added ${others.length === 1 ? 'the file' : `${others.length} files`}`)
        if (!photos.length && !pages.length) return navigate(others.length === 1 ? `/documents/${first.id}` : '/library')
      }
      let index = pages.length
      for (const [n, file] of photos.entries()) {
        setBusy(photos.length > 1 ? `Finding the page, ${n + 1} of ${photos.length}…` : 'Finding the page…')
        const form = new FormData()
        form.append('file', file)
        const found = await api.post<Omit<Page, 'filter' | 'rotate'>>('/scan/pages', form)
        setPages((all) => [...all, { ...found, filter: 'auto', rotate: 0 }])
        setCurrent(index++)
        setView(found.found ? 'result' : 'edges')
      }
    } catch (e) {
      toast((e as Error).message)
    } finally {
      setBusy('')
    }
  }

  async function save() {
    setBusy('Saving…')
    try {
      const made = await api.post<{ id: number }>('/scan/finish', { pages, title, private: keepPrivate })
      navigate(`/documents/${made.id}`, { replace: true })
    } catch (e) {
      toast((e as Error).message)
      setBusy('')
    }
  }

  function remove() {
    setPages((all) => all.filter((_, i) => i !== current))
    setCurrent((c) => Math.max(0, c - 1))
  }

  const inputs = (
    <>
      <input ref={camera} type="file" accept="image/*" capture="environment" hidden onChange={add} />
      <input ref={gallery} type="file" accept="image/*,application/pdf,text/plain,.heic,.heif" multiple hidden onChange={add} />
    </>
  )

  if (!page) {
    return (
      <div className="scan-start">
        {inputs}
        <button className="shutter" onClick={() => camera.current?.click()} disabled={!!busy} aria-label="Take a photo">
          <Camera size={34} strokeWidth={1.4} />
        </button>
        <h1>{busy || 'Scan a document'}</h1>
        <p className="muted">Lay it flat on a darker surface, then fit the whole page in the frame.</p>
        <button className="button quiet" onClick={() => gallery.current?.click()} disabled={!!busy}>
          <Images size={17} aria-hidden /> Choose photos or PDFs
        </button>
      </div>
    )
  }

  return (
    <div className="scanner">
      {inputs}
      <header className="head">
        <h1>Page {current + 1} <span className="muted">of {pages.length}</span></h1>
        <div className="segmented">
          <button className={view === 'edges' ? 'on' : ''} onClick={() => setView('edges')}>Edges</button>
          <button className={view === 'result' ? 'on' : ''} onClick={() => setView('result')}>Result</button>
        </div>
      </header>

      <div className="stage">
        {view === 'edges' ? (
          <CornerEditor key={page.id} src={`/api/scan/pages/${page.id}`} width={page.width} height={page.height}
                        corners={page.corners} onChange={(corners) => change({ corners })} />
        ) : preview ? <img src={preview} alt="Scanned page" /> : <p className="muted"><i className="pulse" /> Cleaning up…</p>}
      </div>
      {view === 'edges' && !page.found && <p className="muted small centre">No edges found. Drag the dots to the corners of the page.</p>}

      <div className="tools">
        <button className="icon" disabled={current === 0} onClick={() => setCurrent(current - 1)} aria-label="Previous page"><ChevronLeft /></button>
        <div className="segmented">
          {FILTERS.map(([key, label]) => (
            <button key={key} className={page.filter === key ? 'on' : ''}
                    onClick={() => { change({ filter: key }); setView('result') }}>{label}</button>
          ))}
        </div>
        <button className="icon" disabled={current === pages.length - 1} onClick={() => setCurrent(current + 1)} aria-label="Next page"><ChevronRight /></button>
      </div>
      <div className="tools">
        <button className="button quiet" onClick={() => { change({ rotate: (page.rotate + 1) % 4 }); setView('result') }}>
          <RotateCw size={16} aria-hidden /> Turn
        </button>
        <button className="button quiet danger" onClick={remove}><Trash2 size={16} aria-hidden /> Remove</button>
        <button className="button quiet" disabled={!!busy} onClick={() => camera.current?.click()}>
          <Camera size={16} aria-hidden /> Add page
        </button>
      </div>

      <div className="form grouped finish">
        <label>Name<input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Leave empty to name it for me" maxLength={160} /></label>
        <label className="switch">Keep private<input type="checkbox" checked={keepPrivate} onChange={(e) => setKeepPrivate(e.target.checked)} /></label>
      </div>
      <button className="button wide" disabled={!!busy} onClick={save}>
        {busy || `Save ${pages.length === 1 ? 'document' : `${pages.length} pages`}`}
      </button>
    </div>
  )
}
