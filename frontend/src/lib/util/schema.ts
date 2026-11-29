/** Reading the JSON schemas pydantic writes (backend models of spells, effects, features,
 * items) to build the rules editor's forms. */
import type { JsonSchema } from '../net/protocol'

/** What a schema node is, once `$ref` and `X | None` are resolved. */
export type Shape =
  | { kind: 'enum'; values: (string | number | boolean | null)[]; labels: string[] }
  | { kind: 'bool' }
  | { kind: 'number'; integer: boolean; min?: number; max?: number }
  | { kind: 'text'; long: boolean; max?: number }
  | { kind: 'list'; items: JsonSchema }
  | { kind: 'map'; keys: (string | number)[] | null; keyLabels: string[]; value: JsonSchema }
  | { kind: 'object'; schema: JsonSchema }
  | { kind: 'json' }

export function resolve(node: JsonSchema, root: JsonSchema): JsonSchema {
  let n = node
  for (let i = 0; i < 10 && n.$ref; i++) {
    const name = n.$ref.split('/').pop() ?? ''
    n = { ...root.$defs?.[name], ...withoutRef(n) }
  }
  return n
}

function withoutRef(n: JsonSchema): JsonSchema {
  const { $ref: _ref, ...rest } = n
  void _ref
  return rest
}

/** The node without its `null` option, and whether it had one (an optional field). */
export function unwrap(node: JsonSchema, root: JsonSchema): { node: JsonSchema; nullable: boolean } {
  const n = resolve(node, root)
  if (!n.anyOf) return { node: n, nullable: false }
  const options = n.anyOf.filter((o) => o.type !== 'null')
  const nullable = options.length < n.anyOf.length
  if (options.length === 1) {
    const { anyOf: _a, ...rest } = n
    void _a
    return { node: { ...resolve(options[0], root), ...rest, ...pick(options[0]) }, nullable }
  }
  // Several literal options (Cost | "passive"): one list of values.
  const resolved = options.map((o) => resolve(o, root))
  const values = resolved.flatMap((o) => o.enum ?? (o.const !== undefined ? [o.const] : [undefined]))
  const labels = resolved.flatMap((o) => o['x-labels'] ?? (o.enum ?? [o.const]).map(String))
  if (values.every((v) => v !== undefined))
    return { node: { ...n, anyOf: undefined, enum: values as JsonSchema['enum'], 'x-labels': labels }, nullable }
  return { node: n, nullable }
}

function pick(o: JsonSchema): JsonSchema {
  // Numbers' bounds live on the option, not on the anyOf.
  const out: JsonSchema = {}
  for (const k of ['minimum', 'maximum', 'maxLength', 'maxItems'] as const) if (o[k] !== undefined) out[k] = o[k]
  return out
}

export function shapeOf(n: JsonSchema, root: JsonSchema): Shape {
  if (n.enum) return { kind: 'enum', values: n.enum, labels: n['x-labels'] ?? n.enum.map(String) }
  if (n.const !== undefined) return { kind: 'enum', values: [n.const], labels: n['x-labels'] ?? [String(n.const)] }
  const type = Array.isArray(n.type) ? n.type.find((t) => t !== 'null') : n.type
  if (type === 'boolean') return { kind: 'bool' }
  if (type === 'integer' || type === 'number') return { kind: 'number', integer: type === 'integer', min: n.minimum, max: n.maximum }
  if (type === 'string') return { kind: 'text', long: (n.maxLength ?? 0) > 200, max: n.maxLength }
  if (type === 'array' && n.items) return { kind: 'list', items: n.items }
  if (type === 'object' && n.properties) return { kind: 'object', schema: n }
  if (type === 'object' && n.additionalProperties && typeof n.additionalProperties === 'object') {
    const names = n.propertyNames ? resolve(n.propertyNames, root) : null
    const keys = (names?.enum as (string | number)[] | undefined) ?? null
    return { kind: 'map', keys, keyLabels: names?.['x-labels'] ?? (keys ?? []).map(String), value: n.additionalProperties }
  }
  return { kind: 'json' }
}

/** A new value for a node: its default, else the first allowed value. */
export function defaultOf(node: JsonSchema, root: JsonSchema): unknown {
  const { node: n, nullable } = unwrap(node, root)
  if (n.default !== undefined) return JSON.parse(JSON.stringify(n.default)) // the schema may be reactive (a proxy)
  if (nullable) return null
  const shape = shapeOf(n, root)
  switch (shape.kind) {
    case 'enum':
      return shape.values[0]
    case 'bool':
      return false
    case 'number':
      return shape.min !== undefined && shape.min > 0 ? shape.min : 0
    case 'text':
      return ''
    case 'list':
      return []
    case 'map':
      return {}
    case 'object':
      return objectDefault(shape.schema, root)
    default:
      return null
  }
}

/** A filled object: every field with its default (for "+ Add" on optional objects). */
export function objectDefault(schema: JsonSchema, root: JsonSchema): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const [k, field] of Object.entries(schema.properties ?? {})) out[k] = defaultOf(field, root)
  return out
}

/** A field's label: the server's (in the reader's language), else from its name. */
export function labelOf(name: string, field: JsonSchema): string {
  return field.title ?? humanize(name)
}

/** "half_on_save" -> "Half on save". */
export function humanize(name: string): string {
  const s = name.replace(/_/g, ' ')
  return s.charAt(0).toUpperCase() + s.slice(1)
}

/** True for a node shown inline (one line), false for a block (object, list of objects…). */
export function isInline(node: JsonSchema, root: JsonSchema): boolean {
  const s = shapeOf(unwrap(node, root).node, root)
  if (s.kind === 'list') {
    const items = shapeOf(unwrap(s.items, root).node, root)
    return items.kind === 'enum' || items.kind === 'text' || items.kind === 'number'
  }
  return s.kind !== 'object' && s.kind !== 'map' && s.kind !== 'json'
}
