// Synthetic walkthrough only. This module never persists or sends form values.
(function (root, factory) {
  const login = factory();
  if (typeof module === 'object' && module.exports) module.exports = login;
  else root.EkoLogin = login;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  const demo = { email: 'alex@eko.example', password: 'ZielonePole!', code: '246810' };
  function createDemoLogin() {
    let step = 'login';
    return {
      get step() { return step; },
      route(next) { return step === 'ready' ? next || 'today' : 'login'; },
      reset() { step = 'login'; },
      identify(email, password) {
        const match = email.trim().toLowerCase() === demo.email && password === demo.password;
        step = match ? 'code' : 'login';
        return match;
      },
      verify(code) {
        if (step !== 'code' || code !== demo.code) return false;
        step = 'ready';
        return true;
      }
    };
  }

  function screen(step, ui) {
    const { icon } = ui;
    const back = '<button type="button" class="text-link login-back" data-action="login-back">' + icon('arrow') + 'Wróć do logowania</button>';
    const fields = `
      <h1>Witaj ponownie</h1>
      <p class="login-lead">Zaloguj się na swoje konto w Eko CRM.</p>
      <form id="login-form" autocomplete="off" novalidate>
        <div class="field">
          <label for="login-email">Adres e-mail</label>
          <div class="login-input">${icon('mail')}
            <input id="login-email" type="email" inputmode="email" required maxlength="160" spellcheck="false"
              value="${demo.email}" placeholder="imie@firma.pl" autocomplete="off" aria-describedby="login-error">
          </div>
        </div>
        <div class="field">
          <div class="row between"><label for="login-password">Hasło</label>
            <button type="button" class="text-link" data-action="login-help">Nie pamiętam hasła</button>
          </div>
          <div class="login-input">${icon('lock')}
            <input id="login-password" type="password" maxlength="128" required value="${demo.password}"
              placeholder="Wpisz hasło" autocomplete="off" aria-describedby="login-error">
            ${ui.iconButton('Pokaż hasło', 'login-reveal', '', 'eye')}
          </div>
        </div>
        <div class="form-error" id="login-error" role="alert"></div>
        <button class="button button-primary login-submit" type="submit">Zaloguj się ${icon('arrow')}</button>
      </form>
      <div class="login-hint">${icon('info')}<div><strong>Konto demonstracyjne</strong>
        <p>Dane są już wpisane. Nie używaj prawdziwego hasła.</p>
        <button class="text-link" type="button" data-action="login-fill">Przywróć dane demo</button>
      </div></div>`;
    const code = `
      ${back}
      <h1>Potwierdź logowanie</h1>
      <p class="login-lead">Wpisz sześciocyfrowy kod z aplikacji uwierzytelniającej dla konta ${demo.email}.</p>
      <form id="code-form" autocomplete="off" novalidate>
        <label class="field" for="login-code">Kod weryfikacyjny
          <input id="login-code" type="text" inputmode="numeric" maxlength="6" placeholder="000000"
            required aria-describedby="login-error code-help">
        </label>
        <div class="form-error" id="login-error" role="alert"></div>
        <button class="button button-primary login-submit" type="submit">Potwierdź ${icon('arrow')}</button>
      </form>
      <div class="login-hint" id="code-help">${icon('info')}<div><strong>Kod demonstracyjny</strong>
        <p>W tej wersji nie potrzebujesz aplikacji.</p>
        <button class="text-link" type="button" data-action="login-code">Wstaw kod ${demo.code}</button>
      </div></div>`;
    const help = `
      ${back}
      <h1>Nie pamiętasz hasła?</h1>
      <p class="login-lead">Na koncie firmowym link do zmiany hasła otrzymasz e-mailem. W demo możesz wrócić do logowania z uzupełnionymi danymi.</p>
      <button type="button" class="button button-primary login-submit" data-action="login-back">Przywróć dane demo</button>`;
    return `<main class="login" id="main" tabindex="-1">
      <div class="login-landscape">
        <div class="brand"><img src="assets/mark.svg" alt=""><strong>eko<span>crm</span></strong></div>
        <p>Dobre relacje rosną<br>z każdą rozmową.</p>
      </div>
      <div class="login-area">
        <span class="demo-pill">Prototyp P2</span>
        <section class="login-content">${step === 'help' ? help : step === 'code' ? code : fields}</section>
      </div>
    </main>`;
  }
  return { createDemoLogin, demo, screen };
});
