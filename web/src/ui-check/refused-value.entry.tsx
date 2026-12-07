// Page for `make ui-check`: the component inside the app's own styles, with invented data.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '../index.css'
import RefusedValue from '../RefusedValue'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <div style={{ padding: 24 }}>
      <RefusedValue
        metric="metric-x cycle time"
        team="team-alpha"
        period="2026-11"
        code="period_not_closed"
        reason="November 2026 is not closed yet. The value can be computed from 1 December 2026, 00:00 UTC."
      />
    </div>
  </StrictMode>,
)
