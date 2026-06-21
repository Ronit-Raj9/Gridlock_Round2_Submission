import { User, Zone, Incident, Unit, Forecast, Deployment, Diversion, Briefing, Bandobast, AnalyticsMetric } from './types'

// Mock User (for mock session)
export const mockUser: User = {
  id: 'user-1',
  name: 'Rajesh Kumar',
  email: 'rajesh.kumar@btp.gov.in',
  role: 'dispatcher',
  division: 'North Zone',
  avatar: 'https://api.dicebear.com/7.x/avataaars/svg?seed=RajeshKumar',
}

// Mock Zones (Bengaluru divisions)
export const mockZones: Zone[] = [
  {
    id: 'zone-1',
    name: 'North Zone',
    center: { lat: 13.1939, lng: 77.5941 },
    bounds: {
      nw: { lat: 13.25, lng: 77.45 },
      se: { lat: 13.1, lng: 77.75 },
    },
    riskScore: 72,
    incidentCount: 8,
    unitsDeployed: 5,
  },
  {
    id: 'zone-2',
    name: 'South Zone',
    center: { lat: 12.9716, lng: 77.5946 },
    bounds: {
      nw: { lat: 13.05, lng: 77.45 },
      se: { lat: 12.85, lng: 77.75 },
    },
    riskScore: 65,
    incidentCount: 6,
    unitsDeployed: 4,
  },
  {
    id: 'zone-3',
    name: 'East Zone',
    center: { lat: 13.0827, lng: 77.7021 },
    bounds: {
      nw: { lat: 13.15, lng: 77.6 },
      se: { lat: 13.0, lng: 77.85 },
    },
    riskScore: 58,
    incidentCount: 4,
    unitsDeployed: 3,
  },
  {
    id: 'zone-4',
    name: 'West Zone',
    center: { lat: 13.0479, lng: 77.4892 },
    bounds: {
      nw: { lat: 13.15, lng: 77.35 },
      se: { lat: 12.95, lng: 77.65 },
    },
    riskScore: 81,
    incidentCount: 11,
    unitsDeployed: 6,
  },
  {
    id: 'zone-5',
    name: 'Central Zone',
    center: { lat: 13.0827, lng: 77.5946 },
    bounds: {
      nw: { lat: 13.15, lng: 77.5 },
      se: { lat: 13.0, lng: 77.65 },
    },
    riskScore: 89,
    incidentCount: 15,
    unitsDeployed: 8,
  },
]

// Mock Incidents
export const mockIncidents: Incident[] = [
  {
    id: 'incident-1',
    type: 'accident',
    severity: 'critical',
    location: { lat: 13.0852, lng: 77.5946 },
    zoneId: 'zone-5',
    title: 'Multi-vehicle collision on MG Road',
    description: 'Rear-end collision involving 3 vehicles near Forum mall',
    reportedAt: new Date(Date.now() - 15 * 60000),
    status: 'in-progress',
    unitsResponded: 4,
    estimatedDuration: 45,
  },
  {
    id: 'incident-2',
    type: 'congestion',
    severity: 'high',
    location: { lat: 13.1939, lng: 77.5941 },
    zoneId: 'zone-1',
    title: 'Heavy congestion on Outer Ring Road',
    description: 'Peak hour congestion due to ongoing construction',
    reportedAt: new Date(Date.now() - 30 * 60000),
    status: 'assigned',
    unitsResponded: 2,
    estimatedDuration: 60,
  },
  {
    id: 'incident-3',
    type: 'breakdown',
    severity: 'medium',
    location: { lat: 12.9716, lng: 77.5946 },
    zoneId: 'zone-2',
    title: 'Bus breakdown on Bannerghatta Road',
    description: 'Heavy vehicle blocking one lane',
    reportedAt: new Date(Date.now() - 8 * 60000),
    status: 'assigned',
    unitsResponded: 1,
    estimatedDuration: 20,
  },
]

// Mock Units
export const mockUnits: Unit[] = [
  {
    id: 'unit-1',
    name: 'PCR-701',
    type: 'pcr',
    callSign: '701',
    location: { lat: 13.0852, lng: 77.5946 },
    zoneId: 'zone-5',
    available: false,
    crew: ['Officer Sharma', 'Constable Patel'],
    responseTime: 3.2 * 60,
    currentIncident: 'incident-1',
  },
  {
    id: 'unit-2',
    name: 'Bike-501',
    type: 'bike',
    callSign: 'B501',
    location: { lat: 13.1939, lng: 77.5941 },
    zoneId: 'zone-1',
    available: true,
    crew: ['Officer Desai'],
    responseTime: 4.5 * 60,
  },
  {
    id: 'unit-3',
    name: 'Crane-301',
    type: 'crane',
    callSign: 'CR301',
    location: { lat: 12.9716, lng: 77.5946 },
    zoneId: 'zone-2',
    available: false,
    crew: ['Operator Singh', 'Assistant Kumar'],
    responseTime: 8.2 * 60,
    currentIncident: 'incident-3',
  },
]

// Mock Forecasts
export const mockForecasts: Forecast[] = [
  {
    id: 'forecast-1',
    zoneId: 'zone-5',
    timestamp: new Date(Date.now() + 2 * 3600000),
    riskLevel: 'critical',
    predictedIncidents: 3,
    confidence: 0.87,
    factors: ['Peak hour approaching', 'Construction ongoing', 'Historical patterns'],
  },
  {
    id: 'forecast-2',
    zoneId: 'zone-1',
    timestamp: new Date(Date.now() + 2 * 3600000),
    riskLevel: 'high',
    predictedIncidents: 2,
    confidence: 0.72,
    factors: ['School peak hours', 'Weather conditions'],
  },
]

// Mock Deployments
export const mockDeployments: Deployment[] = [
  {
    id: 'deploy-1',
    zoneId: 'zone-5',
    unitIds: ['unit-1', 'unit-2'],
    startTime: new Date(),
    endTime: new Date(Date.now() + 3 * 3600000),
    reason: 'Proactive pre-positioning for forecasted incidents',
    expectedImpact: 35,
    status: 'active',
  },
]

// Mock Diversions
export const mockDiversions: Diversion[] = [
  {
    id: 'divert-1',
    fromRoute: 'MG Road towards Forum',
    toRoute: 'Residency Road diversion',
    reason: 'Multi-vehicle accident near Forum mall',
    severity: 'critical',
    startTime: new Date(Date.now() - 10 * 60000),
    estimatedImpact: 42,
    affectedZones: ['zone-5'],
  },
]

// Mock Briefings
export const mockBriefings: Briefing[] = [
  {
    id: 'brief-1',
    title: 'Daily Traffic Advisory - 21 June 2026',
    content: `**Morning Peak Hours (07:00-10:00)**
- Heavy congestion expected on Outer Ring Road
- Deploy additional units to North Zone
- Monitor peak hour incidents

**Evening Peak Hours (17:00-20:00)**
- Expect increased incidents around IT Parks
- Construction ongoing on MG Road - plan diversions`,
    createdBy: 'user-1',
    createdAt: new Date(Date.now() - 2 * 3600000),
    zones: ['zone-1', 'zone-5'],
    priority: 'high',
  },
]

// Mock Bandobasts
export const mockBandobasts: Bandobast[] = [
  {
    id: 'bandh-1',
    name: 'India Day Parade Traffic Scheme',
    description: 'Special traffic management for Republic Day parade at Parade Ground',
    event: 'India Day Parade 2026',
    startDate: new Date(Date.now() + 7 * 24 * 3600000),
    endDate: new Date(Date.now() + 8 * 24 * 3600000),
    affectedZones: ['zone-1', 'zone-5'],
    restrictions: [
      'No vehicle entry on route A, B, C',
      'One-way traffic on surrounding streets',
      'Public transport diverted',
    ],
    deployedUnits: ['unit-1', 'unit-2', 'unit-3'],
    createdBy: 'user-1',
  },
]

// Mock Analytics Metrics
export const mockAnalyticsMetrics: AnalyticsMetric[] = [
  {
    id: 'metric-1',
    name: 'Average Response Time',
    value: 4.2,
    unit: 'minutes',
    change: -12,
    trend: 'down',
    timestamp: new Date(),
  },
  {
    id: 'metric-2',
    name: 'Incident Resolution Rate',
    value: 94.3,
    unit: '%',
    change: 2.1,
    trend: 'up',
    timestamp: new Date(),
  },
  {
    id: 'metric-3',
    name: 'Units Efficiency',
    value: 87.6,
    unit: '%',
    change: -3.2,
    trend: 'down',
    timestamp: new Date(),
  },
]

// Historical incident data for charts
export const generateIncidentTimeSeries = () => {
  const data = []
  for (let i = 24; i >= 0; i--) {
    const time = new Date()
    time.setHours(time.getHours() - i)
    data.push({
      hour: time.getHours().toString().padStart(2, '0') + ':00',
      incidents: Math.floor(Math.random() * 12) + 3,
      resolved: Math.floor(Math.random() * 10) + 2,
    })
  }
  return data
}

// Zone performance data
export const generateZonePerformance = (zones: Zone[]) => {
  return zones.map(zone => ({
    name: zone.name,
    riskScore: zone.riskScore,
    responseTime: (Math.random() * 3 + 3).toFixed(1),
    incidents: zone.incidentCount,
    units: zone.unitsDeployed,
  }))
}
