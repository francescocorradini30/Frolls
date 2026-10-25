<script lang="ts">
  // The privacy notice (GDPR art. 13): what Frolls stores, why, for how long, who processes it, your rights.
</script>

<div class="backdrop">
  <article class="card">
    <h1 class="text-gradient">Privacy</h1>
    <p class="muted">How Frolls handles your data. Short, because Frolls keeps little.</p>

    <h2>What we store</h2>
    <ul>
      <li><b>Account:</b> the name, email and avatar your sign-in provider (Discord or Google) shares, and which provider you used.</li>
      <li><b>Sessions:</b> a sign-in cookie (<code>frolls_session</code>). Only a hash of it is stored on the server. No tracking or advertising cookies.</li>
      <li><b>Your games:</b> your players, characters, macros, chat messages, uploaded images and what you do at the table (kept so it can be undone and reviewed by the GM).</li>
    </ul>

    <h2>Why</h2>
    <p>To run the games you create or join (the contract between you and Frolls). Nothing is sold, profiled or used for ads.</p>

    <h2>How long</h2>
    <ul>
      <li>Sessions expire after 30 days.</li>
      <li>Everything else stays until you delete it, the game's owner deletes the game, or you delete your account.</li>
      <li>Backups are kept for at most 5 weeks, then rotated out.</li>
    </ul>

    <h2>Who processes it</h2>
    <ul>
      <li>The hosting provider that runs the Frolls server and stores its database and uploads.</li>
      <li>Discord or Google, only for signing you in.</li>
    </ul>

    <h2>Your rights</h2>
    <ul>
      <li><b>Access and portability:</b> "Export my data" in the lobby downloads everything stored about you as JSON.</li>
      <li><b>Erasure:</b> "Delete account" in the lobby deletes your account and sign-ins and the games you own. In other people's games your player stays, renamed "Former player", so their games still work.</li>
      <li><b>Correction:</b> change your name and color at any time in the table's settings.</li>
      <li>You can complain to your data protection authority (in Italy, the Garante per la protezione dei dati personali).</li>
    </ul>

    <a class="btn primary" href="/">Back to Frolls</a>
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
