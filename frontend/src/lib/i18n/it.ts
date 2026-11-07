// Italian texts, one file per area in it/: same keys and params as en/.
import type { Catalog } from './en'
import { app } from './it/app'
import { chat } from './it/chat'
import { collections } from './it/collections'
import { common } from './it/common'
import { compendium } from './it/compendium'
import { dialogs } from './it/dialogs'
import { editor } from './it/editor'
import { effects } from './it/effects'
import { gm } from './it/gm'
import { inventory } from './it/inventory'
import { journal } from './it/journal'
import { lobby } from './it/lobby'
import { map } from './it/map'
import { panels } from './it/panels'
import { play } from './it/play'
import { rules } from './it/rules'
import { settings } from './it/settings'
import { sheet } from './it/sheet'
import { sheet_edit } from './it/sheet-edit'
import { sidebar } from './it/sidebar'
import { store } from './it/store'
import { token } from './it/token'
import { tools } from './it/tools'
import { wizard } from './it/wizard'

export const it: Catalog = {
  ...app,
  ...chat,
  ...collections,
  ...common,
  ...compendium,
  ...dialogs,
  ...editor,
  ...effects,
  ...gm,
  ...inventory,
  ...journal,
  ...lobby,
  ...map,
  ...panels,
  ...play,
  ...rules,
  ...settings,
  ...sheet,
  ...sheet_edit,
  ...sidebar,
  ...store,
  ...token,
  ...tools,
  ...wizard,
}
