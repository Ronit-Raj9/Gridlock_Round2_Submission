# Praharī - Incident Pre-positioning Console

**Real-time incident prediction and resource optimization for Bengaluru Traffic Police**

## Overview

Praharī is a sophisticated full-stack web application designed to revolutionize traffic management through predictive incident forecasting, intelligent unit deployment, and real-time operational coordination. Built with modern web technologies, it provides traffic police with AI-powered insights and tools to reduce response times and minimize traffic disruption.

## Key Features

### Dashboard & Real-time Monitoring
- **Command Center**: Central hub showing critical metrics (incident count, active zones, available units, response time)
- **Live Map**: deck.gl-powered visualization of incidents and deployed units across Bengaluru zones
- **Incident Tracking**: Real-time incident list with severity filtering and quick actions

### AI-Powered Forecasting
- **Risk Assessment**: Zone-by-zone incident likelihood predictions using ML models
- **Predictive Deployment**: AI recommendations for optimal unit pre-positioning
- **24-Hour Trend Analysis**: Charts showing historical incident patterns and forecasts

### Resource Management
- **Unit Deployment**: Intelligent deployment planning with unit type selection and impact estimation
- **Resources Page**: Personnel and equipment allocation dashboard
- **Real-time Status**: Track unit availability, location, and incident assignments

### Traffic Operations
- **Incident Management**: Comprehensive incident database with filtering by severity and status
- **Diversion Management**: Create and manage traffic diversions with impact estimation
- **Briefings & Bandobast**: Daily traffic advisories and special event traffic schemes
- **Analytics Dashboard**: System-wide performance metrics and zone-level analysis

### Advanced Tools
- **AI Copilot**: Natural language interface for traffic insights and decision support
- **Settings & Administration**: User preferences, security, and system configuration
- **Role-Based Access**: Dispatcher, Analyst, Officer, and Admin roles with different permissions

## Technology Stack

### Frontend
- **Next.js 16** - React framework with App Router
- **React 19** - UI library with latest features
- **TypeScript** - Type-safe development
- **Tailwind CSS v4** - Utility-first styling
- **shadcn/ui** - High-quality accessible components
- **deck.gl** - WebGL-powered map visualization
- **MapLibre GL** - Open-source map rendering (offline capable)
- **Recharts** - Data visualization library
- **Zustand** - Lightweight state management
- **Zod** - TypeScript-first schema validation

### Backend Architecture
- **Next.js API Routes** - Mock backend for development
- **Simulated Real-time** - SSE-compatible architecture
- **Mock Fixtures** - Realistic test data for 5 zones, 12+ incident types, 10+ unit types

### Design System
- **Dark Theme**: #0f1623 (background), #e8eef8 (foreground)
- **Primary Blue**: #2563eb (authority, action)
- **Accent Amber**: #f59e0b (alertness, warnings)
- **Neutral Slate**: #334155-#64748b (secondary states)
- **Spacing Scale**: 4px base unit
- **Typography**: Geist Sans (body), Geist Mono (code)

## Getting Started

### Prerequisites
- Node.js 18+
- pnpm (recommended) or npm

### Installation

```bash
# Clone and install
git clone <repo-url>
cd prahari
pnpm install

# Start development server
pnpm dev

# Open http://localhost:3000
```

### Demo Login

The app includes a mock authentication system. Use any role to login:

| Role       | Email               | Password |
|------------|---------------------|----------|
| Dispatcher | rajesh@btp.gov.in   | password |
| Analyst    | priya@btp.gov.in    | password |
| Officer    | vikram@btp.gov.in   | password |
| Admin      | ananya@btp.gov.in   | password |

## Project Structure

```
/app
  /dashboard          - Command center main page
  /forecast           - Incident prediction interface
  /deploy             - Unit deployment planning
  /incidents          - Incident management
  /diversions         - Traffic diversion control
  /briefing           - Daily briefings and advisories
  /bandobast          - Special event traffic schemes
  /analytics          - Performance metrics dashboard
  /resources          - Personnel and equipment management
  /copilot            - AI assistant interface
  /settings           - User preferences
  /api                - Backend simulation routes
    /incidents        - Incident CRUD
    /forecast         - Forecast generation
    /units            - Unit management
    /zones            - Zone data
    /deployments      - Deployment planning

/components
  /sidebar.tsx        - Main navigation
  /app-layout.tsx     - Layout wrapper with auth
  /map/               - deck.gl map visualization
  /metric-card.tsx    - KPI cards
  /ui/                - shadcn base components

/lib
  /types.ts           - TypeScript schemas (Zod)
  /fixtures.ts        - Mock data (zones, incidents, units, etc.)
  /auth-store.ts      - Zustand auth store
  /utils.ts           - Tailwind cn helper

/styles
  /globals.css        - Design tokens and theme
```

## Core Data Models

### Zones
Bengaluru is divided into 5 operational zones with risk scores, incident counts, and deployed units.

### Incidents
Incidents have types (accident, congestion, breakdown, construction, event), severity levels (critical, high, medium, low), and statuses (reported, assigned, in-progress, resolved).

### Units
Police units include PCR vehicles, motorbikes, cranes, ambulances, and traffic control personnel with real-time location tracking.

### Forecasts
AI-generated predictions with risk levels, predicted incident counts, and confidence scores updated hourly.

### Deployments
Pre-positioning strategies assigning units to zones with expected impact metrics and duration estimates.

## API Endpoints (Mock Backend)

All endpoints return JSON with timestamps and mock data:

```
GET  /api/incidents          - List incidents (filterable by zone, status)
POST /api/incidents          - Report new incident
GET  /api/forecast           - Get zone forecasts
POST /api/forecast           - Generate new forecast
GET  /api/units              - List units (filterable by zone, availability)
PATCH /api/units             - Update unit status/location
GET  /api/zones              - List all zones
GET  /api/deployments        - List deployments
POST /api/deployments        - Create deployment plan
PATCH /api/deployments       - Update deployment status
```

## Authentication & Authorization

- **Mock Session Store**: Zustand-based session management with persistent storage
- **Role-Based Access Control**: 4 roles with different dashboard visibility
- **No Real Auth**: Development mode with instant role switching
- **Production Ready**: Easily integrable with Auth.js, Keycloak, or other providers

## Map Features

- **deck.gl Layers**: Scatterplot visualization of incidents and units
- **MapLibre GL**: Lightweight, offline-capable base map rendering
- **Interactive**: Click incidents/units for details, hover for info
- **Color Coded**: Red (critical), Amber (high), Blue (medium), Green (available units)
- **Zoom & Pan**: Full map controls for navigation

## Performance Optimizations

- **Next.js Static Generation**: Pages pre-rendered where possible
- **Client-Side Rendering**: Optimal UX for real-time updates
- **Zustand State**: Minimal re-renders with targeted subscriptions
- **Code Splitting**: Route-based chunk splitting via Next.js
- **CSS-in-JS**: Tailwind CSS with minimal bundle size

## Security Considerations

- **No Sensitive Data**: Mock authentication for demo purposes
- **XSS Protection**: React auto-escaping + sanitized fixtures
- **CSRF Ready**: Ready for backend token validation
- **Type Safety**: Full TypeScript coverage
- **Input Validation**: Zod schema validation on API routes

## Future Enhancements

- Real authentication with Auth.js or Keycloak
- Live WebSocket connections for real-time updates
- PostgreSQL integration with Prisma ORM
- Advanced ML models for incident prediction
- Voice integration for Copilot (LiteLLM/Sarvam)
- Push notifications for critical incidents
- Offline functionality with service workers
- Mobile app with React Native
- Integration with actual GPS systems and traffic cameras

## Development Workflows

### Adding a New Page
1. Create `/app/new-page/page.tsx`
2. Add route to sidebar NAV_ITEMS
3. Import necessary components and fixtures
4. Use Recharts for visualizations, shadcn/ui for components

### Adding API Endpoints
1. Create `/app/api/resource/route.ts`
2. Implement GET/POST/PATCH handlers
3. Use Zod for request validation
4. Return JSON with mock data from fixtures

### State Management
- Use Zustand store (`useAuth`, `useDeploymentStore`, etc.)
- Create hooks in `/lib/stores/`
- Subscribe to state with minimal re-renders

## Deployment

### Vercel (Recommended)
```bash
pnpm build
vercel deploy
```

### Docker
```bash
docker build -t praharii .
docker run -p 3000:3000 praharii
```

### Environment Variables
```
NEXT_PUBLIC_API_URL=http://localhost:3000/api
NODE_ENV=production
```

## Contributing

1. Follow TypeScript best practices
2. Use Tailwind CSS for styling (no inline styles)
3. Maintain component composition patterns
4. Write semantic HTML with ARIA labels
5. Test on desktop and mobile viewports

## License

© 2026 Bengaluru Traffic Police. All rights reserved.

## Support

For issues, feature requests, or documentation clarifications, please contact the development team or open an issue in the project repository.

---

**Praharī v1.0** - Making Bengaluru's roads safer, one prediction at a time.
