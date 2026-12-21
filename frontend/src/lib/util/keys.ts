// Shared keyboard checks for the window-level key listeners, so they agree.

/** The key goes to a field (input, textarea, select, editable text). */
export function isTyping(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null
  if (!t) return false
  return t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable
}

/** Enter or Space pressed on a button or link: the browser clicks it, nobody else should act. */
export function isActivation(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null
  return (e.key === 'Enter' || e.key === ' ') && !!t?.closest('button, a[href], [role="button"]')
}

/** A modal dialog is open, or the focus is in a floating window (the character sheet):
 * map and global shortcuts stay quiet. */
export function dialogOpen(): boolean {
  if (document.querySelector('[role="dialog"]:not([aria-modal="false"])')) return true
  return !!document.activeElement?.closest('[role="dialog"]')
}

/** For global shortcuts: the key belongs to a field or to an open dialog. */
export function keyIsBusy(e: KeyboardEvent): boolean {
  return isTyping(e) || dialogOpen()
}
