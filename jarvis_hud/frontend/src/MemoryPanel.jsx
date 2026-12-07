import React, { useEffect, useState } from 'react'

export function SourceList({ sources }) {
  return (
    <ol className="source-list" aria-label="Quellen">
      {sources.map(source => (
        <li key={source.ref}>
          {source.url && /^https?:\/\//i.test(source.url) ? (
            <a href={source.url} target="_blank" rel="noopener noreferrer">[{source.ref}] {source.title || source.url}{source.date && ' · ' + source.date}</a>
          ) : source.excerpt ? (
            <details>
              <summary>[{source.ref}] {source.location} · {source.path}</summary>
              <blockquote>{source.excerpt}</blockquote>
            </details>
          ) : <span>[{source.ref}] {source.location} · {source.path}</span>}
        </li>
      ))}
    </ol>
  )
}

export default function MemoryPanel({ connected, ready, facts, status, error, result, send }) {
  const [folder, setFolder] = useState(status?.folder ?? '')
  const [edit, setEdit] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const [text, setText] = useState('')

  useEffect(() => { setFolder(status?.folder ?? '') }, [status?.folder])
  useEffect(() => {
    if (connected) {
      send('memory_get')
      const timer = setInterval(() => send('memory_get'), 4000)
      return () => clearInterval(timer)
    }
  }, [connected, send])
  useEffect(() => {
    if (result?.operation === 'memory_save') setEdit(current => current === result.id ? null : current)
    if (result?.operation === 'memory_delete') setDeleting(current => current === result.id ? null : current)
    if (result?.operation === 'memory_folder') setFolder(result.folder)
  }, [result])

  return (
    <div className="memory-grid">
      <section className="panel" aria-labelledby="facts-heading">
        <div className="panel-caption"><h2 id="facts-heading">Erinnerungen</h2><span className="bracket">{facts.length}</span></div>
        <div className="memory-body">
          <p className="hint">Mit „Merk dir, dass …“ oder „Vergiss nicht …“ eine Erinnerung speichern.</p>
          {error && <p className="memory-error" role="alert">{error}</p>}
          {!facts.length && <p className="hint">{connected ? 'Keine Erinnerungen gespeichert.' : 'Backend getrennt.'}</p>}
          <ul className="memory-facts">
            {facts.map(item => (
              <li key={item.id}>
                {edit === item.id ? (
                  <form onSubmit={event => {
                    event.preventDefault()
                    if (text.trim()) send('memory_save', { id: item.id, text: text.trim() })
                  }}>
                    <textarea aria-label="Erinnerung bearbeiten" maxLength={4000} autoFocus value={text} onChange={event => setText(event.target.value)} />
                    <div className="memory-actions">
                      <button type="submit" className="secondary" disabled={!connected || !text.trim()}>Speichern</button>
                      <button type="button" className="secondary" onClick={() => setEdit(null)}>Abbrechen</button>
                    </div>
                  </form>
                ) : (
                  <>
                    <p className="memory-fact">{item.text}</p>
                    <time dateTime={item.updated}>{new Date(item.updated).toLocaleString('de-DE', { dateStyle: 'medium', timeStyle: 'short' })}</time>
                    {deleting === item.id ? (
                      <div className="memory-actions">
                        <button type="button" className="confirm" disabled={!connected} onClick={() => send('memory_delete', { id: item.id, confirmed: true })}>Endgültig löschen</button>
                        <button type="button" className="secondary" onClick={() => setDeleting(null)}>Abbrechen</button>
                      </div>
                    ) : (
                      <div className="memory-actions">
                        <button type="button" className="secondary" disabled={!connected} onClick={() => { setDeleting(null); setEdit(item.id); setText(item.text) }}>Bearbeiten</button>
                        <button type="button" className="secondary" disabled={!connected} onClick={() => { setEdit(null); setDeleting(item.id) }}>Löschen</button>
                      </div>
                    )}
                  </>
                )}
              </li>
            ))}
          </ul>
        </div>
      </section>
      <section className="panel" aria-labelledby="vault-heading">
        <div className="panel-caption"><h2 id="vault-heading">Dokumententresor</h2><span className="bracket">{status?.phase === 'scanning' ? 'LIEST DATEIEN' : status?.phase === 'embedding' ? 'INDEXIERT' : 'LOKAL'}</span></div>
        <div className="memory-body">
          <form onSubmit={event => { event.preventDefault(); send('memory_folder', { path: folder }) }}>
            <label htmlFor="vault-folder">Windows-Ordner</label>
            <input id="vault-folder" value={folder} onChange={event => setFolder(event.target.value)} placeholder="C:\Solaris II\Dokumente" maxLength={1024} />
            <div className="memory-actions">
              <button type="submit" className="secondary" disabled={!connected || !folder.trim()}>Ordner übernehmen</button>
              {status?.folder && <button type="button" className="secondary" disabled={!connected}
                onClick={() => send('memory_folder', { path: '' })}>Ordner lösen</button>}
            </div>
          </form>
          <p className="hint">PDF, DOCX, Text, Markdown und Quellcode. Änderungen werden automatisch erkannt.</p>
          {status && <p>{status.files} Dateien · {status.chunks} Abschnitte{status.pending > 0 && ' · ' + status.pending + ' warten auf Embeddings'}</p>}
          {connected && (ready === 'missing' || status?.embedding_offline) && <p className="hint">Embedding-Modell prüfen. <code>ollama pull nomic-embed-text</code></p>}
          {status?.error && <p className="memory-error" role="status">{status.error}</p>}
          {!!status?.skipped_count && (
            <details className="memory-skipped"><summary>{status.skipped_count} Dateien übersprungen</summary>
              <ul>{status.skipped.map(item => <li key={item.path}>{item.path} · {item.error}</li>)}</ul>
            </details>
          )}
        </div>
      </section>
    </div>
  )
}
