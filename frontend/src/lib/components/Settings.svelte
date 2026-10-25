<script lang="ts">
  import type { Measurement } from '../net/protocol'
  import { store } from '../state/game.svelte'
  import { ui } from '../state/ui.svelte'
  import ColorSwatches from './ColorSwatches.svelte'
  import { i18n, LOCALES, t, type Locale } from '../i18n/index.svelte'

  let { onLeave }: { onLeave: () => void } = $props()

  const me = $derived(store.me)

  const MEASUREMENTS = $derived<{ value: Measurement; label: string; cell: string }[]>([
    { value: 'metric', label: t('settings.metric'), cell: t('settings.cellMetric') },
    { value: 'imperial', label: t('settings.imperial'), cell: t('settings.cellImperial') },
  ])

  function setLocale(locale: Locale): void {
    i18n.locale = locale
    store.updateSettings({ locale })
  }
</script>

{#if me}
  <form class="settings" onsubmit={(e) => e.preventDefault()}>
    <h4>{t('settings.profile')}</h4>
    <label class="field">
      <span>{t('settings.name')}</span>
      <input
        value={me.name}
        maxlength="60"
        onchange={(e) => {
          const name = e.currentTarget.value.trim()
          if (name) store.updateProfile({ name })
          else e.currentTarget.value = me.name
        }}
      />
    </label>
    <div class="field">
      <span>{t('settings.color')}</span>
      <ColorSwatches value={me.color} onchange={(color) => store.updateProfile({ color })} />
    </div>
    <div class="field">
      <span>{t('settings.language')}</span>
      <div class="segmented">
        {#each LOCALES as l (l.value)}
          <button type="button" lang={l.value} class:active={i18n.locale === l.value} onclick={() => setLocale(l.value)}>{l.label}</button>
        {/each}
      </div>
    </div>

    <h4>{t('settings.map')}</h4>
    <div class="field">
      <span>{t('settings.wheel')}</span>
      <div class="segmented">
        <button type="button" class:active={store.settings.wheel === 'zoom'} onclick={() => store.updateSettings({ wheel: 'zoom' })}>
          {t('settings.wheelZoom')}
        </button>
        <button type="button" class:active={store.settings.wheel === 'pan'} onclick={() => store.updateSettings({ wheel: 'pan' })}>
          {t('settings.wheelPan')}
        </button>
      </div>
    </div>
    {#if store.settings.wheel === 'pan'}
      <p class="hint muted">{t('settings.wheelPanHint')}</p>
    {/if}

    <h4>{t('settings.chat')}</h4>
    <label class="check">
      <input
        type="checkbox"
        checked={store.settings.chat_timestamps}
        onchange={(e) => store.updateSettings({ chat_timestamps: e.currentTarget.checked })}
      />
      {t('settings.timestamps')}
    </label>

    <h4>{t('settings.combat')}</h4>
    <label class="check">
      <input
        type="checkbox"
        checked={store.settings.turn_autoselect}
        onchange={(e) => store.updateSettings({ turn_autoselect: e.currentTarget.checked })}
      />
      {t('settings.turnAutoselect')}
    </label>
    <label class="check">
      <input
        type="checkbox"
        checked={!!store.settings.turn_chime}
        onchange={(e) => store.updateSettings({ turn_chime: e.currentTarget.checked })}
      />
      {t('settings.turnChime')}
    </label>

    {#if store.isGm}
      <h4>{t('settings.game')}</h4>
      <div class="field">
        <span>{t('settings.units')}</span>
        <div class="segmented">
          {#each MEASUREMENTS as m (m.value)}
            <button
              type="button"
              class:active={store.measurement === m.value}
              title={m.cell}
              onclick={() => store.send({ type: 'game.settings', measurement: m.value })}
            >
              {m.label}
            </button>
          {/each}
        </div>
      </div>
      <p class="hint muted">
        {t('settings.unitsHint', { cell: MEASUREMENTS.find((m) => m.value === store.measurement)?.cell ?? '' })}
      </p>
    {/if}

    <div class="about">
      <button type="button" class="btn small" onclick={() => (ui.shortcutsOpen = true)}>⌨ {t('settings.shortcuts')}</button>
      <button type="button" class="btn small" onclick={() => (ui.creditsOpen = true)}>{t('settings.credits')}</button>
      <span class="version muted">Frolls v{__APP_VERSION__}</span>
    </div>
    <button type="button" class="btn danger leave"
      onclick={async () => (await ui.confirm(t('settings.leaveConfirm', { name: store.me?.name ?? '' }), { ok: t('settings.leaveOk'), danger: true })) && onLeave()}
      >{t('settings.leave')}</button>
  </form>
{/if}

<style>
  .about {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }
  .version {
    align-self: center;
    margin-left: auto;
    font-size: 0.8rem;
  }
  .leave {
    margin-top: 12px;
  }
</style>
