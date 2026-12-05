import React from 'react'

const STATES = { online: 'Online', offline: 'Offline', connecting: 'Verbindet', disabled: 'Deaktiviert' }
const TRANSPORTS = { stdio: 'Stdio', sse: 'SSE', 'streamable-http': 'Streamable HTTP' }

export default function McpExtensions({ state, connected, send }) {
  const reloading = state?.reloading
  return (
    <section className="panel mcp-panel" aria-labelledby="mcp-title">
      <div className="panel-caption">
        <h2 id="mcp-title">Erweiterungen (MCP)</h2>
        <button type="button" className="secondary" disabled={!connected || reloading}
          onClick={() => send('mcp_reload')}>{reloading ? 'Lädt …' : 'Alle neu laden'}</button>
      </div>
      <div className="mcp-body">
        {state?.error && <p className="memory-error" role="alert">{state.error}</p>}
        {state && <p className="hint">Tool-Freigaben {state.approvalEnabled ? 'aktiv' : 'deaktiviert'}</p>}
        <p className="hint"><strong>Optional, für Fortgeschrittene.</strong> Erweiterungen (MCP-Server) sind Zusatzprogramme, die Solaris neue Fähigkeiten geben –
          z. B. Zugriff auf eine Datenbank oder ein anderes Programm. Solaris braucht keine, um zu funktionieren.</p>
        {!state?.servers.length && <p className="hint">{connected
          ? 'Noch keine Erweiterung eingerichtet. So kommt eine dazu: die Datei jarvis_hud\\mcp_servers.json öffnen (Werkzeuge › Editor), den Server-Eintrag aus der Anleitung der Erweiterung einfügen, speichern und hier „Alle neu laden“ klicken.'
          : 'Keine Verbindung zum Solaris-Hintergrunddienst.'}</p>}
        {state?.servers.length > 0 && (
          <ul className="mcp-servers">
            {state.servers.map(server => (
              <li key={server.id} className="mcp-server">
                <header className="mcp-server-header">
                  <div><h3>{server.id}</h3><span>{TRANSPORTS[server.transport]}</span></div>
                  <span className={'mcp-status ' + server.status}>{STATES[server.status]}</span>
                  <button type="button" className="secondary" disabled={!connected || reloading}
                    aria-label={server.id + ' neu laden'} onClick={() => send('mcp_reload', { server: server.id })}>Neu laden</button>
                </header>
                {server.error && <p className="memory-error">{server.error}</p>}
                {server.tools.length > 0 && (
                  <ul className="mcp-tools" aria-label={'Werkzeuge von ' + server.id}>
                    {server.tools.map(tool => (
                      <li key={tool.id}>
                        <span title={tool.id}>{tool.name}</span>
                        {tool.approval && <span className="mcp-gate">Freigabe</span>}
                      </li>
                    ))}
                  </ul>
                )}
                {server.status === 'online' && !server.tools.length && <p className="hint">Keine Werkzeuge veröffentlicht.</p>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}
