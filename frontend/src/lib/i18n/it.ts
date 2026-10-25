// Italian texts, one file per area in it/: same keys and params as en/.
import type { Catalog } from './en'
import { app } from './it/app'
import { chat } from './it/chat'
import { collections } from './it/collections'
import { common } from './it/common'
import { dialogs } from './it/dialogs'
import { effects } from './it/effects'
import { gm } from './it/gm'
import { journal } from './it/journal'
import { lobby } from './it/lobby'
import { map } from './it/map'
import { panels } from './it/panels'
import { rules } from './it/rules'
import { settings } from './it/settings'
import { sidebar } from './it/sidebar'
import { token } from './it/token'
import { tools } from './it/tools'

export const it: Catalog = {
  ...app,
  ...chat,
  ...collections,
  ...common,
  ...dialogs,
  ...effects,
  ...gm,
  ...journal,
  ...lobby,
  ...map,
  ...panels,
  ...rules,
  ...settings,
  ...sidebar,
  ...token,
  ...tools,
}
