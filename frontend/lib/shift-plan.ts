import type { ShiftPlanDeployView, ShiftPlanShift } from '@/types/api'

export const MAX_RELOCATIONS = 3

/** Map backend shift-plan item to deploy UI (backend already applies relocation cap). */
export function shiftPlanToDeployView(item: ShiftPlanShift): ShiftPlanDeployView {
  return {
    shift: item.shift,
    label: item.label,
    hours: item.hours,
    rows: item.rows.map((r) => ({
      corridor_id: r.corridor_id,
      corridor_name: r.corridor_name,
      current_units: r.current_units,
      planned_units: r.planned_units,
      delta: r.delta,
      attendance_gap: r.attendance_gap,
    })),
    relocations: item.relocations,
    max_relocations: item.max_relocations,
    attendance_gaps: item.attendance_gaps,
    placement: item.placement,
    coverage_pct: item.coverage_pct,
    exp_resp_min: item.exp_resp_min,
    approved: item.approved,
    published: item.published,
  }
}