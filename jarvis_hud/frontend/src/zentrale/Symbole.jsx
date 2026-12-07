import React from 'react'

// Liniensymbole der Zentrale (Farbe = Schriftfarbe).
const PFADE = {
  chat: <path d="M4 5h16v10H9l-5 4z" />,
  verlauf: <path d="M5 6h14M5 12h14M5 18h9" />,
  gehirn: <><circle cx="12" cy="12" r="8" /><path d="M12 4v16M4 12h16M7 7l10 10M17 7L7 17" /></>,
  werkzeuge: <path d="M14 6l4 4-8 8H6v-4zM13 7l4 4" />,
  zuhause: <path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z" />,
  agenten: <><circle cx="12" cy="7" r="3" /><circle cx="5" cy="17" r="2.5" /><circle cx="19" cy="17" r="2.5" /><path d="M10 9.5L6.5 15M14 9.5l3.5 5.5" /></>,
  kreativ: <path d="M4 20l4-1 11-11-3-3L5 16zM14 6l3 3" />,
  dreid: <path d="M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9" />,
  einstellungen: <><circle cx="12" cy="12" r="3" /><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1" /></>,
  klassisch: <><rect x="4" y="4" width="16" height="16" rx="2" /><path d="M4 9h16M9 9v11" /></>,
  mikro: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0014 0M12 18v3" /></>,
  mikroaus: <path d="M3 3l18 18M9 9v2a3 3 0 004.4 2.7M15 10V6a3 3 0 00-5.1-2.1M5 11a7 7 0 0011.2 5.6M19 11a7 7 0 01-.3 2M12 18v3" />,
  suche: <><circle cx="11" cy="11" r="6" /><path d="M20 20l-4.5-4.5" /></>,
  start: <><circle cx="12" cy="12" r="3" /><circle cx="12" cy="12" r="8" /></>,
  wissen: <path d="M5 4h10l4 4v12H5zM14 4v5h5M8 13h8M8 17h6" />,
  verbindungen: <><circle cx="6" cy="12" r="2.5" /><circle cx="18" cy="6" r="2.5" /><circle cx="18" cy="18" r="2.5" /><path d="M8.3 11l7.4-4M8.3 13l7.4 4" /></>,
  system: <><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" /></>,
  studio: <><rect x="3" y="4" width="6" height="5" rx="1.5" /><rect x="15" y="4" width="6" height="5" rx="1.5" /><rect x="9" y="15" width="6" height="5" rx="1.5" /><path d="M9 6.5h6M18 9v3H12v3" /></>,
  welt: <><circle cx="12" cy="12" r="8.5" /><path d="M3.5 12h17M12 3.5c2.6 2.4 3.8 5.2 3.8 8.5s-1.2 6.1-3.8 8.5c-2.6-2.4-3.8-5.2-3.8-8.5S9.4 5.9 12 3.5z" /></>,
  zurueck: <path d="M15 5l-7 7 7 7" />,
  pfeil: <path d="M9 5l7 7-7 7" />,
}

export default function Symbol({ name }) {
  return <svg className="zj-ic" viewBox="0 0 24 24" aria-hidden="true">{PFADE[name] ?? PFADE.start}</svg>
}

// Bereich im Solaris-Menü → Symbol
export const BEREICH_SYMBOL = {
  start: 'start', gespraech: 'chat', wissen: 'wissen', werkzeuge: 'werkzeuge', kreativ: 'kreativ',
  zuhause: 'zuhause', verbindungen: 'verbindungen', system: 'system',
}
