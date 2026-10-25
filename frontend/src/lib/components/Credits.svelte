<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // Credits and licences: the SRD 5.2 attribution the CC-BY-4.0 licence requires.
  import { ui } from '../state/ui.svelte'
  import Dialog from './ui/Dialog.svelte'

  const LIBRARIES = [
    ['Svelte', 'MIT'], ['PixiJS', 'MIT'], ['Vite', 'MIT'], ['TypeScript', 'Apache-2.0'],
    ['FastAPI', 'MIT'], ['Starlette', 'BSD-3-Clause'], ['Pydantic', 'MIT'], ['SQLAlchemy', 'MIT'],
    ['Alembic', 'MIT'], ['asyncpg', 'Apache-2.0'], ['Pillow', 'MIT-CMU'], ['Uvicorn', 'BSD-3-Clause'],
    ['PostgreSQL', 'PostgreSQL License'],
  ]
</script>

<Dialog title={t('credits.title')} size="md" onClose={() => (ui.creditsOpen = false)}>
  <p class="brand">Frolls <span class="muted">v{__APP_VERSION__}</span></p>
  <h4>System Reference Document 5.2</h4>
  <p data-testid="srd-attribution">
    This work includes material from the System Reference Document 5.2 ("SRD 5.2") by Wizards of the Coast LLC,
    available at <a href="https://www.dndbeyond.com/srd" target="_blank" rel="noreferrer">https://www.dndbeyond.com/srd</a>.
    The SRD 5.2 is licensed under the Creative Commons Attribution 4.0 International License, available at
    <a href="https://creativecommons.org/licenses/by/4.0/legalcode" target="_blank" rel="noreferrer">https://creativecommons.org/licenses/by/4.0/legalcode</a>.
  </p>
  <p class="muted">
    {t('credits.open5e')} <a href="https://open5e.com" target="_blank" rel="noreferrer">Open5e</a>.
  </p>
  <p class="muted">
    {t('credits.independent')}
  </p>
  <h4>{t('credits.software')}</h4>
  <ul>
    {#each LIBRARIES as [name, licence] (name)}<li>{name} <span class="muted">· {licence}</span></li>{/each}
  </ul>
</Dialog>

<style>
  .brand {
    margin: 0;
    font-weight: 700;
  }
  h4 {
    margin: 6px 0 0;
    font-size: 0.8rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--accent-2);
  }
  p {
    margin: 0;
    line-height: 1.5;
    font-size: 0.88rem;
  }
  a {
    color: var(--accent-3);
    word-break: break-all;
  }
  .muted {
    color: var(--text-muted);
  }
  ul {
    margin: 0;
    padding-left: 18px;
    columns: 2;
    font-size: 0.85rem;
  }
</style>
