# EKO-2-03 — The P2 sign-in look of the login theme: messages, CSS and PNG only; wording carried by the stylesheet; the Eko_CRM name behind the P2 wordmark; the parent page structure under review — ADR-0003 addendum draft — 2026-12-17

**Status:** Draft — pending approval
<!-- Only a human changes this status. The "Addendum text" section below is appended to ADR-0003
as a dated addendum (date = human acceptance) in this task's gate-3 documentation PR. This file is
never itself appended to or edited inside an accepted text.
Numbering, as of 2026-12-17 on the EKO-2-03 worktree: the last control appended to ADR-0003 is
ADR-0003-C57 (addendum of 2026-12-15, EKO-5-04). No draft in this directory uses ADR-0003-C58 or
higher. The new control is ADR-0003-C58. If another addendum takes this number first, it is
renumbered by the order of appending and the substance is unchanged.
Bullet 3 of "What it changes" applies only if the human chooses Q-A4 A (G-8) of the EKO-2-03
impact map; under Q-A4 B it is struck before appending, and nothing else changes. -->

## Context

EKO-2-03 (Issue #401) asks that Keycloak's login pages look like the P2 sign-in screen
(`docs/prototype/P2/`, commit 1a91098): a two-panel card with a dark-green artwork panel carrying
the leaf mark, the "ekocrm" wordmark and the claim, and a form column with "Witaj ponownie" and a
lead. The Story's clarifications C-1..C-5 were all answered A by the Product Owner on 2026-12-17.

What the accepted decisions already settle:

- ADR-0003 addendum of 2026-11-12, *What the theme may contain*: one `login` theme holding only
  `theme.properties`, `*.ftl`, one Polish message file, CSS and PNG; "no … JavaScript file, …
  inline `<script>` element, HTML event-handler attribute, SVG, font file or other executable or
  active content". ADR-0003-C29 enforces it on the repository copy and the image copy.
- The same addendum: "A message key is overridden in preference to a template. A template is
  overridden only when the required Polish wording, the Eko_CRM name or the branding cannot be
  achieved through messages and CSS alone."
- The same addendum, *Upgrade review duty*: "Compare each overridden template and each overridden
  message key with the parent's version in the new image", recorded in `identity/theme-review.md`
  (ADR-0003-C31).
- ADR-0003 addendum of 2026-11-02, *Keycloak pages (G-4 A)*: "Login, password-reset,
  required-action, lockout/error and MFA pages use **Polish wording**, the **Eko_CRM** name and
  restrained Eko_CRM branding. Default English replacements and pages that omit the application
  name do not meet the policy." ADR-0003-C27: automated captures "find Polish wording and the
  Eko_CRM name …; a human reviews … restrained visual branding".

What they do not settle:

1. **The branding level.** G-4 A chose "restrained" branding against "default English wording and
   styling". The P2 sign-in screen (artwork panel, mark, wordmark, claim) is more than restrained.
   Delivering it under the 2026-11-02 text without a record would let the registry drift from the
   artifact.
2. **Wording in the stylesheet.** `keycloak.v2`'s sign-in page has no element a message key can
   fill with the claim, the lead or the wordmark (the rendered page,
   `docs/evidence/EKO-2-01/pages/login.html`, has only the header `#kc-header-wrapper`, filled by
   `loginTitleHtml`, which C-5 A keeps, and the heading `#kc-page-title`). Without a template, that
   text can only be CSS generated content. The addendum names "messages and CSS" together as the
   preferred means, but it does not say whether CSS may carry wording, and C31's listing covers
   only templates and message keys, so such wording would escape the review record.
3. **A template override is not a way out under C29.** The rendered pages show the parent's
   `template.ftl` emitting inline `<script>` elements (the dark-mode switch, session polling, the
   once-link guard, the import map) and `login.ftl` emitting `onsubmit="login.disabled = true;
   return true;"` on the form (`docs/evidence/EKO-2-01/pages/login.html` lines 13-78 and 102). An
   override of either that keeps the parent's behaviour fails ADR-0003-C29. One that passes C29
   drops that behaviour, including the script that loads the password reveal control. So the
   frame has to be built from messages, CSS and PNG, or C29 needs a deviation. This addendum takes
   the first path and does not change C29.
4. **The Eko_CRM name.** C-5 A puts the P2 mark and wordmark on the panel. The parent's header text
   "Eko_CRM" (`loginTitleHtml`) is not part of P2. Whether a page whose visible brand is the
   wordmark still "names the application" is not settled.
5. **Drift moves from templates into the page structure.** With no template overridden, the layout
   depends on the parent's element ids, classes and `data-page-id` values. The review duty as
   written compares only templates and message keys, so a Keycloak release that renames a class
   would pass the review and break the layout.

## Addendum text

### <date of acceptance> — The P2 sign-in look of the login theme; wording carried by the stylesheet; the Eko_CRM name behind the P2 wordmark; the parent page structure under review

**Status:** Draft — pending approval (gate 1 of EKO-2-03, Issue #401).

**What it changes.** From this date:

1. **Branding level.** On the application realm's login pages, the "restrained Eko_CRM branding"
   of the addendum of 2026-11-02 (G-4 A) and the "restrained visual branding" a human reviews under
   ADR-0003-C27 mean **the P2 sign-in look**: `docs/prototype/P2/` at commit 1a91098, without the
   prototype's demo-only parts and within EKO-2-03's Out of scope. The human review under C27 judges
   the pages against that look. Polish wording, the Eko_CRM name, and every boundary of the
   addendum of 2026-11-12 are unchanged. In particular the theme still holds only
   `theme.properties`, templates, one Polish message file, CSS and PNG, adds no script, SVG or font
   file, and loads nothing from another origin.
2. **Wording carried by the stylesheet.** CSS generated content (`content:`) is part of "messages
   and CSS". It may carry fixed text that no message key renders in the place the look needs. It
   never carries:
   - a page heading, a form label, a field value, a button label or a link text;
   - Keycloak's information, warning or error messages;
   - text that varies by flow state, account or request.

   Text a message key can render in the needed place goes into the message file. Generated text
   never substitutes for an element's own text, so the heading and every control's accessible name
   stay the text in the markup. Each non-empty string the stylesheets generate is listed verbatim
   in the latest entry of the review record, beside the overridden templates and message keys.
3. **The Eko_CRM name behind the P2 wordmark.** The stylesheet may replace the visible header text
   with the P2 leaf mark and wordmark. On every page the application name is then present in two
   places, and C27's automated capture reads both:
   - the document title (`loginTitle` with the realm display name "Eko_CRM");
   - the header's text "Eko_CRM" (`loginTitleHtml`), which stays in the markup and in the
     accessibility tree (visually hidden, never `display: none` or `visibility: hidden`).

   The realm display name and `loginTitleHtml` are unchanged.
4. **The parent's page structure is reviewed.** The upgrade review duty also covers the parent's
   page structure that the theme's stylesheets depend on. The latest review entry lists every
   element id, class and `data-page-id` value of the parent's pages that a selector of the theme's
   stylesheets names (the hooks). It records that each hook is still rendered by the reviewed
   version. A base-image change, or a theme change that adds a hook, is reviewed against that list
   as an overridden template is.

Every other rule and control of this decision is unchanged, including ADR-0003-C29, C30 and C31,
the OTP-secret rules of the addendum of 2026-11-12, and the account, admin, e-mail and master-realm
themes. No template is overridden by this addendum.

**New control.**

| Control | Acceptance criterion |
|---|---|
| ADR-0003-C58 | A static check reads the theme's stylesheets and the latest entry of the review record. Every non-empty string value of a CSS `content` property occurs verbatim in that entry's listing of stylesheet text, and the listing holds no other string. No rule generating a non-empty string selects `#kc-page-title`, a `label`, `input`, `button` or `a` element, or Keycloak's message area. Against the running custom image, each hook the entry lists is present in the pages rendered for sign-in, OTP code, OTP enrolment, update password and the error page. Each one-violation fixture fails naming its item: an unlisted generated string, a listed string the stylesheets do not generate, a generated string on `#kc-page-title`, and a listed hook absent from the rendered pages. The unmodified theme passes. |

**Options considered.**

| Option | Cost | Closes off |
|---|---|---|
| **A. Messages, CSS generated content and PNG on the parent's pages; wording limits; hooks reviewed** (recommended) | Claim, lead and wordmark live in the stylesheet, not in the message file. Generated text cannot be selected or copied, and assistive technology may announce it differently from markup text. The layout depends on the parent's DOM, so a hook listing joins the review record. | Wording in templates; the P2 OTP step's own heading, back link and e-mail lead (EKO-2-03 Out of scope). |
| B. Override `template.ftl` and/or `login.ftl`, dropping the parent's inline scripts and event attribute to pass C29 | Every patch release brings template drift. The dark-mode switch, session polling, the once-link guard and the double-submit guard are lost, and so is the script that loads the reveal control, contrary to G-4 A of EKO-2-03. | Keycloak's own page behaviour on the overridden pages. |
| C. Override those templates keeping the parent's scripts: a deviation from ADR-0003-C29 (`adr-deviation`) | It reopens the "no inline script, no event attribute" boundary that keeps the theme passive. Every patch release then needs a review of scripts as server-side code. | The mechanical C29 guarantee that the theme carries no active content. |
| D. Restrained branding as today (EKO-2-01) | None. | The P2 look the human asked for on 2026-12-17. |

**Why.** The human asked on 2026-12-17 for the P2 sign-in look on Keycloak's pages. Option A
reaches it without touching the passive-content boundary of C29: no template, no script, no SVG,
no font. It makes the two costs of building on the parent's DOM visible instead of silent. Wording
outside the message file is bounded and listed. Structural drift gets a recorded review, and C58
makes both checkable. Options B and C trade the parent's behaviour or the C29 boundary for markup
control the look does not need. Bullet 3 keeps the application name where the existing C27 check
already reads it, so C-5 A (the realm display name and `loginTitleHtml` unchanged) holds.

**Options requiring a human choice.**

- **A — Accept this addendum** (with bullet 3 if G-8 is answered A). EKO-2-03 builds the frame from
  messages, CSS and PNG under the limits above and adds the review-record listings that C58 checks.
- **B — Reject it.** The P2 look cannot be built within the accepted text: the claim, lead and
  wordmark have no carrier, and "restrained" still governs. EKO-2-03 returns to the human, either
  with the look reduced to colours, the artwork and the mark (no generated text) or with option C
  as a declared deviation.
