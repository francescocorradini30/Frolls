/** HTTP API: the session cookie (Discord, Google) or, in development, the tab's own token. */

import { i18n } from '../i18n/index.svelte'

// Development sign-in keeps its token per tab, so each tab can be a different user.
const TOKEN = 'frolls.token'

export interface User {
  id: string
  name: string
  email: string | null
  avatar_url: string | null
}

export interface GameEntry {
  id: number
  name: string
  owner: boolean
  is_gm: boolean
  player: string | null
  players: number
  invite_code: string | null
  open?: boolean
  archived?: boolean
}

export function devToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN)
  } catch {
    return null
  }
}

export function setDevToken(token: string | null): void {
  try {
    if (token) sessionStorage.setItem(TOKEN, token)
    else sessionStorage.removeItem(TOKEN)
  } catch {
    // Private mode: the sign-in lasts until the page is reloaded.
  }
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = { 'Accept-Language': i18n.locale }
  const token = devToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (init.body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(path, {
    method: init.method ?? 'GET',
    headers,
    credentials: 'same-origin',
    body: init.body === undefined ? undefined : JSON.stringify(init.body),
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') detail = data.detail
    } catch {
      // not JSON
    }
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}

/** The signed-in user, or null. */
export async function currentUser(): Promise<User | null> {
  try {
    return await api<User>('/api/me')
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return null
    throw e
  }
}

export async function signOut(): Promise<void> {
  await api('/api/auth/logout', { method: 'POST' })
  setDevToken(null)
}

/** Where the app is: the lobby, a game, an invite or the privacy notice. */
export type Route =
  | { kind: 'lobby' }
  | { kind: 'game'; id: number }
  | { kind: 'join'; code: string }
  | { kind: 'privacy' }

export function parseRoute(path: string): Route {
  const game = /^\/game\/(\d+)\/?$/.exec(path)
  if (game) return { kind: 'game', id: Number(game[1]) }
  const join = /^\/join\/([\w-]+)\/?$/.exec(path)
  if (join) return { kind: 'join', code: join[1] }
  if (/^\/privacy\/?$/.test(path)) return { kind: 'privacy' }
  return { kind: 'lobby' }
}

/** The open test table: anyone can sit down with a name of their choice (development). */
export const OPEN_GAME_ID = 1
