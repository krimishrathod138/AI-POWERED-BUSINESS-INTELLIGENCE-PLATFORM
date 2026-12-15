import clsx from 'clsx'
import { AlertTriangle } from 'lucide-react'
import { createContext, useContext, useState, type ReactNode } from 'react'

/**
 * Notes to the figures. A vermilion note key on a figure points to a numbered note in the margin;
 * hovering or focusing either one highlights the pair, so every number can be traced to its basis.
 */
type Ctx = { active: number | null; setActive: (n: number | null) => void }
const NotesCtx = createContext<Ctx>({ active: null, setActive: () => {} })

export function NotesProvider({ children }: { children: ReactNode }) {
  const [active, setActive] = useState<number | null>(null)
  return <NotesCtx.Provider value={{ active, setActive }}>{children}</NotesCtx.Provider>
}

export function NoteKey({ n, large = false }: { n: number; large?: boolean }) {
  const { active, setActive } = useContext(NotesCtx)
  return (
    <a href={`#note-${n}`} className={clsx('note-key', large && '!text-[17px] ml-1')} data-active={active === n} aria-label={`Note ${n}`}
      onMouseEnter={() => setActive(n)} onMouseLeave={() => setActive(null)} onFocus={() => setActive(n)} onBlur={() => setActive(null)}
      onClick={(e) => {
        e.preventDefault()
        const el = document.getElementById(`note-${n}`)
        el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
        el?.focus({ preventScroll: true })
      }}>
      {n}
    </a>
  )
}

export type NoteItem = { n: number; title: string; body: ReactNode; tone?: 'quality' }

export function NotesList({ notes, title = 'Notes' }: { notes: NoteItem[]; title?: string }) {
  const { active, setActive } = useContext(NotesCtx)
  return (
    <section aria-labelledby="notes-title">
      <h2 id="notes-title" className="caption !text-fg border-b border-fg pb-2.5">{title}</h2>
      <ol>
        {notes.map((note) => (
          <li key={note.n} id={`note-${note.n}`} tabIndex={-1}
            onMouseEnter={() => setActive(note.n)} onMouseLeave={() => setActive(null)}
            className={clsx('grid grid-cols-[22px_1fr] gap-0 py-3 border-b border-line text-[12.5px] leading-relaxed outline-none transition-colors duration-200',
              active === note.n && 'bg-note/[0.07]')}>
            <span className="font-bold text-note num" aria-hidden>{note.n}</span>
            <div className="min-w-0">
              <span className="sr-only">Note {note.n}: </span>
              <strong className="flex items-center gap-1.5 font-semibold text-fg">
                {note.tone === 'quality' && <AlertTriangle className="h-3.5 w-3.5 text-warn shrink-0" aria-hidden />}{note.title}
              </strong>
              <div className="text-muted">{note.body}</div>
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}
