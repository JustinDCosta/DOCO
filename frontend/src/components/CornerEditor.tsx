import { useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'

export type Point = [number, number]
type Props = { src: string; width: number; height: number; corners: Point[]; onChange: (c: Point[]) => void }

const NAMES = ['Top left', 'Top right', 'Bottom right', 'Bottom left']
const clamp = (n: number) => Math.min(1, Math.max(0, n))

/** The photo with four draggable corners, and a loupe while dragging. */
export default function CornerEditor({ src, width, height, corners, onChange }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const [points, setPoints] = useState(corners)
  const [active, setActive] = useState<number | null>(null)

  const move = (event: PointerEvent) => {
    if (active === null || !box.current) return
    const r = box.current.getBoundingClientRect()
    const next: Point = [clamp((event.clientX - r.left) / r.width), clamp((event.clientY - r.top) / r.height)]
    setPoints((all) => all.map((p, i) => (i === active ? next : p)))
  }

  const drop = () => {
    if (active === null) return
    setActive(null)
    onChange(points)
  }

  const nudge = (i: number) => (event: KeyboardEvent) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    if (!step) return
    event.preventDefault()
    const next = points.map((p, j): Point => (j === i ? [clamp(p[0] + step[0] * 0.005), clamp(p[1] + step[1] * 0.005)] : p))
    setPoints(next)
    onChange(next)
  }

  return (
    <div className="corners" ref={box} style={{ aspectRatio: `${width} / ${height}`, ['--ratio' as string]: width / height }}
         onPointerMove={move} onPointerUp={drop} onPointerCancel={drop}>
      <img src={src} alt="Your photo" draggable={false} />
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden>
        <polygon points={points.map((p) => p.join(',')).join(' ')} vectorEffect="non-scaling-stroke" />
      </svg>
      {points.map(([x, y], i) => (
        <button key={i} className="handle" aria-label={`${NAMES[i]} corner`} style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
                onKeyDown={nudge(i)}
                onPointerDown={(e) => { e.preventDefault(); box.current!.setPointerCapture(e.pointerId); setActive(i) }} />
      ))}
      {active !== null && (
        <div className={`loupe ${points[active][0] < 0.5 ? 'right' : ''}`}
             style={{ backgroundImage: `url(${src})`, backgroundPosition: `${points[active][0] * 100}% ${points[active][1] * 100}%` }} />
      )}
    </div>
  )
}
