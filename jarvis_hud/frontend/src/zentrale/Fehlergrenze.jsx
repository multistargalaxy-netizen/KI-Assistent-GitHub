import React from 'react'

// Fängt Fehler in einem Bereich ab, damit nicht die ganze App schwarz wird.
export default class Fehlergrenze extends React.Component {
  constructor(props) { super(props); this.state = { fehler: null } }
  static getDerivedStateFromError(fehler) { return { fehler } }
  componentDidCatch(fehler, info) { console.error('Solaris-Bereich abgestürzt:', fehler, info?.componentStack) }
  render() {
    if (!this.state.fehler) return this.props.children
    return <div className="zj-fehlergrenze" role="alert">
      <strong>Dieser Bereich hatte einen Fehler.</strong>
      <p className="zj-leise">Der Rest von Solaris läuft weiter. {String(this.state.fehler?.message || '').slice(0, 200)}</p>
      <button type="button" className="zj-knopf zj-klein" onClick={() => this.setState({ fehler: null })}>Nochmal versuchen</button>
    </div>
  }
}
