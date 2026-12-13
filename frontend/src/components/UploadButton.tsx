import { Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { upload } from '../api'
import { useApp } from '../context'

export function useUpload(done: () => void) {
  const { toast } = useApp()
  const [busy, setBusy] = useState(false)
  const run = async (files: Iterable<File>) => {
    const list = [...files]
    if (!list.length) return
    setBusy(true)
    try {
      const result = await upload(list)
      const known = result.filter((r) => r.duplicate).length
      const added = result.length - known
      toast([added && `Added ${added}`, known && `${known} already in your library`].filter(Boolean).join(', '))
      done()
    } catch (e) {
      toast((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return { busy, run }
}

export default function UploadButton({ onDone }: { onDone: () => void }) {
  const input = useRef<HTMLInputElement>(null)
  const { busy, run } = useUpload(onDone)
  return (
    <>
      <button className="button quiet" disabled={busy} onClick={() => input.current?.click()}>
        <Upload size={17} aria-hidden /> {busy ? 'Adding…' : 'Add files'}
      </button>
      <input ref={input} type="file" multiple hidden accept="application/pdf,image/*,text/plain,.heic,.heif"
             onChange={(e) => { void run(e.target.files ?? []); e.target.value = '' }} />
    </>
  )
}
