// English texts, the source catalog, one file per area in en/. A text with values is a
// function of named params, so each language can put them where its grammar wants.
import { app } from './en/app'
import { chat } from './en/chat'
import { collections } from './en/collections'
import { common } from './en/common'
import { compendium } from './en/compendium'
import { dialogs } from './en/dialogs'
import { editor } from './en/editor'
import { effects } from './en/effects'
import { gm } from './en/gm'
import { inventory } from './en/inventory'
import { journal } from './en/journal'
import { lobby } from './en/lobby'
import { map } from './en/map'
import { panels } from './en/panels'
import { play } from './en/play'
import { rules } from './en/rules'
import { settings } from './en/settings'
import { sheet } from './en/sheet'
import { sheet_edit } from './en/sheet-edit'
import { sidebar } from './en/sidebar'
import { store } from './en/store'
import { token } from './en/token'
import { tools } from './en/tools'
import { wizard } from './en/wizard'

export const en = {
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

export type Catalog = typeof en
