import { errorDetails } from '../lib/api'

/** Toast / alert body for an error: one line, or a list (e.g. one entry per invalid input). */
export function ErrorList({ error }: { error: unknown }) {
  const lines = errorDetails(error)
  if (lines.length === 1) return <>{lines[0]}</>
  return (
    <ul className="mt-0.5 list-disc space-y-0.5 pl-4">
      {lines.map((l) => (
        <li key={l}>{l}</li>
      ))}
    </ul>
  )
}
