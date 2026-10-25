// Italian texts, one file per area in it/: same keys and params as en/.
import type { Catalog } from './en'
import { app } from './it/app'
import { chat } from './it/chat'
import { common } from './it/common'
import { panels } from './it/panels'
import { rules } from './it/rules'
import { settings } from './it/settings'
import { tools } from './it/tools'

export const it: Catalog = {
  ...app,
  ...chat,
  ...common,
  ...panels,
  ...rules,
  ...settings,
  ...tools,
}
