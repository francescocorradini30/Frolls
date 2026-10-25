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

/** A dialog is open: map and global shortcuts stay quiet. */
export function dialogOpen(): boolean {
  return !!document.querySelector('[role="dialog"]')
}

/** For global shortcuts: the key belongs to a field or to an open dialog. */
export function keyIsBusy(e: KeyboardEvent): boolean {
  return isTyping(e) || dialogOpen()
}
