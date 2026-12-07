import React, { useState } from 'react'

export function ScanImage({ scan, approval = false }) {
  const { image, title, width, height, box } = scan
  return (
    <figure className={'optical-figure' + (approval ? ' approval-scan' : '')}>
      <div className="optical-frame" style={{ aspectRatio: width + ' / ' + height, maxWidth: width / height * (approval ? 225 : 155) }}>
        <img src={'data:image/jpeg;base64,' + image} alt={'Scan von ' + title} />
        {box && <span className="optical-box" aria-hidden="true" style={{
          left: box[0] / width * 100 + '%', top: box[1] / height * 100 + '%',
          width: (box[2] - box[0]) / width * 100 + '%', height: (box[3] - box[1]) / height * 100 + '%',
        }} />}
      </div>
      <figcaption>{title}{box && ' · markiertes Ziel'}</figcaption>
    </figure>
  )
}

export default function OpticalSensor({ status, scan, watched, windows, connected, busy, ready, send, submit }) {
  const [choosing, setChoosing] = useState(false)
  const captions = { ready: 'BEREIT', missing: 'MODELL FEHLT', offline: 'OFFLINE', checking: 'PRÜFUNG' }
  const selecting = connected && choosing
  return (
    <section className="panel optical">
      <div className="panel-caption"><h2>Bildschirm-Analyse</h2><span className="bracket">{connected ? captions[status] : captions.offline}</span></div>
      <div className="optical-body">
        {scan && <ScanImage scan={scan} />}
        {watched && <p className="optical-context">Kontext · {watched.title}</p>}
        {status === 'missing' && <p className="optical-context">Starte den Installer erneut, um das Bildmodell nachzuladen.</p>}
        <div className="optical-controls">
          <button type="button" className="secondary" disabled={!connected} aria-expanded={selecting} onClick={() => {
            if (!selecting) send('vision_windows')
            setChoosing(!selecting)
          }}>Fenster wählen</button>
          {watched && <button type="button" className="secondary" onClick={() => send('vision_select', { hwnd: null })}>Lösen</button>}
          <button type="button" className="secondary" disabled={!ready || status !== 'ready' || busy} onClick={() =>
            submit(watched ? 'Fasse den sichtbaren Arbeitskontext meines angehefteten Fensters zusammen.' :
              'Fasse zusammen, was gerade auf meinem Bildschirm sichtbar ist.')} >Analysieren</button>
        </div>
        {selecting && <label className="optical-picker">Arbeitsfenster
          <select value="" onChange={event => {
            if (event.target.value) {
              send('vision_select', { hwnd: Number(event.target.value) })
              setChoosing(false)
            }
          }}>
            <option value="">{windows.length ? 'Bitte auswählen' : 'Keine verfügbaren Fenster'}</option>
            {windows.map(window => <option key={window.hwnd} value={window.hwnd}>{window.title}</option>)}
          </select>
        </label>}
      </div>
    </section>
  )
}
