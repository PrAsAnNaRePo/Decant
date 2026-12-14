import { Link } from '@tanstack/react-router'
import { DecantMark, TrailingArrow } from '../components/Marks'

export function NotFoundPage() {
  return (
    <div className="status-page">
      <DecantMark className="status-mark" title="Decant" />
      <h1 className="status-title">This path is not on the plan.</h1>
      <p className="status-body">The page you asked for does not exist.</p>
      <Link to="/projects" className="text-link">
        Back to projects
        <TrailingArrow className="text-link-arrow" />
      </Link>
    </div>
  )
}
