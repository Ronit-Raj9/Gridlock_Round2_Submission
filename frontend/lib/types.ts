import { z } from 'zod'

// User & Auth
export const UserRoleSchema = z.enum(['dispatcher', 'analyst', 'officer', 'admin'])
export type UserRole = z.infer<typeof UserRoleSchema>

export const UserSchema = z.object({
  id: z.string(),
  name: z.string(),
  email: z.string().email(),
  role: UserRoleSchema,
  division: z.string(),
  avatar: z.string().optional(),
})
export type User = z.infer<typeof UserSchema>

export const SessionSchema = z.object({
  user: UserSchema,
  expiresAt: z.date(),
})
export type Session = z.infer<typeof SessionSchema>

// Geographic & Map
export const LatLngSchema = z.object({
  lat: z.number(),
  lng: z.number(),
})
export type LatLng = z.infer<typeof LatLngSchema>

export const ZoneSchema = z.object({
  id: z.string(),
  name: z.string(),
  center: LatLngSchema,
  bounds: z.object({
    nw: LatLngSchema,
    se: LatLngSchema,
  }),
  riskScore: z.number().min(0).max(100),
  incidentCount: z.number(),
  unitsDeployed: z.number(),
})
export type Zone = z.infer<typeof ZoneSchema>

// Incidents
export const IncidentTypeSchema = z.enum(['accident', 'congestion', 'construction', 'event', 'breakdown', 'other'])
export const IncidentSeveritySchema = z.enum(['low', 'medium', 'high', 'critical'])

export const IncidentSchema = z.object({
  id: z.string(),
  type: IncidentTypeSchema,
  severity: IncidentSeveritySchema,
  location: LatLngSchema,
  zoneId: z.string(),
  title: z.string(),
  description: z.string(),
  reportedAt: z.date(),
  resolvedAt: z.date().optional(),
  unitsResponded: z.number(),
  estimatedDuration: z.number(), // minutes
  status: z.enum(['reported', 'assigned', 'in-progress', 'resolved']),
})
export type Incident = z.infer<typeof IncidentSchema>

// Units (Traffic Police)
export const UnitTypeSchema = z.enum(['pcr', 'bike', 'crane', 'ambulance', 'traffic-control'])

export const UnitSchema = z.object({
  id: z.string(),
  name: z.string(),
  type: UnitTypeSchema,
  callSign: z.string(),
  location: LatLngSchema,
  zoneId: z.string(),
  available: z.boolean(),
  crew: z.array(z.string()),
  responseTime: z.number(), // seconds
  currentIncident: z.string().optional(),
})
export type Unit = z.infer<typeof UnitSchema>

// Forecast
export const ForecastSchema = z.object({
  id: z.string(),
  zoneId: z.string(),
  timestamp: z.date(),
  riskLevel: z.enum(['low', 'moderate', 'high', 'critical']),
  predictedIncidents: z.number(),
  confidence: z.number(),
  factors: z.array(z.string()),
})
export type Forecast = z.infer<typeof ForecastSchema>

// Deployment Plan
export const DeploymentSchema = z.object({
  id: z.string(),
  zoneId: z.string(),
  unitIds: z.array(z.string()),
  startTime: z.date(),
  endTime: z.date(),
  reason: z.string(),
  expectedImpact: z.number(), // percentage reduction in response time
  status: z.enum(['proposed', 'active', 'completed', 'cancelled']),
})
export type Deployment = z.infer<typeof DeploymentSchema>

// Diversion
export const DiversionSchema = z.object({
  id: z.string(),
  fromRoute: z.string(),
  toRoute: z.string(),
  reason: z.string(),
  severity: IncidentSeveritySchema,
  startTime: z.date(),
  endTime: z.date().optional(),
  affectedZones: z.array(z.string()),
  estimatedImpact: z.number(), // percentage
})
export type Diversion = z.infer<typeof DiversionSchema>

// Analytics
export const AnalyticsMetricSchema = z.object({
  id: z.string(),
  name: z.string(),
  value: z.number(),
  unit: z.string(),
  change: z.number(), // percentage
  trend: z.enum(['up', 'down', 'stable']),
  timestamp: z.date(),
})
export type AnalyticsMetric = z.infer<typeof AnalyticsMetricSchema>

// Briefing
export const BriefingSchema = z.object({
  id: z.string(),
  title: z.string(),
  content: z.string(),
  createdBy: z.string(),
  createdAt: z.date(),
  zones: z.array(z.string()),
  priority: z.enum(['low', 'medium', 'high']),
})
export type Briefing = z.infer<typeof BriefingSchema>

// Bandobast (Traffic Management Scheme)
export const BandobastSchema = z.object({
  id: z.string(),
  name: z.string(),
  description: z.string(),
  event: z.string(),
  startDate: z.date(),
  endDate: z.date(),
  affectedZones: z.array(z.string()),
  restrictions: z.array(z.string()),
  deployedUnits: z.array(z.string()),
  createdBy: z.string(),
})
export type Bandobast = z.infer<typeof BandobastSchema>
