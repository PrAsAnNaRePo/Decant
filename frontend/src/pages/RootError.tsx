import { useRouter, type ErrorComponentProps } from '@tanstack/react-router'
import { DecantMark } from '../components/Marks'

export function RootError({ error }: ErrorComponentProps) {
  const router = useRouter()
  const message =
    error instanceof Error && error.message
      ? error.message
      : 'Something interrupted the request. Try again in a moment.'

  return (
    <div className="status-page">
      <DecantMark className="status-mark" title="Decant" />
      <h1 className="status-title">The control plane did not answer.</h1>
      <p className="status-body">{message}</p>
      <button
        type="button"
        className="button-primary"
        onClick={() => void router.invalidate()}
      >
        Try again
      </button>
    </div>
  )
}
