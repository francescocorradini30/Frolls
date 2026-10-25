<script lang="ts">
  import { t } from '../i18n/index.svelte'
  // The privacy notice (GDPR art. 13): what Frolls stores, why, for how long, who processes it, your rights.
</script>

<div class="backdrop">
  <article class="card">
    <h1 class="text-gradient">{t('lobby.privacy')}</h1>
    <p class="muted">{t('privacy.intro')}</p>

    <h2>{t('privacy.what')}</h2>
    <ul>
      <li><b>{t('privacy.accountLabel')}</b> {t('privacy.account')}</li>
      <li><b>{t('privacy.sessionsLabel')}</b> {t('privacy.sessions')}</li>
      <li><b>{t('privacy.gamesLabel')}</b> {t('privacy.games')}</li>
    </ul>

    <h2>{t('privacy.why')}</h2>
    <p>{t('privacy.whyText')}</p>

    <h2>{t('privacy.howLong')}</h2>
    <ul>
      <li>{t('privacy.sessionsExpire')}</li>
      <li>{t('privacy.rest')}</li>
      <li>{t('privacy.backups')}</li>
    </ul>

    <h2>{t('privacy.who')}</h2>
    <ul>
      <li>{t('privacy.hosting')}</li>
      <li>{t('privacy.providers')}</li>
    </ul>

    <h2>{t('privacy.rights')}</h2>
    <ul>
      <li><b>{t('privacy.accessLabel')}</b> {t('privacy.access')}</li>
      <li><b>{t('privacy.erasureLabel')}</b> {t('privacy.erasure')}</li>
      <li><b>{t('privacy.correctionLabel')}</b> {t('privacy.correction')}</li>
      <li>{t('privacy.complain')}</li>
    </ul>

    <a class="btn primary" href="/">{t('privacy.back')}</a>
  </article>
</div>

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    overflow: auto;
    padding: 16px;
    background: var(--halftone) 0 0 / 6px 6px, var(--glow), var(--bg);
  }
  .card {
    width: min(680px, 100%);
    margin: 24px auto;
    padding: 28px;
    background: var(--gradient-surface);
    border: 1px solid var(--border);
    border-radius: 18px;
    box-shadow: var(--shadow);
    line-height: 1.5;
  }
  h1 {
    margin: 0 0 4px;
    width: fit-content;
  }
  h2 {
    font-size: 1rem;
    margin: 20px 0 6px;
  }
  ul {
    margin: 0;
    padding-left: 20px;
  }
  .btn {
    display: inline-block;
    margin-top: 20px;
    text-decoration: none;
  }
</style>
