# EKO-2-04 — dated runtime evidence: the login theme without four dark-scheme resets

Issue #403. Local runs only, on one Windows 11 host; nothing here claims production behaviour or
another host's rendering. Every account and value shown is invented (ADR-0005): the screenshots
use EKO-2-03's accounts `eko203-pages`, `eko203-locked` and `eko203-required` under
`example.org`, so the states render as in `docs/evidence/EKO-2-03/`, which this task does not
rewrite (ADR-0004, gate-1 answer G-3 / C-3 A).

## Images

All built the composition's own way (`docker compose build keycloak`, through `build_keycloak`,
tag `localhost/eko-crm/keycloak:26.8.1-eko112`) from `identity/Dockerfile` on base
`quay.io/keycloak/keycloak:26.8.1@sha256:3f3c5f8e03c614774b4bd9173b88391fefa4153bfc010d8012d59ad825377332`,
on the same host. A locally built image has no registry digest; its ID is not reproducible across
machines. The "base" stylesheet is the one on `main` at `7892459` (SHA-256 of the checked-out
CRLF file `f9047424e2e7ff087d988ae9ac51d826ee6f9f332e30d88c7eaa4a181a7cd783`), put back in the
working tree only for the base build; the head stylesheet (this change, SHA-256 of the
checked-out file `402546a2749240e5cfbc42cd019bc925bf9614d06eadc829ab4ffbbd1f17b53b`) was restored
before the head run.

| Run | Image | Local image ID (config digest), read after the run | Created (UTC) |
|---|---|---|---|
| R1 | Base | `sha256:61e0ada450f07b87e649ecaecc939a0d3540a964d902aff5a814434739b417eb` | 2026-12-19T16:25:20Z |
| R2 | Rebuilt (head) | `sha256:494ca75823a6f2be0954fe423ce4dd258247f54c292d7ffed65577eab1f190fa` | 2026-12-19T16:51:56Z |
| R3 | Base | `sha256:86eccf4ebd7f6149f1e2bb27d936f10909c65d14bbde875f7651548f527ab4f9` | 2026-12-19T16:25:20Z |
| R4 | Rebuilt (head) | `sha256:32e5013e4bace7651c588d46c2b7fac538cf02ed20ed6b996a8044ce57dfb07b` | 2026-12-19T16:51:56Z |
| R5 | Base | `sha256:ac8e1130f6f123c790febe50c3a21029744e55ee79fbfabe3db09760c69de7bd` | 2026-12-19T16:25:20Z |
| R6 | Rebuilt (head), as started by the composition (walk and captures) | `sha256:77eae5b8ec61783559e61eec6f84151bf72c7bf2c114bc3c9655922c46a0f40c`, read after the session's build | 2026-12-19T16:51:56Z |
| R6 | Rebuilt (head), as rebuilt by the EKO-2-01 image tests' own `built_image` fixture (byte-equality check) | `sha256:5d8185b84b8be49738ba83db8ad6eced577f8d3407ac94a87183406666254dba`, read after the run | 2026-12-19T16:51:56Z |

Every rebuild came from the build cache (same creation time as the first build of that tree) under
a new ID: a head run builds twice, once for the composition and once in the EKO-2-01 image tests'
fixture, so an ID read after a head run is the second build's. Every rebuilt head image differs
from EKO-2-03's `sha256:0a7c1234405c01b0297137d3f81363ef87b45b0980229fa1d213d4839f9982a2`, and in
R2, R4 and R6 the image's theme copy equals the repository byte for byte
(`test_k07_c29_image_copy_equals_the_repository_byte_for_byte_and_passes`).

## Capture method (R3 and later; tolerance from R5)

- Each state (sign-in, OTP enrolment, update password, OTP code, error; 1280 and 390 px; the
  EKO-2-03 masks) is captured on one page and flow state in this order: a warm-up capture at
  both widths, discarded without comparison (F-1, gate-1 answer C-8); light; dark (the parent's
  script switches `<html>` to `pf-v5-theme-dark`); light again (diagnostic). Base and head runs
  do it alike (`backend/tests/runtime/test_eko204_k03_k04_captures.py`).
- Tolerance (F-3, gate-1 answer C-10, from R5): two pixels are equal when no channel differs by
  more than 1 (`TOLERANCE = 1` in `backend/tests/support/eko204_pixels.py`); a difference of 2 or
  more in any channel of any pixel is a difference.
- K-03 compares light with dark of the same run, unmasked beyond the EKO-2-03 masks.
- K-04 compares base light with head light; this same-host comparison is the only one a test
  judges. The base light captures are also compared with the committed EKO-2-03 images, for the
  record only (C-11): those committed 1280 images were first captures (F-1), so that comparison
  cannot pass and no test asserts it. In both, the enrolment page's authenticator-app list
  `#kc-totp-supported-apps` is masked (F-2, C-9, C-12) by its element's rectangle, measured in
  each run and written to `app-list.json`;
  the run stops if the element is missing or empty. Rectangles (page pixels, right and bottom
  exclusive), identical in R3, R4, R5 and R6: `mfa-enrolment-1280` x 788–1135, y 466–554;
  `mfa-enrolment-390` x 56–366, y 454–543. The element is the list's block, so the rectangle
  spans the form column's width, wider than the text (about x 789–957 / 56–224 in the criterion);
  it does not reach the QR code (y 594 and below at 1280).
- Pixels compare as decoded RGBA at equal size (`backend/tests/support/eko204_pixels.py`).

## Runs

`TEMP`/`TMP` at a private directory under the user's system temp; `EKO203_EVIDENCE_DIR` unset, so
the EKO-2-03 walk wrote its screenshots to a temporary directory only.

| # | Date (UTC) | Command or scenario | Observed |
|---|---|---|---|
| R1 | 2026-12-19 16:22–16:45 | Base tree, before the change, no warm-up: `cd backend && EKO204_CAPTURE_DIR=<scratch>/base uv run pytest -m runtime tests/runtime/test_eko204_k03_k04_captures.py` | 1 passed, 1 failed, 1 skipped in 22 min. `test_k03_dark_scheme_captures_equal_the_light_ones` failed on the base image already: `mfa-code-1280` (44 802 pixels) and `mfa-enrolment-1280` (43 885 pixels), all inside the panel's landscape picture (finding F-1). K-04 skipped (no base given to the base run itself). |
| R2 | 2026-12-19 16:50–17:11 | Rebuilt image, no warm-up, no app-list mask: `cd backend && EKO204_CAPTURE_DIR=<scratch>/head EKO204_BASE_CAPTURES=<scratch>/base uv run pytest -m runtime tests/runtime/test_eko201_k07_theme_image.py tests/runtime/test_eko201_qa_theme_image.py tests/runtime/test_eko203_sign_in_look.py tests/runtime/test_eko204_k03_k04_captures.py` | 29 passed, 2 failed in 21 min. Every EKO-2-01 image test and every EKO-2-03 runtime test passed. Failed: `test_k03_dark_scheme_captures_equal_the_light_ones` (F-1) and `test_k04_light_captures_equal_the_same_host_base_captures` (F-1, F-2). The developer stopped here (S-1, F-1, F-2; decided at gate 1, 2026-12-19). |
| R3 | 2026-12-19 20:35–20:48 | Base stylesheet in the working tree, with warm-up and app-list mask: `cd backend && EKO204_CAPTURE_DIR=<scratch>/base2 uv run pytest -m runtime tests/runtime/test_eko204_k03_k04_captures.py` | 2 passed, 1 failed, 2 skipped in 13 min. `test_k03_dark_scheme_captures_equal_the_light_ones` failed on the base image: `error-1280` and `required-password-1280`, 96 pixels each, channel difference 1, inside the landscape picture (finding F-3). The two K-04 tests skipped (no base given to the base run itself). |
| R4 | 2026-12-19 20:50–21:11 | Rebuilt image, with warm-up and app-list mask: `cd backend && EKO204_CAPTURE_DIR=<scratch>/head2 EKO204_BASE_CAPTURES=<scratch>/base2 uv run pytest -m runtime tests/runtime/test_eko201_k07_theme_image.py tests/runtime/test_eko201_qa_theme_image.py tests/runtime/test_eko203_sign_in_look.py tests/runtime/test_eko204_k03_k04_captures.py` | 30 passed, 3 failed in 21 min. Every EKO-2-01 image test and every EKO-2-03 runtime test passed, including `test_k03_dark_scheme_equals_the_light_run`, `test_qa_k03_dark_scheme_paints_every_element_as_the_light_run` and `test_r01_dark_scheme_paints_the_alert_bearing_states_as_the_light_run`. Failed: `test_k03_dark_scheme_captures_equal_the_light_ones` (F-3), `test_k04_light_captures_equal_the_same_host_base_captures` (F-3) and `test_k04_base_captures_equal_the_committed_eko203_images` (F-1 in the committed images). The developer stopped here (F-3; decided at gate 1, 2026-12-20: tolerance 1, C-10; base-against-committed recorded only, C-11, so that test was removed). |
| R5 | 2026-12-20 13:05–13:15 | Base stylesheet in the working tree, warm-up, app-list mask, tolerance 1: `cd backend && EKO204_CAPTURE_DIR=<scratch>/base3 uv run pytest -m runtime tests/runtime/test_eko204_k03_k04_captures.py` | 3 passed, 1 skipped in 9 min. K-03 passes on the base image. K-04 skipped (no base given to the base run itself). |
| R6 | 2026-12-20 13:15–13:30 | Head stylesheet restored (SHA-256 checked), same rules: `cd backend && EKO204_CAPTURE_DIR=<scratch>/head3 EKO204_BASE_CAPTURES=<scratch>/base3 uv run pytest -m runtime tests/runtime/test_eko201_k07_theme_image.py tests/runtime/test_eko201_qa_theme_image.py tests/runtime/test_eko203_sign_in_look.py tests/runtime/test_eko204_k03_k04_captures.py` | 32 passed, 0 failed in 15 min: every EKO-2-01 image test, every EKO-2-03 runtime test (including `test_k03_dark_scheme_equals_the_light_run`, `test_qa_k03_dark_scheme_paints_every_element_as_the_light_run`, `test_r01_dark_scheme_paints_the_alert_bearing_states_as_the_light_run` and the byte-equality check), `test_k03_dark_scheme_captures_equal_the_light_ones` and `test_k04_light_captures_equal_the_same_host_base_captures`. |

Not run here: the N01/N01b/N02 re-application contrasts and the mutations (QA), the
release-mode (`EKO_CHECKED_IMAGES`) variants and the CI runtime job.

## K-03 and K-04 per state (R5 base, R6 head; tolerance 1)

Per state and comparison: "same" means identical pixels; otherwise the number of differing pixels,
how many of them differ by exactly 1 (tolerated) and how many by 2 or more (a difference), and the
largest channel difference. All differing pixels in the tested comparisons lie inside the
landscape picture (x 81–606, y 492–775). Base-against-committed is recorded only (C-11).

| State | K-03 head: light vs dark | K-03 base: light vs dark | Head: light vs light again | K-04: base light vs head light (masked) | Base light vs committed EKO-2-03 (masked, record only) |
|---|---|---|---|---|---|
| `login-1280` | 96 (96 at 1, 0 at 2+), max 1 | same | 96 (96 at 1), max 1 | 96 (96 at 1, 0 at 2+), max 1 | same |
| `login-390` | same | same | same | same | same |
| `mfa-enrolment-1280` | same | same | same | same | 43 885 (9 311 at 1, 34 574 at 2+), max 36 |
| `mfa-enrolment-390` | same | same | same | same | same |
| `required-password-1280` | 96 (96 at 1, 0 at 2+), max 1 | 96 (96 at 1), max 1 | same | same | 44 801 (8 151 at 1, 36 650 at 2+), max 40 |
| `required-password-390` | same | same | same | same | same |
| `mfa-code-1280` | 96 (96 at 1, 0 at 2+), max 1 | same | same | 96 (96 at 1, 0 at 2+), max 1 | 44 804 (8 143 at 1, 36 661 at 2+), max 40 |
| `mfa-code-390` | same | same | same | same | same |
| `error-1280` | 96 (96 at 1, 0 at 2+), max 1 | 96 (96 at 1), max 1 | 96 (96 at 1), max 1 | same | 44 801 (8 151 at 1, 36 650 at 2+), max 40 |
| `error-390` | same | same | same | same | same |

Result: within tolerance 1, K-03 holds on all 10 states of the head (and of the base), and K-04
finds no state that differs from the same-host base outside the mask. The base-against-committed
differences (record only) are the F-1 first-capture effect in the committed EKO-2-03 1280 images,
not a stylesheet change: the same base captures equal the committed `login-1280`, the one
committed 1280 image that was not a first capture.

Applied offline to the R3/R4 captures (the same `eko204_pixels` functions with tolerance 1, no
new capture), the result is the same: every K-03 and K-04 comparison has 0 pixels at 2 or more.

## K-03 and K-04 per state (R3 base, R4 head; no tolerance, the record of the round-2 stop)

"same" means identical pixels; otherwise the count, the bounding box and the largest channel
difference. "landscape-1": x 81–606, y 492–775, channel difference 1. "landscape-40": x 81–628,
the panel's landscape picture (y 447–778, or 970–1300 on the taller enrolment page), channel
difference 36–40.

| State | K-03 head: light vs dark | Head: dark vs light again | Head: light vs light again | K-04: base light vs head light (masked) | Base light vs committed EKO-2-03 (masked) | Base: light vs dark |
|---|---|---|---|---|---|---|
| `login-1280` | 96 px, landscape-1 | same | 96 px, landscape-1 | 96 px, landscape-1 | same | same |
| `login-390` | same | same | same | same | same | same |
| `mfa-enrolment-1280` | same | same | same | same | 43 885 px, landscape-40 | same |
| `mfa-enrolment-390` | same | same | same | same | same | same |
| `required-password-1280` | 96 px, landscape-1 | same | 96 px, landscape-1 | same | 44 801 px, landscape-40 | 96 px, landscape-1 |
| `required-password-390` | same | same | same | same | same | same |
| `mfa-code-1280` | 96 px, landscape-1 | same | 96 px, landscape-1 | 96 px, landscape-1 | 44 804 px, landscape-40 | same |
| `mfa-code-390` | same | same | same | same | same | same |
| `error-1280` | 96 px, landscape-1 | same | 96 px, landscape-1 | 96 px, landscape-1 | 44 802 px, landscape-40 | 96 px, landscape-1 |
| `error-390` | same | same | same | same | same | same |

### Findings for the human (not tuned away)

- **F-1 (R1/R2, decided C-8):** the first capture of a 1280 px page paints the landscape
  picture differently. The warm-up removed it from every R3/R4 comparison within a run. The
  committed EKO-2-03 1280 images other than `login-1280` were themselves first captures, so the
  base-against-committed comparison still shows it (landscape-40). This is a property of the
  EKO-2-03 record, not of this change.
- **F-2 (R1/R2, decided C-9):** the app-list order varies per page load. With the mask, both
  enrolment states are the same across runs.
- **F-3 (R3/R4, decided C-10 on 2026-12-20: tolerance 1):** even after the warm-up, captures at 1280 px differ by a channel
  difference of 1 on 96 pixels inside the landscape picture, from capture to capture of the same
  page. Head light differs from head "light again" exactly as it differs from head dark, and the
  base image shows the same on `required-password-1280` and `error-1280`. The colour scheme is
  not the cause, and neither is the stylesheet change. As written, the K-03 and K-04 pixel
  comparisons cannot pass reliably on this host. Choosing a remedy (a tolerance, a second
  warm-up, or masking the landscape picture) is a criterion change and is left to the human.

No difference outside the landscape picture and the masked app list was found in any R3/R4
comparison.

### Light-scheme screenshots of the rebuilt image (K-04)

SHA-256 of each R6 head light capture, against the EKO-2-03 README table. No state differs from
the same-host R5 base capture outside the mask beyond the tolerance, so no image is committed and
this directory holds only this README (K-04 edge "nothing"). The PNGs placed here after R2 and R4
were removed for that reason. The K-06 QR guard
(`backend/tests/static/test_eko203_k06_evidence_images.py`) still scans this directory; its
planted contrast (`backend/tests/static/test_eko204_k04_evidence_guard.py`) runs without a real
image.

| File | SHA-256 of the R6 head capture | Equal to the EKO-2-03 table | Committed here |
|---|---|---|---|
| `error-1280.png` | `a9dac8da55e67bf4308e973ba60e4989611f2919e1b6fb14f903dd399799cb41` | no | no (equals the base within tolerance) |
| `error-390.png` | `73d035f50a8e7a1a65a8eb5e542c27d5f7cac29ecdc943d143d865dd1ae803ad` | yes | no |
| `login-1280.png` | `258b0a303d7ba471415209437812e941dd7187d286f76e2c8a8b175d0f89e5e0` | no | no (equals the base within tolerance) |
| `login-390.png` | `8fa28d2a37454a3f5a941ce278d62af38231364b874b0889c459f5883bdfcadf` | yes | no |
| `mfa-code-1280.png` | `80f7e4dad3149d00f6530c472cffcd16f1fd60bf46266ef59267b76a66a27919` | no | no (equals the base within tolerance) |
| `mfa-code-390.png` | `b488610926e6c3f675a96f840dbea873781fa095d568b1feff0473344d527024` | yes | no |
| `mfa-enrolment-1280.png` | `89fc549b0683917149853d31c73396168249fc9b933d2c25fa2629910652f6a6` | no | no (equals the base outside the mask) |
| `mfa-enrolment-390.png` | `8d0fe379b7c952a63553e86958999304a61adfff5eaf323820ad40b8406dde19` | no | no (equals the base outside the mask) |
| `required-password-1280.png` | `104bbeb1c94015c1b6ad9d410cf59b3d33a36f816d3c4ba336b22449fbb386f8` | no | no (equals the base) |
| `required-password-390.png` | `49eee1f1e1c8dc554a9a5d91af00d79f23a0129007e171e7eb28df24a2cede45` | yes | no |

## What this does not prove

- That the removal changes nothing in states the walk does not reach (disabled and read-only
  fields, tertiary, warning and danger buttons, disabled input-group items, hover, focus,
  active): PatternFly's dark component values can apply there under a dark scheme.
- Anything inside the masked app-list rectangle across runs; it is seen only by K-03 (same page
  load).
- Exact pixel identity: a change of at most 1 per channel (tolerance 1, F-3) passes unseen.
- Pixel identity on any other host or operating system; fonts fall back by host
  (EKO-2-03 G-3 A).
- The CI runtime job's result at the PR head.
