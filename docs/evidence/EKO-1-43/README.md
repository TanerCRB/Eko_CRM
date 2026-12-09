# EKO-1-43 evidence (#352): where the `/klienci` login start after logout comes from

Local evidence for EKO-1-43 K-01, recorded on 2026-12-09 on one Windows 11 host with Docker
Desktop (server 29.8.2). It runs the development composition (`keycloak_running`), with the
frontend image built from the branch at `fdaf92a`. No file under `frontend/` was changed, so this
is the product as it is on `main`. The browser is the repository-authenticated headless Chromium
156.0.8078.4 (Playwright 1.64.1). Nothing here was measured on the CI runners, and nothing here
claims production behaviour. Every value is synthetic.

**Reproduction: forced.** A shell request is held by Playwright route interception and then
answers 401. The natural loop of the unchanged K-03 scenario (20 iterations, below) did not
reproduce the failure on this host.

The excerpts below come from one run of `backend/tests/runtime/test_eko143_k02_logout_held_401.py`.
The module was run six times on 2026-12-09, each time on a fresh composition:

| Test | Outcome on the unchanged product |
|---|---|
| edge (b), 401 after the logout's answer | red at the login-start assertion in 4 of 5 runs. In 1 run (the third), it stopped before the click: a shell request other than the held one stayed open for 30 s. The run came before the test waited for the landing page to settle after login. The cause of the open request was not established. |
| edge (a), 401 while the logout POST is in flight | red at the login-start assertion in 5 of 5 runs |
| contrast, 401 with no logout | green in 5 of 5 runs |
| K-01 contrast, nothing in flight at the click | green in 6 of 6 runs |

The first run (one run more for the K-01 contrast) stopped every held-request test at a harness
error in the test's own request tracker. That error was fixed before the runs counted above.

## Instrumentation (test side only)

The instrumentation is [`backend/tests/runtime/eko143_trace.py`](../../../backend/tests/runtime/eko143_trace.py),
attached to the page by the test. Nothing is added to `frontend/src`. The bundle observed is
the production build of the unchanged frontend, built the way CI builds it. The module
records:

- every main-frame navigation request, with its Chrome DevTools initiator: the initiator type and
  the top frames of its async stack in the shipped bundle;
- every main-frame commit (Playwright's `framenavigated`);
- every `/api/` request of the application origin: when it was sent, and when its answer came and
  with which status, or how it failed;
- the marks the test sets: the logout click, and each release of a held request.

Times are milliseconds relative to the logout click. Network events (`api-sent`, `answer`,
`failed`, `nav-request`, `nav-redirect`) use the browser's own timestamps. `mark` and `commit`
use the test process's clock when it handles the event, which can lag by tens of milliseconds, so
a `commit` can appear after events that followed it in the browser. Redaction happens as events
are recorded. The two hosts become `<app>` and `<auth>`.
Every query value except `return_to` becomes `<redacted>`, which covers the callback's `code` and
`state` and all of Keycloak's parameters. No header and no cookie value is read. The excerpts
below shorten Keycloak's redacted query further. The runs printed a stack frame as `name@file:line:column`.
Here, and in the module now, a frame is written `name at file:line:column` instead, because the
`@` form reads as an e-mail address to the repository's personal-data check.

The bundle positions in the initiator stacks map to the source as follows. Each was read from the
served chunk at that line and column.

| Frame | Code at that position | Source |
|---|---|---|
| `assign at sessionContext-BQos5Ox1.js:1:25495` | `o={assign(e){window.location.assign(e)}}` | `pageNavigation.assign`, `frontend/src/api/navigation.ts` |
| `c at sessionContext-BQos5Ox1.js:1:25599` | `function c(){o.assign(s(window.location.pathname,window.location.search))}` | `redirectToLogin`, `navigation.ts:13-15` |
| `l at sessionContext-BQos5Ox1.js:1:26038` | `` o.status===401?(r===`redirect`&&c(),{kind:`unauthenticated`}) `` | the 401 branch of `apiRequest` in "redirect" mode, `frontend/src/api/client.ts:44-47` |
| `bn at index-BC9rE0Kb.js:10:73085` | `async function bn(t={}){let n=await e(yn(t));` (with `yn` building `/api/customers?…`) | the customer-list read, `frontend/src/api/customers.ts` |
| `a at index-BC9rE0Kb.js:10:80136` | `` (await nr()).kind===`failed`?(…):l.assign(`/`) `` | `useLogout`'s `assign("/")`, `frontend/src/features/session/useLogout.ts` |
| `(anonymous) at index-BC9rE0Kb.js:10:82229` | `` case`unauthenticated`:a({name:`redirecting`}),t();return; `` | the session gate's login start on mount, `SessionGate.tsx` |

## Run with a `/klienci` login start (forced, K-02 edge b)

`test_k02_401_after_the_logout_answer_still_starts_the_login_from_the_root`, on the unchanged
product. A rep opens `/klienci`, and its `GET /api/customers` is held. The logout is clicked, and
the logout POST goes through. The SPA's document load of `/` is held until the old session cookie
gets 401 on `/api/auth/session`, so the backend has ended the session. Then the held list request
is let through, carrying the old session cookie.

```text
     -66.4 ms  api-sent     GET <app>/api/customers                     (held from here)
      +0.0 ms  mark         logout click
     +43.0 ms  api-sent     POST <app>/api/auth/logout
    +140.0 ms  answer       200 POST <app>/api/auth/logout
    +146.7 ms  nav-request  GET <app>/ initiator=script assign at sessionContext…:25495 < a at index…:10:80136 < [await] < signOut at index…:10:80189
    +193.2 ms  mark         release customer list
    +246.1 ms  answer       401 GET <app>/api/customers
    +247.1 ms  failed       GET <app>/: net::ERR_ABORTED (canceled)
    +259.0 ms  nav-request  GET <app>/api/auth/login?return_to=/klienci initiator=script assign at sessionContext…:25495 < c at sessionContext…:25599 < l at sessionContext…:26038 < [await] < bn at index…:10:73085 < (anonymous) at Klienci-DfrkGlGM.js:9:20485
    +262.3 ms  mark         release document load of /
    +347.2 ms  nav-redirect -> <auth>/realms/eko/protocol/openid-connect/auth?<redacted>
    +391.4 ms  commit       <auth>/realms/eko/protocol/openid-connect/auth?<redacted>
```

What this run records:

- **Logout click:** 0.0 ms. **Logout POST:** sent at +43.0 ms, answered 200 at +140.0 ms.
- **Main-frame navigations after the click, with their sources:**
  1. `GET /` at +146.7 ms, from `useLogout` after the logout's answer. It was canceled at
     +247.1 ms and never committed.
  2. A login start with `return_to=/klienci` at +259.0 ms. Its source is the 401 answer of the
     customer-list read (`bn`, called from the `Klienci` route chunk), through `apiRequest`'s
     "redirect" branch and `redirectToLogin`.
  3. The redirect to Keycloak, and the commit of its login form.
- **The 401:** the list request was sent by the page at −66.4 ms, before the click. It reached the
  backend only after the session had ended (released at +193.2 ms, answered 401 at +246.1 ms).
- **Where the `/klienci` entry sits:** after the click, after the logout's answer and after the
  navigation to `/`, which it superseded. The login starts after the click are `['/klienci']`,
  with no `/` entry. That is the tail of the CI failure:
  `login starts ['/klienci?x=1', '/', '/klienci']`, where the first two come from steps 3 and 4b.
  Keycloak still shows its form, because the SSO session ended before the login start reached it.

## The same race, earlier in the logout (forced, K-02 edge a)

`test_k02_401_while_the_logout_post_is_in_flight_still_starts_the_login_from_the_root`. The test
sends the logout POST to the backend itself (`route.fetch`), and holds the answer back from the
page until the list request's 401 has been delivered.

```text
      +0.0 ms  mark         logout click
     +36.3 ms  api-sent     POST <app>/api/auth/logout
    +216.9 ms  mark         release customer list
    +269.9 ms  answer       401 GET <app>/api/customers
    +277.6 ms  nav-request  GET <app>/api/auth/login?return_to=/klienci initiator=script … < l at sessionContext…:26038 < [await] < bn at index…:10:73085 < …
    +280.4 ms  mark         release logout answer
    +286.6 ms  answer       200 POST <app>/api/auth/logout
    +288.0 ms  failed       GET <app>/api/auth/login?return_to=/klienci: net::ERR_ABORTED (canceled)
    +299.5 ms  nav-request  GET <app>/ initiator=script assign at sessionContext…:25495 < a at index…:10:80136 < [await] < signOut at …
    +322.6 ms  commit       <app>/
    +410.1 ms  nav-request  GET <app>/api/auth/login?return_to=/ initiator=script … < (anonymous) at index…:10:82229 < [Promise.then] < …
    +543.7 ms  commit       <auth>/realms/eko/protocol/openid-connect/auth?<redacted>
```

In this order the `/klienci` login start is requested first. Then `useLogout`'s `assign("/")`
cancels it, and the next login starts from `/`. The final login start is `/`, so K-03's
`logins[-1] == "/"` would pass. K-02's "every login start after the click carries `/`" fails on
the requested `/klienci` start. If the `/klienci` start commits before the logout's answer is
processed, the outcome is the same as in edge (b).

## Contrasts

**No request in flight at the click (K-01 contrast).**
`test_k01_contrast_logout_with_nothing_in_flight_starts_no_login_with_the_page_left`: K-03's
step 5 (open `/klienci`, log out), with `networkidle` before the click. The run is green on the
unchanged product.

```text
     -504.2 ms  answer       200 GET <app>/api/customers?state=<redacted>   (last API answer before the click)
      +0.0 ms  mark         logout click
     +31.8 ms  api-sent     POST <app>/api/auth/logout
    +112.6 ms  answer       200 POST <app>/api/auth/logout
    +123.2 ms  nav-request  GET <app>/ initiator=script … < a at index…:10:80136 < [await] < signOut at …
    +137.3 ms  commit       <app>/
    +162.5 ms  answer       401 GET <app>/api/auth/session
    +171.2 ms  nav-request  GET <app>/api/auth/login?return_to=/ initiator=script … < (anonymous) at index…:10:82229 < [Promise.then] < …
    +294.3 ms  commit       <auth>/realms/eko/protocol/openid-connect/auth?<redacted>
```

No login start carries `/klienci`. With nothing in flight, the only 401 after the click is the
new document's own session read, and it starts the login from `/`.

**A 401 with no logout (K-02 contrast).**
`test_k02_contrast_401_without_a_logout_starts_one_login_with_the_page_left`: the same held list
request on `/klienci?x=1`. The session is ended through the API, behind the SPA's back. Exactly
one login start follows, `return_to=/klienci?x=1`, from the same `l < bn` stack. This is
today's expired-session behaviour (K-05), and it is green.

## Natural attempt: the unchanged K-03 scenario, 20 times

A transient probe, never committed, ran `run_k03` from
`backend/tests/runtime/test_eko201_k03_shell_browser.py` 20 times on one composition. The file was
unchanged, and this trace was attached to each page through `started_logins`. The probe deleted
the scenario's account before each iteration, so OTP enrolment was demanded again. Each logged-in
page's trace was analysed around the logout POST.

| Result | Count |
|---|---|
| Iterations | 20 |
| Step 5 failed (`/klienci` login start) | **0** |
| A customer-list request (`GET /api/customers` or `GET /api/customers?state=…`) was in flight when the logout POST was sent | 15 |
| …of which it answered after the logout's answer had arrived | 4 (by 0.4 to 12.3 ms) |
| …of which it answered 401 | 0 (all 200) |
| Login starts after the click, in every iteration | exactly `['/']`, started by the session gate of a loaded `/` (stack `…:10:82229`) |

The in-flight requests had been sent 7.6 to 97.8 ms before the logout POST. Step 5 clicks as soon
as the heading and the account panel are visible. By then the list page has sent its second list
request, with the default filter (`?state=…`), and that request is usually still open. On this
host the backend served every one of them before the logout deleted the session. Four answers
still reached the page after the logout's own answer. A 401 needs only the session lookup to
happen after the delete, which leaves a margin of a few milliseconds here. That ordering was not
observed on this host. On a loaded CI runner it is plausible, but this record does not show it.

## What this establishes for the Issue

- **Hypothesis 1 (the test reads too early) is ruled out as the explanation of the recorded
  failure.** The CI list `['/klienci?x=1', '/', '/klienci']` holds no `/` login start after the
  click at all, so a later read would not find one. The forced run shows the mechanism that
  produces exactly that list: the `/` navigation is canceled. The `/klienci` entry comes after the
  click. Steps 3 and 4b account for the two entries before it.
- **Hypothesis 2 (a shell request's 401 supersedes the post-logout navigation) is confirmed as a
  product mechanism, under forced timing.** A shell API request in "redirect" mode that answers
  401 after the backend has ended the session starts a login with the current path
  (`client.ts:44-47` → `navigation.ts:13-15`). If its answer arrives after the logout's answer,
  that navigation cancels `useLogout`'s load of `/` (edge b, the CI symptom). If it arrives
  before, a `/klienci` login start is requested and then normally superseded (edge a).
- **The natural precondition is common, and the natural 401 was not observed.** In 15 of 20
  unchanged K-03 runs a list request was in flight at the logout. None got 401 on this host.
  Whether the CI reds came from this ordering is an inference from the matching list and the
  forced mechanism. No CI run was instrumented.
- **No backend cause is indicated.** The backend ends the SSO session and then deletes the
  application session, and it answers a request after the delete with 401 (`/api/auth/session`
  in every trace). That is the contract K-07 keeps.

## Not shown here

- No instrumented run on the CI Linux runners. The K-04 loop (G-4 A) is separate.
- No run on the fixed tree. The frontend fix follows this record (G-1 A).
- Other routes, a manager session, several held requests, and a request sent after the click are
  not part of the forced runs here.
- With the instrumentation on (DevTools `Network` and `Debugger` with async stacks), each page may
  run slower than in CI. The natural loop's timing is therefore not CI's.
