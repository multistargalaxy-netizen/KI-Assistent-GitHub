// Erklärungen zu allen Zugängen: wofür, wie man sie bekommt, wo man sie einträgt.
// Alles ist freiwillig – Solaris läuft ohne Zugänge vollständig lokal.

export const oeffnen = (url, titel) => window.pywebview?.api?.open_browser
  ? window.pywebview.api.open_browser(url, titel)
  : window.open(url, '_blank', 'noopener')

export const gehZu = section => dispatchEvent(new CustomEvent('solaris:navigate', { detail: { tab: 'studio', section } }))

export const GRUPPEN = [
  { id: 'ki', name: 'KI-Anbieter (online)', text: 'Nicht nötig – Solaris denkt standardmäßig lokal mit Ollama auf deinem PC. Ein Online-Anbieter kann schneller oder klüger sein; deine Fragen gehen dann aber an diesen Anbieter. Auswählen unter System › KI-Anbieter.' },
  { id: 'bilder', name: 'Bilder erzeugen', text: 'Nur nötig, wenn Solaris Bilder malen soll (Kreativ › Bilder).' },
  { id: 'nachrichten', name: 'Nachrichten', text: 'Damit Solaris dir Nachrichten schicken oder auf dem Handy erreichbar sein kann.' },
  { id: 'wissen', name: 'Kalender & Wissen', text: 'Termine aus deinem Online-Kalender und genaue Rechen- und Faktenantworten.' },
  { id: 'code', name: 'Programmieren & Updates', text: 'GitHub für Updates von Solaris (nur solange das Repository privat ist) und für eigene Code-Projekte.' },
  { id: 'konten', name: 'Online-Konten', text: 'Google, X, Facebook, Bitbucket, TwelveLabs – mit „Testen“-Knopf und Google-Anmeldung.', seite: 'dienste', seiteName: 'Verbindungen › Online-Dienste' },
  { id: 'zuhause', name: 'Smart Home', text: 'Lampen und Steckdosen – mit Geräte-Suche und Koppeln.', seite: 'smarthome', seiteName: 'Zuhause & Automatik › Smart Home › Einrichten' },
]

export const ZUGAENGE = {
  GEMINI_API_KEY: { gruppe: 'ki', name: 'Google Gemini', wozu: 'Kostenloser Online-Anbieter von Google (mit Tageslimit).',
    schritte: ['Mit deinem Google-Konto bei Google AI Studio anmelden', '„Get API key“ bzw. „API-Schlüssel erstellen“ wählen', 'Schlüssel kopieren und hier einfügen'],
    link: 'https://aistudio.google.com/app/apikey' },
  GROQ_API_KEY: { gruppe: 'ki', name: 'Groq', wozu: 'Sehr schneller Online-Anbieter mit kostenloser Stufe.',
    schritte: ['Bei console.groq.com ein Konto anlegen', 'Links „API Keys“ › „Create API Key“', 'Schlüssel kopieren und hier einfügen'],
    link: 'https://console.groq.com/keys' },
  OPENROUTER_API_KEY: { gruppe: 'ki', name: 'OpenRouter', wozu: 'Ein Zugang für viele Modelle, darunter kostenlose.',
    schritte: ['Bei openrouter.ai anmelden', '„Keys“ › „Create Key“', 'Schlüssel kopieren und hier einfügen'],
    link: 'https://openrouter.ai/keys' },
  OPENAI_API_KEY: { gruppe: 'bilder', name: 'OpenAI', wozu: 'Bilder mit DALL·E – und ChatGPT-Modelle als Gehirn. Kostenpflichtig nach Verbrauch.',
    schritte: ['Bei platform.openai.com anmelden und Guthaben hinterlegen', '„API keys“ › „Create new secret key“', 'Schlüssel kopieren und hier einfügen'],
    link: 'https://platform.openai.com/api-keys' },
  OPENAI_CHAT_MODEL: { gruppe: 'ki', name: 'OpenAI – Modellname', wozu: 'Nur wenn OpenAI das Gehirn sein soll: welches Modell, z. B. gpt-4.1-mini. Braucht den OpenAI-Schlüssel (unter „Bilder erzeugen“).',
    schritte: ['Modellnamen eintragen, z. B. gpt-4.1-mini'], klar: true },
  ANTHROPIC_API_KEY: { gruppe: 'ki', name: 'Claude (Anthropic)', wozu: 'Claude als Gehirn. Kostenpflichtig nach Verbrauch.',
    schritte: ['Bei console.anthropic.com anmelden und Guthaben hinterlegen', '„API Keys“ › „Create Key“', 'Schlüssel kopieren und hier einfügen'],
    link: 'https://console.anthropic.com/settings/keys' },
  ANTHROPIC_CHAT_MODEL: { gruppe: 'ki', name: 'Claude – Modellname', wozu: 'Welches Claude-Modell genutzt wird, z. B. claude-sonnet-4-5.',
    schritte: ['Modellnamen eintragen'], klar: true },
  SD_WEBUI_URL: { gruppe: 'bilder', name: 'Stable Diffusion (lokal)', wozu: 'Bilder kostenlos auf deinem eigenen PC erzeugen – braucht ein installiertes Stable Diffusion WebUI.',
    schritte: ['Stable Diffusion WebUI mit der Option --api starten', 'Adresse eintragen, meist http://127.0.0.1:7860'], klar: true },
  TELEGRAM_BOT_TOKEN: { gruppe: 'nachrichten', name: 'Telegram-Bot', wozu: 'Solaris über Telegram vom Handy aus erreichen und Nachrichten bekommen.',
    schritte: ['In Telegram den Kontakt @BotFather öffnen', '/newbot schreiben und einen Namen vergeben', 'Den Token, den BotFather schickt, hier einfügen'],
    link: 'https://t.me/BotFather' },
  SLACK_WEBHOOK_URL: { gruppe: 'nachrichten', name: 'Slack', wozu: 'Nachrichten von Solaris in einen Slack-Kanal schicken.',
    schritte: ['Auf api.slack.com/apps eine App erstellen', '„Incoming Webhooks“ einschalten und einem Kanal hinzufügen', 'Die Webhook-Adresse hier einfügen'],
    link: 'https://api.slack.com/apps' },
  CALENDAR_ICS_URLS: { gruppe: 'wissen', name: 'Online-Kalender', wozu: 'Solaris kennt deine Termine (nur lesen).',
    schritte: ['Google Kalender öffnen › Zahnrad › Einstellungen', 'Links deinen Kalender wählen', '„Privatadresse im iCal-Format“ kopieren und hier einfügen (mehrere mit Leerzeichen trennen)'],
    link: 'https://calendar.google.com/calendar/r/settings', klar: true },
  WOLFRAM_APP_ID: { gruppe: 'wissen', name: 'Wolfram Alpha', wozu: 'Genaue Antworten auf Rechen-, Einheiten- und Faktenfragen.',
    schritte: ['Bei developer.wolframalpha.com anmelden', '„Get an AppID“ – Typ „Full Results API“', 'Die AppID hier einfügen'],
    link: 'https://developer.wolframalpha.com/access' },
  GITHUB_TOKEN: { gruppe: 'code', name: 'GitHub', wozu: 'Updates von Solaris, solange das Repository privat ist – außerdem eigene Repositorys und Issues.',
    schritte: ['github.com › Profilbild › Settings › Developer settings', 'Personal access tokens › Fine-grained tokens › „Generate new token“', 'Repository auswählen, Rechte „Contents: Read-only“, Token kopieren und hier einfügen'],
    link: 'https://github.com/settings/personal-access-tokens' },
}

// Zugänge, die eine eigene Einrichtungsseite haben
const KONTEN = /^(GOOGLE_|X_|FACEBOOK_|BITBUCKET_|TWELVELABS_)/
const ZUHAUSE = /^(HA_|HUE_|DIRIGERA_|FRITZ_|GOVEE_|TAPO_|TUYA_)/
export function gruppeVon(key) {
  if (ZUGAENGE[key]) return ZUGAENGE[key].gruppe
  if (KONTEN.test(key)) return 'konten'
  if (ZUHAUSE.test(key)) return 'zuhause'
  return 'weitere'
}

// Links zu den Online-Diensten (Seite Verbindungen › Online-Dienste)
export const DIENST_LINKS = {
  google: 'https://console.cloud.google.com/apis/credentials',
  x: 'https://developer.x.com/en/portal/dashboard',
  facebook: 'https://developers.facebook.com/apps',
  bitbucket: 'https://bitbucket.org/account/settings/',
  tuya: 'https://iot.tuya.com',
  twelvelabs: 'https://playground.twelvelabs.io',
}
