export function FlightArt() {
  return (
    <figure className="login-figure">
      <svg
        className="flight-art"
        viewBox="0 0 760 700"
        fill="none"
        aria-hidden="true"
        focusable="false"
      >
        <g className="flight-traces">
          <path d="M-30 130C110 130 190 240 350 354" opacity=".14" />
          <path d="M-30 190C120 190 205 275 350 354" opacity=".18" />
          <path d="M-30 250C130 250 220 310 350 354" opacity=".24" />
          <path d="M-30 310C140 310 235 340 350 354" opacity=".3" />
          <path d="M-30 370C150 370 250 365 350 354" opacity=".38" />
        </g>
        <path
          className="flight-main"
          d="M350 354C470 354 510 438 590 486c50 30 100 44 170 50"
        />
        <path
          className="flight-scan"
          d="M350 354C470 354 510 438 590 486c50 30 100 44 170 50"
        />
        <g className="flight-nodes">
          <path d="M350 348l6 6-6 6-6-6 6-6Z" />
          <path d="M590 480l6 6-6 6-6-6 6-6Z" />
        </g>
      </svg>
      <figcaption className="login-caption">
        Many calls become one smaller path.
      </figcaption>
    </figure>
  )
}
