# Login theme review record (ADR-0003-C31)

The `eko-crm` login theme (`identity/themes/eko-crm/`) overrides parts of its parent, the
`keycloak.v2` login theme shipped in the official Keycloak image. The parent changes with Keycloak
releases without notice, so every change of the base image version in `identity/Dockerfile`
(patch releases included) and every change to the theme is reviewed before deployment
(ADR-0003 addendum of 2026-11-12, *Upgrade review duty*). Each review appends one entry below;
the newest entry is the last one. The static check
`backend/tests/static/test_eko201_k07_theme.py` compares the latest entry's Keycloak version with
the base image version and its two listings with the templates and message keys present in the
theme.

Each entry names the Keycloak version it was reviewed against, lists every overridden template
and every overridden message key, and records the outcome of comparing each one with the parent's
version in that image.

## 2026-11-12 — reviewed against Keycloak 26.8.1

- Overridden templates: none.
- Overridden message keys: `loginTitleHtml`, `loginAccountTitle`, `loginTotpTitle`,
  `code-clipboard-label`, `code-copy-label`, `code-copy-success`, `code-copy-failure`.
- Parent compared: `theme/keycloak.v2/login` and `theme/base/login` in
  `lib/lib/main/org.keycloak.keycloak-themes-26.8.1.jar` of `quay.io/keycloak/keycloak:26.8.1`.
- Outcome: no template is overridden, so no parent template drift applies. The parent's
  `template.ftl` renders `loginTitleHtml` through `kcSanitize(...)` before output, so the
  overridden value stays sanitized; the other keys are plain message text. `loginTitle` keeps the
  parent's Polish text with the realm display name. `loginTotpTitle` replaces the parent's Polish
  text, which kept the English words "Mobile Authenticator". The four `code-*` keys have no Polish
  text in the parent (English fallback) and are used by the parent's `field.ftl`/`code.ftl` copy
  controls. The stylesheet `css/eko-crm.css` is added after the parent's `css/styles.css` and only
  sets colours, the page background and the header text.

## 2026-11-13 — reviewed against Keycloak 26.8.1

- Overridden templates: none.
- Overridden message keys: `loginTitleHtml`, `loginAccountTitle`, `loginTotpTitle`,
  `loginTotpStep3`, `code-clipboard-label`, `code-copy-label`, `code-copy-success`,
  `code-copy-failure`.
- Parent compared: `theme/keycloak.v2/login` and `theme/base/login` in
  `lib/lib/main/org.keycloak.keycloak-themes-26.8.1.jar` of `quay.io/keycloak/keycloak:26.8.1`.
- Change: `loginTotpStep3` added (human decision F-4, Issue #21, 2026-11-13). The parent's
  Polish text tells the user to click "Prześlij", but the parent's `login-config-totp.ftl` labels
  the enrolment button with `doSubmit` ("Zatwierdź"); the override names that button and keeps
  the rest of the parent's wording. It is plain message text rendered with the parent's
  escaping. The other keys, the stylesheet and the outcome of the 2026-11-12 entry are unchanged.

## 2026-12-17 — reviewed against Keycloak 26.8.1

- Overridden templates: none.
- Overridden message keys: `loginTitleHtml`, `loginAccountTitle`, `loginTotpTitle`,
  `loginTotpStep3`, `code-clipboard-label`, `code-copy-label`, `code-copy-success`,
  `code-copy-failure`, `doLogIn`.
- Generated stylesheet text: `eko`, `crm`, `Dobre relacje rosną z każdą rozmową.`,
  `Zaloguj się na swoje konto w Eko CRM.`
- Parent hooks: `.login-pf`, `[data-page-id="login-login"]`, `.pf-v5-c-login`,
  `.pf-v5-c-login__container`, `#kc-header`, `#kc-header-wrapper`, `.pf-v5-c-login__main`,
  `.pf-v5-c-login__main-header`, `#kc-page-title`, `.pf-v5-c-login__main-body`,
  `.pf-v5-c-login__main-footer`, `.pf-v5-c-form__label`, `.pf-v5-c-form__label-text`,
  `.pf-v5-c-form-control`, `#username`, `#password`, `.pf-v5-c-input-group`,
  `.pf-v5-c-input-group__item`, `.pf-m-fill`, `.pf-v5-c-button`, `.pf-m-control`,
  `.pf-m-primary`, `.pf-v5-c-alert`, `.pf-v5-c-form`, `.kc-qr-code`
- Parent compared: `theme/keycloak.v2/login` and `theme/base/login` in
  `lib/lib/main/org.keycloak.keycloak-themes-26.8.1.jar`, and PatternFly v5 in
  `org.keycloak.keycloak-themes-vendor-26.8.1.jar`
  (`theme/keycloak/common/resources/vendor/patternfly-v5/patternfly.min.css`), of
  `quay.io/keycloak/keycloak:26.8.1` (jar SHA-256
  `d4407dd30a32f911b2755ac626bd5b76dd50b4b2e06b4d975a49c16bbdeab5cb` for the themes jar).
- Change (EKO-2-03, Issue #401, gate 1 2026-12-17): the P2 sign-in look, built from messages,
  the stylesheet and PNG images only (ADR-0003 addendum draft of 2026-12-17, Q-A1 A). No
  template is overridden.
- Message keys: `loginAccountTitle` now reads "Witaj ponownie"; the parent renders it only
  in `login.ftl` (and `login-username.ftl`, which the realm's flow does not use), as the
  `header` section, so only the sign-in page carries it. `doLogIn` = "Zaloguj się" (Q-A3 A):
  confirmed shared, the parent's `buttons.ftl` `loginButton` labels `#kc-login` with it on
  `login.ftl` and `login-otp.ftl`, and `login-otp.ftl` also renders it as the OTP page's
  heading, so that heading and button read "Zaloguj się" too. Both are plain message text
  under the parent's escaping. The other keys are unchanged from the 2026-11-13 entry.
- Generated text (addendum bullet 2): the wordmark `eko`/`crm` on `#kc-header-wrapper`'s
  `::before`/`::after` with empty alternative text (decoration beside the hidden name); the
  claim on `#kc-header::after`, every page, hidden at 760 px and below; the lead on
  `.pf-v5-c-login__main-header::after` scoped to `body[data-page-id="login-login"]`. None sits
  on the heading, a label, a field, a button, a link or a message area.
- Hidden header text (addendum bullet 3, G-8 A): `#kc-header-wrapper` keeps `loginTitleHtml`
  ("Eko_CRM", through `kcSanitize`) in the markup and the accessibility tree, visually hidden
  by a zero font size, never `display: none` or `visibility: hidden`.
- Parent structure confirmed in 26.8.1: `template.ftl` renders `<html class="login-pf">`
  (`kcHtmlClass`), `<body ... data-page-id="login-${pageId}">`,
  `.pf-v5-c-login` > `.pf-v5-c-login__container` > `header#kc-header` with
  `div#kc-header-wrapper` and `main.pf-v5-c-login__main` with
  `.pf-v5-c-login__main-header` (holding `h1#kc-page-title`), `.pf-v5-c-login__main-body`
  and `.pf-v5-c-login__main-footer`; `field.ftl` renders `#username`, `#password`,
  `.pf-v5-c-form-control`, `.pf-v5-c-input-group` with `.pf-v5-c-input-group__item`
  (`pf-m-fill`) and the reveal button `.pf-v5-c-button.pf-m-control`
  (`#password-show-password`), labels `.pf-v5-c-form__label`/`.pf-v5-c-form__label-text`;
  `buttons.ftl` `.pf-v5-c-button.pf-m-primary`; `template.ftl` messages `.pf-v5-c-alert`.
  `template.ftl` still emits inline scripts (import map, dark-mode switch, the reveal
  control's `passwordVisibility.js`, session polling, the once-link guard) and `login.ftl` and
  `login-otp.ftl` put `onsubmit="login.disabled = true; return true;"` on the form, so a
  C29-passing template copy would drop that behaviour (the Architect's Q-A1 B finding holds).
  The error page uses the base `error.ftl` with the heading `errorTitle` ("Przykro nam...").
- Dark scheme (G-6/Q-A5 A): the parent turns PatternFly dark with `.pf-v5-theme-dark` on
  `<html>` (`:where()` rules, zero specificity); the stylesheet sets every global value of
  that dark block back to PatternFly's light definition on `:root:root` and sets
  `color-scheme: light`. PatternFly's component dark blocks
  (`:where(.pf-v5-theme-dark) .pf-v5-c-alert`, `.pf-v5-c-button`, `.pf-v5-c-form-control`,
  `.pf-v5-c-input-group`, `.pf-v5-c-form`, `.pf-v5-c-login`) also redefine component values
  (the warning alert's title colour and every inline alert background); for each of them the
  stylesheet restores PatternFly's light definition one class more specific
  (`.pf-v5-c-login <component>`, `.login-pf .pf-v5-c-login`), and keeps the QR code's light
  frame that keycloak.v2's `styles.css` drops under `prefers-color-scheme: dark`
  (`.kc-qr-code img`). No dark-mode hook is named. The component dark blocks not reset
  (helper-text and clipboard-copy success colours, page, table and other components) do not
  render on the realm's pages as walked.
- In-field controls: every field whose input group holds a control item (the reveal button
  on `#password`, `#password-new`, `#password-confirm`; the restart button beside
  `#kc-attempted-username`) reserves the control's width on `.pf-v5-c-form-control`, so the
  typed text and PatternFly's status icon stay clear of the control (selector
  `.pf-v5-c-input-group:has(> .pf-v5-c-input-group__item:not(.pf-m-fill))`).
- Images: rendered by `uv run --project backend python scripts/render-login-images.py`
  (the repository-authenticated Chromium of `backend/tests/support/chromium.py`, device
  scale 2, transparent background, only the IHDR, IDAT and IEND chunks kept). Sources are
  read from `docs/prototype/P2/` at commit 1a91098 and hashed as Git stores them (LF):
  - `img/landscape.png` (1100 x 730), SHA-256
    `d8887b2d8fbba9f7d35c18533d08d9c5ccfe153188448a4727618e9f69adbac8`, from
    `assets/login-fields.svg`, SHA-256
    `1c8fd9c8c0a4bd0f48ca41b0502829ac56430beaabc2d4e38d4ffbccdf254c35`;
  - `img/mark.png` (96 x 96), SHA-256
    `d9758570c52a997738f0514610a0b6b4acc98ffe00ebc66fd077d0268f5199f0`, from
    `assets/mark.svg`, SHA-256
    `f7bc48b3cb4bef2775b24c1b5b8e1b7be3e4a8500c869a62debbded6607275c0`;
  - `img/icon-mail.png`, `img/icon-lock.png` (48 x 48, colour #64716a) and
    `img/icon-arrow.png` (48 x 48, white), SHA-256
    `9af272266c5c303c682fe2fb1dc30f66163bac6591f1cd4a5ca1988584b29a58`,
    `7d38d7dd462953c41c3cd07d88fb38c4e07bf35b8402901c4f7eb73b3bb684d3` and
    `dcf7dba263299cf4ab287839bdcfdf5df90197239a8e161db64dbc91d1203109`, from the `mail`,
    `lock` and `arrow` paths of `src/components.js`, SHA-256
    `24e5a2c69c07291e5f307a1287e7923f60c81c3cb55c0eaec5afa9290831dc47`.
  Regenerating on another operating system may produce different bytes; a changed source
  hash is the signal to re-render and re-review.
- Outcome: no template is overridden, so no parent template drift applies; each listed hook
  is rendered by 26.8.1 (confirmed above in the parent templates and, at runtime, by
  `backend/tests/runtime/test_eko203_sign_in_look.py`). A base-image change re-checks the
  hook listing as an overridden template is re-checked.

## 2026-12-19 — reviewed against Keycloak 26.8.1

- Overridden templates: none.
- Overridden message keys: `loginTitleHtml`, `loginAccountTitle`, `loginTotpTitle`,
  `loginTotpStep3`, `code-clipboard-label`, `code-copy-label`, `code-copy-success`,
  `code-copy-failure`, `doLogIn`.
- Generated stylesheet text: `eko`, `crm`, `Dobre relacje rosną z każdą rozmową.`,
  `Zaloguj się na swoje konto w Eko CRM.`
- Parent hooks: `.login-pf`, `[data-page-id="login-login"]`, `.pf-v5-c-login`,
  `.pf-v5-c-login__container`, `#kc-header`, `#kc-header-wrapper`, `.pf-v5-c-login__main`,
  `.pf-v5-c-login__main-header`, `#kc-page-title`, `.pf-v5-c-login__main-body`,
  `.pf-v5-c-login__main-footer`, `.pf-v5-c-form__label`, `.pf-v5-c-form__label-text`,
  `.pf-v5-c-form-control`, `#username`, `#password`, `.pf-v5-c-input-group`,
  `.pf-v5-c-input-group__item`, `.pf-m-fill`, `.pf-v5-c-button`, `.pf-m-control`,
  `.pf-m-primary`, `.pf-v5-c-alert`, `.pf-v5-c-form`, `.kc-qr-code`
- Parent compared: unchanged from the 2026-12-17 entry, `quay.io/keycloak/keycloak:26.8.1`
  (themes jar SHA-256 `d4407dd30a32f911b2755ac626bd5b76dd50b4b2e06b4d975a49c16bbdeab5cb`); the
  base image is not changed by this review.
- Change (EKO-2-04, Issue #403, gate 1 2026-12-19): four component dark-scheme resets leave
  `login/resources/css/eko-crm.css`, as decided at gate 2 of EKO-2-03 on 2026-12-19. QA's
  mutations N01c–N01f of EKO-2-03 removed each one and every walk still passed: the theme's own
  P2 rules paint the properties they restored directly, with more specificity. No template,
  message key, image or other rule changes; the comment above the remaining resets names only
  those (G-1 A). The hook set is unchanged: `.login-pf`, `.pf-v5-c-button`,
  `.pf-v5-c-form-control` and `.pf-v5-c-input-group` are still named by retained rules.
- Dark scheme (G-6/Q-A5 A, after EKO-2-04): the parent turns PatternFly dark with
  `.pf-v5-theme-dark` on `<html>`; the stylesheet still sets every global value of that dark
  block back to PatternFly's light definition on `:root:root` and sets `color-scheme: light`.
  Retained component resets: `.pf-v5-c-login .pf-v5-c-alert`, `.pf-v5-c-login .pf-v5-c-form`,
  `.pf-v5-c-login .kc-qr-code img`. Removed component resets: `.pf-v5-c-login .pf-v5-c-button`,
  `.pf-v5-c-login .pf-v5-c-form-control`, `.pf-v5-c-login .pf-v5-c-input-group`,
  `.login-pf .pf-v5-c-login`. On the states the EKO-2-03 walk reaches, the button, field,
  input-group and page-column values those blocks restored are painted by the P2 rules. In
  states the walk does not reach (disabled and read-only fields, tertiary, warning and danger
  buttons, disabled input-group items, hover, focus and active), PatternFly's dark component
  values can now apply under a dark scheme; none of them renders on the realm's pages as
  walked. No dark-mode hook is named.
- Outcome: no template is overridden, so no parent template drift applies; each listed hook
  is rendered by 26.8.1 (`backend/tests/runtime/test_eko203_sign_in_look.py`).
