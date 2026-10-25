// English texts, the source catalog, one file per area in en/. A text with values is a
// function of named params, so each language can put them where its grammar wants.
import { app } from './en/app'
import { chat } from './en/chat'
import { common } from './en/common'
import { panels } from './en/panels'
import { rules } from './en/rules'
import { settings } from './en/settings'
import { tools } from './en/tools'

export const en = {
  ...app,
  ...chat,
  ...common,
  ...panels,
  ...rules,
  ...settings,
  ...tools,
}

export type Catalog = typeof en
