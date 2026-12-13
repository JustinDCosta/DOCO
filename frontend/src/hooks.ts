import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'

/** Fetch a path, refetching when it changes or every `every` ms if asked. */
export function useGet<T>(path: string, every?: (data: T) => number | false) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const latest = useRef(path)
  latest.current = path

  const reload = useCallback(async () => {
    try {
      const next = await api.get<T>(path)
      if (latest.current === path) {
        setData(next)
        setError('')
      }
    } catch (e) {
      if (latest.current === path) setError((e as Error).message)
    }
  }, [path])

  useEffect(() => { void reload() }, [reload])

  const delay = data && every ? every(data) : false
  useEffect(() => {
    if (!delay) return
    const timer = setInterval(reload, delay)
    return () => clearInterval(timer)
  }, [delay, reload])

  return { data, error, reload, setData }
}
