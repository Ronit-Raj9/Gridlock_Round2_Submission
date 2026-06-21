import type { BandobastRes } from '@/types/api'

export function formatBandobastOrder(plan: BandobastRes): string {
  if (plan.order_text) return plan.order_text
  const mp = plan.manpower
  const officers = plan.officers_needed
  const venue = plan.venue_name
  const barricade = plan.barricade ?? {}
  const zones = (barricade.zones as string[] | undefined) ?? []
  const devices = (barricade.devices as Record<string, number> | undefined) ?? {}
  const primary = plan.diversion.primary.join(' → ')
  const alt = plan.diversion.alt.join(', ')

  return `BANDOBAST ORDER — ${plan.date} · Shift S${plan.shift + 1}
Event: ${plan.event_type} at ${venue}
Expected crowd: ${plan.expected_crowd.toLocaleString()}

MANPOWER
• ${officers} officers required
• Staging on venue: ${mp.staging_on_venue}
• Perimeter: ${mp.perimeter} · Traffic control: ${mp.traffic_control} · Reserve: ${mp.reserve}

BARRICADE (IRC SP:55)
• Zones: ${zones.join(', ') || 'See barricade spec'}
• Devices: ${Object.entries(devices).map(([k, v]) => `${k}×${v}`).join(', ') || '—'}

DIVERSION
• Primary: ${primary}
• Alternate: ${alt}

STAGING
• Medical: ${plan.medical_notes}
• Exit: ${plan.exit_notes}

Coverage ${plan.coverage_pct.toFixed(1)}% · Response ${plan.exp_resp_min?.toFixed(1) ?? '—'} min
(Proposal — requires ACP/DCP approval.)`
}

export function barricadeZoneRows(plan: BandobastRes) {
  const barricade = plan.barricade ?? {}
  const zones = (barricade.zones as string[] | undefined) ?? []
  const devices = (barricade.devices as Record<string, number> | undefined) ?? {}
  if (!zones.length) return []
  return zones.map((z, i) => ({
    id: `B${i + 1}`,
    type: z,
    location: plan.venue_name,
    officers: 2,
    cones: Number(devices.cones ?? devices.barrier ?? 8),
  }))
}