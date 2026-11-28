import { createRoot } from 'react-dom/client'

import { Mascot, type MascotPose } from '../src/components/Mascot'
import '../src/index.css'

const POSES: MascotPose[] = ['stand', 'sit', 'toboggan', 'swim', 'dive']

/** One row of poses on scene water and ice, in the theme given (rim on in both). */
function Row({ theme }: { theme: 'light' | 'dark' }) {
  return (
    <div data-theme={theme} className="flex gap-4 p-4">
      {POSES.map((pose) => (
        <figure key={pose} className="flex flex-col items-center gap-1">
          <div className="grid size-36 place-items-center rounded-md bg-scene-water">
            <Mascot pose={pose} size={120} rim />
          </div>
          <figcaption className="text-xs text-muted">{pose}</figcaption>
        </figure>
      ))}
    </div>
  )
}

function Sheet() {
  return (
    <main className="flex flex-col gap-2 p-4">
      <h1 className="text-lg font-semibold">Cánh Cụt poses</h1>
      <section className="rounded-sheet bg-surface">
        <Row theme="light" />
      </section>
    </main>
  )
}

const theme = new URLSearchParams(location.search).get('theme') === 'dark' ? 'dark' : 'light'
document.documentElement.dataset.theme = theme
createRoot(document.getElementById('root')!).render(<Sheet />)
