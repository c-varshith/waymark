/** WAYMARK mark: a lane-yellow hexagon with an asphalt route line ending in a waypoint. Drawn fresh. */
export function LogoMark({ size = 36 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <polygon points="32,4 56.25,18 56.25,46 32,60 7.75,46 7.75,18" fill="#F5B700" stroke="#1E2327" strokeWidth="3" strokeLinejoin="round" />
      <path d="M17 43 L27 31 L35 38 L46 22" fill="none" stroke="#1E2327" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M17 43 L27 31 L35 38 L46 22" fill="none" stroke="#F5B700" strokeWidth="1.2" strokeDasharray="3 4" strokeLinecap="round" />
      <circle cx="46" cy="22" r="4.5" fill="#1E2327" /><circle cx="46" cy="22" r="1.8" fill="#F5B700" />
    </svg>
  )
}
export function Wordmark() {
  return <span className="wordmark"><LogoMark /><span className="wordmark__text">WAYMARK</span></span>
}
