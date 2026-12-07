import { renderToString } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import RefusedValue from './RefusedValue'

const refused = {
  metric: 'metric-x cycle time',
  team: 'team-alpha',
  period: '2026-11',
  code: 'period_not_closed',
  reason: 'November 2026 is not closed yet.',
} as const

describe('RefusedValue', () => {
  it('shows the refusal code and its reason', () => {
    const html = renderToString(<RefusedValue {...refused} />)
    expect(html).toContain('period_not_closed')
    expect(html).toContain('November 2026 is not closed yet.')
  })

  it('names the metric, the team and the period, and marks the value refused', () => {
    const html = renderToString(<RefusedValue {...refused} />)
    expect(html).toContain('metric-x cycle time')
    expect(html).toContain('team-alpha · 2026-11')
    expect(html).toContain('Refused')
  })

  it('shows no number in place of the refused value', () => {
    const html = renderToString(<RefusedValue {...refused} />)
    const value = html.match(/data-part="value"[^>]*>([^<]*)</)?.[1]
    expect(value).toBe('—')
  })
})
