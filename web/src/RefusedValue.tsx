import './RefusedValue.css'

// The closed code list of F1 ADR 0007, mirrored from src/evidence_meter/shared/refusal.py.
export type RefusalCode =
  | 'person_breakdown_refused'
  | 'period_not_closed'
  | 'definitions_missing'
  | 'definition_retired'
  | 'snapshot_missing'
  | 'unmapped_states'
  | 'snapshot_invalid'

export interface RefusedValueProps {
  metric: string
  team: string
  period: string
  code: RefusalCode
  reason: string
}

// One team-level value the Evidence Guard refused, shown with its code and reason instead of a number.
function RefusedValue({ metric, team, period, code, reason }: RefusedValueProps) {
  return (
    <section className="refused-value" data-testid="refused-value" aria-label={`${metric}: refused`}>
      <div className="refused-value__head">
        <h2 className="refused-value__metric">{metric}</h2>
        <span className="refused-value__badge">Refused</span>
      </div>
      <p className="refused-value__scope">{`${team} · ${period}`}</p>
      <p className="refused-value__value" data-part="value" aria-hidden="true">
        —
      </p>
      <code className="refused-value__code">{code}</code>
      <p className="refused-value__reason">{reason}</p>
    </section>
  )
}

export default RefusedValue
