# EKO-2-03 — dated runtime evidence: the P2 sign-in look of the login pages

Issue #401. Local runs only; nothing here claims production behaviour. Every account, address and
value shown is invented (ADR-0005): the accounts are `eko203-pages`, `eko203-locked` and
`eko203-required` under `example.org`.

## Image

- Tag: `localhost/eko-crm/keycloak:26.8.1-eko112`, built the composition's own way
  (`docker compose build keycloak`, through `build_keycloak`) from `identity/Dockerfile` on base
  `quay.io/keycloak/keycloak:26.8.1@sha256:3f3c5f8e03c614774b4bd9173b88391fefa4153bfc010d8012d59ad825377332`.
- Local image ID (config digest) of the theme-bearing image the runs below used:
  `sha256:e5f1345598b77a27f2d3cfb9e926a36839431984efb432add2ffc8bb6f171682`
  (created 2026-12-17T19:32:47Z). A locally built image has no registry digest; the ID changes
  with every theme byte and is not reproducible across machines (artifacts are downloaded at
  build time).
- Working tree: branch `EKO-2-03-login-theme` at base commit `378cbe2` plus the uncommitted
  EKO-2-03 change set (theme CSS, PNG images, message file); the image's theme copy equals the
  repository byte for byte (`test_k07_c29_image_copy_equals_the_repository_byte_for_byte_and_passes`,
  run R1).

## Realm setting shown (G-5 A)

The screenshots show the application realm with `resetPasswordAllowed` **false**, as in
`identity/eko-realm.json`. The development composition's bootstrap sets it to true; the test
switches it to false for the walk and restores the previous value afterwards. With it true,
Keycloak shows its own "Nie pamiętasz hasła?" link under the password field, which the theme
leaves alone (`test_k05_reset_link_follows_the_realm_setting`).

## Screenshots (K-07)

Written by `backend/tests/runtime/test_eko203_sign_in_look.py` with
`EKO203_EVIDENCE_DIR` set to this directory, at 1280×900 and 390×844, light scheme, `pl-PL`.
Compare beside `docs/prototype/P2/screenshots/login.jpg` and `login-mobile.jpg`; the EKO-2-01
rendering (green-header card, no panel) is what "not matching" looks like. Fonts fall back to
the host's when Segoe UI or Bahnschrift is missing (G-3 A); these were taken on Windows 11.

| File | Page state |
|---|---|
| `login-1280.png`, `login-390.png` | Sign-in (`login.ftl`): "Witaj ponownie", the lead, the claim at 1280 |
| `mfa-enrolment-1280.png`, `mfa-enrolment-390.png` | OTP enrolment (required action); the QR code is covered by a solid mask |
| `required-password-1280.png`, `required-password-390.png` | Update password (required action, temporary password) |
| `mfa-code-1280.png`, `mfa-code-390.png` | OTP code page: heading and button "Zaloguj się" (Q-A3 A), no back link, no lead |
| `error-1280.png`, `error-390.png` | Keycloak's error page ("Przykro nam..."), reached by an authorization request with an unregistered `redirect_uri` |

SHA-256 of the committed images:

| File | SHA-256 |
|---|---|
| `error-1280.png` | `552022c3e701152cdcd9d17776eae1f4216a726a99d9d31f81b7be609701053a` |
| `error-390.png` | `73d035f50a8e7a1a65a8eb5e542c27d5f7cac29ecdc943d143d865dd1ae803ad` |
| `login-1280.png` | `fce9b234c25b9f60276f2d7b1310c581a088dc4c7623c885bac959ef3c57d3ff` |
| `login-390.png` | `8fa28d2a37454a3f5a941ce278d62af38231364b874b0889c459f5883bdfcadf` |
| `mfa-code-1280.png` | `c25c21d06ddf82cf1bd7c91e46671690d2e2391ec6093f7c5c66495fbe23da19` |
| `mfa-code-390.png` | `b488610926e6c3f675a96f840dbea873781fa095d568b1feff0473344d527024` |
| `mfa-enrolment-1280.png` | `d84d5028cc021d5adc166e298e875e0d669b6b75b8cc13b98316be6fe7f0452c` |
| `mfa-enrolment-390.png` | `fae769d076f4837298cbdd6df0198e8c8d3b26749140f3bc0bd2d993a2d2cd01` |
| `required-password-1280.png` | `1b2caa684bf5bef315c50f16b06fa859088721fbbf16b66bd7637e3f8c73d70b` |
| `required-password-390.png` | `be3c2e15b740a9a6ce6ec50d2cf982da115ea03127d2306294918a07992f427b` |

Masking (K-06): the capture refuses to write any page on which the QR code, the manual-entry
secret or an embedded image is visible and not covered by a non-empty mask, and stops when a
mask matches no element. `backend/tests/static/test_eko203_k06_evidence_images.py` finds no QR
finder-pattern triple in any image here; the unmasked contrast, written only to a temporary
directory, holds one.

## Runs

| # | Date (UTC) | Command or scenario | Observed |
|---|---|---|---|
| R1 | 2026-12-17 | `cd backend && EKO203_EVIDENCE_DIR=<this directory> uv run pytest -m runtime tests/runtime/test_eko203_sign_in_look.py tests/runtime/test_eko201_k07_theme_image.py tests/runtime/test_eko201_qa_theme_image.py tests/runtime/test_eko201_k07_pages.py tests/runtime/test_eko201_keycloak_login.py` | 27 passed, 1 failed in 19 min: `test_k02_a_fixture_image_without_one_png_fails_naming_it` — the fixture server's readiness probe used `/realms/eko/account`, which in 26.8.1 serves the account SPA shell, not the login form (a probe defect, not a theme finding); fixed to open the login page through the realm's `account-console` client. The ten screenshots above were written by this run. |
| R2 | 2026-12-17 | `cd backend && uv run pytest -m runtime "tests/runtime/test_eko203_sign_in_look.py::test_k02_a_fixture_image_without_one_png_fails_naming_it" tests/runtime/test_eko201_k07_c36_startup.py` | 3 passed in 21 min: the fixture image without `img/mark.png` is named; ADR-0004-C36 on the new theme-bearing image — fresh bootstrap and restart verify before either listener opens, and without the provider JAR both listeners stay closed. |

Not run here: the release-mode (`EKO_CHECKED_IMAGES`) variants and the CI runtime job.
