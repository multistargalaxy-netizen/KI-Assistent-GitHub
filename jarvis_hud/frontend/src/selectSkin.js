// Ersetzt die Windows-Auswahlliste aller <select>-Felder durch ein Menü im JARVIS-Design.
// Das Menü bleibt immer innerhalb des App-Fensters. Funktioniert für alle vorhandenen und
// künftigen Auswahlfelder, ohne dass die einzelnen Komponenten geändert werden müssen.

let menu = null
let owner = null
let active = -1

function close() {
  if (!menu) return
  menu.remove()
  menu = null
  owner?.removeAttribute('data-skin-open')
  owner = null
  active = -1
}

function choose(select, value) {
  if (select.value !== value) {
    const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set
    setter.call(select, value)
    select.dispatchEvent(new Event('input', { bubbles: true }))
    select.dispatchEvent(new Event('change', { bubbles: true }))
  }
  close()
  select.focus({ preventScroll: true })
}

function highlight(index) {
  const items = [...menu.querySelectorAll('[role=option]')]
  if (!items.length) return
  active = (index + items.length) % items.length
  items.forEach((item, position) => item.toggleAttribute('data-active', position === active))
  items[active].scrollIntoView({ block: 'nearest' })
}

function open(select) {
  close()
  owner = select
  select.setAttribute('data-skin-open', '')
  menu = document.createElement('div')
  menu.className = 'jarvis-select-menu'
  menu.setAttribute('role', 'listbox')
  const options = [...select.options]
  options.forEach((option, index) => {
    const item = document.createElement('div')
    item.setAttribute('role', 'option')
    item.textContent = option.textContent
    item.dataset.value = option.value
    if (option.disabled) item.setAttribute('aria-disabled', 'true')
    if (option.selected) {
      item.setAttribute('aria-selected', 'true')
      active = index
    }
    item.addEventListener('mousedown', event => event.preventDefault())
    item.addEventListener('click', () => { if (!option.disabled) choose(select, option.value) })
    item.addEventListener('mousemove', () => highlight(index))
    menu.append(item)
  })
  document.body.append(menu)
  const rect = select.getBoundingClientRect()
  const margin = 8
  const below = innerHeight - rect.bottom - margin
  const above = rect.top - margin
  const wanted = Math.min(menu.scrollHeight, 340)
  const downward = below >= Math.min(wanted, 160) || below >= above
  const height = Math.max(60, Math.min(wanted, downward ? below : above))
  const width = Math.max(rect.width, Math.min(menu.scrollWidth + 4, innerWidth - 2 * margin))
  menu.style.maxHeight = height + 'px'
  menu.style.minWidth = rect.width + 'px'
  menu.style.left = Math.min(Math.max(margin, rect.left), innerWidth - width - margin) + 'px'
  menu.style.top = (downward ? rect.bottom + 2 : rect.top - height - 2) + 'px'
  if (active >= 0) highlight(active)
}

function isSkinned(target) {
  return target instanceof HTMLSelectElement && !target.multiple && !target.disabled && target.size <= 1
}

export function installSelectSkin() {
  if (window.__jarvisSelectSkin) return
  window.__jarvisSelectSkin = true
  document.addEventListener('mousedown', event => {
    const target = event.target
    if (menu && !menu.contains(target) && target !== owner) close()
    if (!isSkinned(target)) return
    event.preventDefault()
    target.focus({ preventScroll: true })
    if (owner === target) close()
    else open(target)
  }, true)
  document.addEventListener('keydown', event => {
    const target = event.target
    if (menu && owner) {
      const items = [...menu.querySelectorAll('[role=option]')]
      if (event.key === 'Escape' || event.key === 'Tab') { close(); if (event.key === 'Escape') event.preventDefault(); return }
      if (event.key === 'ArrowDown') { event.preventDefault(); highlight(active + 1); return }
      if (event.key === 'ArrowUp') { event.preventDefault(); highlight(active - 1); return }
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        const item = items[active]
        if (item && !item.hasAttribute('aria-disabled')) choose(owner, item.dataset.value)
        return
      }
      return
    }
    if (isSkinned(target) && (event.key === ' ' || event.key === 'Enter' || (event.altKey && event.key === 'ArrowDown') || event.key === 'F4')) {
      event.preventDefault()
      open(target)
    }
  }, true)
  addEventListener('resize', close)
  addEventListener('blur', close)
  document.addEventListener('scroll', event => { if (menu && !menu.contains(event.target)) close() }, true)
}
