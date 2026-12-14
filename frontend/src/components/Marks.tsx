type MarkProps = {
  className?: string
  title?: string
}

// Decant: three layers in a vessel; the clear top layer pours off as a drop, the rest stays behind.
export function DecantMark({ className, title }: MarkProps) {
  return (
    <svg
      className={className}
      viewBox="0 0 32 28"
      fill="none"
      role={title ? 'img' : undefined}
      aria-hidden={title ? undefined : true}
    >
      {title ? <title>{title}</title> : null}
      <path
        d="M3 7.5h11.5c4.6 0 7.6 2.3 8.9 6.2"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <path
        d="M3 13.5h10"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        opacity=".55"
      />
      <path
        d="M3 19.5h6.5"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        opacity=".3"
      />
      <path
        d="M24.1 16.4c1.7 2.4 2.6 3.8 2.6 5.1a2.7 2.7 0 0 1-5.4 0c0-1.3.9-2.7 2.8-5.1Z"
        fill="currentColor"
      />
    </svg>
  )
}

export function OverviewMark({ className }: MarkProps) {
  return (
    <svg className={className} viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <path
        d="M2 13h9"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity=".55"
      />
      <path
        d="M2 7h5"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity=".3"
      />
      <path d="M11.6 9.3 16 7.6l-1.7 4.2-1.3-1.5-1.4-1Z" fill="currentColor" />
    </svg>
  )
}

export function TracesMark({ className }: MarkProps) {
  return (
    <svg className={className} viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <path
        d="M2 6h8"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity=".55"
      />
      <path
        d="M2 12h8"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity=".55"
      />
      <path d="M11.4 4.6 15 3.2l-1.3 3.4-1.1-1.2-1.2-.8Z" fill="currentColor" />
      <path
        d="M11.4 10.6 15 9.2l-1.3 3.4-1.1-1.2-1.2-.8Z"
        fill="currentColor"
        opacity=".35"
      />
    </svg>
  )
}

export function EvalsMark({ className }: MarkProps) {
  return (
    <svg className={className} viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <path
        d="M2 6h7"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity=".55"
      />
      <path
        d="M2 12h4"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity=".3"
      />
      <path
        d="m9.6 11.4 2.2 2.2L16 8.4"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function TrailingArrow({ className }: MarkProps) {
  return (
    <svg className={className} viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <path
        d="M3 11 11 3M5 3h6v6"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function BackArrow({ className }: MarkProps) {
  return (
    <svg className={className} viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <path
        d="M11.5 7h-9M6 3.5 2.5 7 6 10.5"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function DatasetsMark({ className }: MarkProps) {
  return (
    <svg className={className} viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <path d="M2 4.5h9" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" opacity=".3" />
      <path d="M2 9h9" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" opacity=".55" />
      <path d="M2 13.5h9" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
      <path
        d="M13.6 3.5H15.5v11h-1.9"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function DownloadMark({ className }: MarkProps) {
  return (
    <svg className={className} viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <path
        d="M7 2v6.6M4.2 6 7 8.8 9.8 6M3 11.8h8"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
