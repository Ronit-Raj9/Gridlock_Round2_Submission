/** Command-center inject dropdown (F13) */
export const INJECT_PRESETS = [
  {
    id: 'rcb-match',
    label: 'RCB match-end surge',
    corridor_id: 4,
    magnitude: 3,
    time: '19:00',
    description: 'Chinnaswamy Stadium crowd dispersal ×3',
  },
  {
    id: 'rain-flood',
    label: 'Heavy rain waterlogging',
    corridor_id: 10,
    magnitude: 2,
    time: '17:30',
    description: 'Mysore Road monsoon backlog',
  },
  {
    id: 'festival',
    label: 'Festival procession',
    corridor_id: 5,
    magnitude: 2.5,
    time: '20:00',
    description: 'CBD procession spillover',
  },
]

export const SCENARIO_PRESETS = [
  {
    id: 'rcb-match',
    label: 'RCB match-end surge',
    corridor_id: 4,
    magnitude: 3,
    time: '19:00',
    description: 'Chinnaswamy Stadium crowd dispersal ×3',
  },
  {
    id: 'rain-flood',
    label: 'Heavy rain waterlogging',
    corridor_id: 10,
    magnitude: 2,
    time: '17:30',
    description: 'Mysore Road monsoon backlog',
  },
  {
    id: 'festival',
    label: 'Festival procession',
    corridor_id: 5,
    magnitude: 2.5,
    time: '20:00',
    description: 'CBD procession spillover',
  },
]

export const BANDOBAST_VENUES = [
  { id: 'chinnaswamy', label: 'Chinnaswamy Stadium', corridor_id: 4 },
  { id: 'palace', label: 'Palace Grounds', corridor_id: 3 },
  { id: 'freedom-park', label: 'Freedom Park', corridor_id: 5 },
]

export const WHY_DRIVERS = [
  'recent-incident momentum',
  'peak shift load',
  'weekday pattern',
  'rain-flag',
  'planned-event proximity',
]