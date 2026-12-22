# EKO-1-48 — Provenance of release-record entries — ADR-0004 addendum draft — 2026-12-22

**Status:** Draft — pending approval
<!-- Only a human changes this to "Accepted <YYYY-MM-DD>". Once accepted, the section "Addendum
text" is appended to ADR-0004 as a dated addendum; this file is never edited into ADR-0004's
accepted text. -->

## Context

The release record (`ghcr.io/tanercrb/eko-crm/release:<tag>`, ADR-0004 addendum 2026-11-04,
C29..C31) is written by the `publish` job of `release.yml`. However, any workflow on any pushed ref
can request `packages: write`, so it can push or overwrite an entry. The readers are:

- the API-compatibility step and ADR-0004-C13's previous-release half in `ci.yml`;
- the release run's own admission;
- later, the operator procedure of EKO-1-08.

The readers pick an entry by its `org.opencontainers.image.revision` annotation and accept it when
that commit is reachable from `main`. A planted entry can name any commit on `main`, which causes two
problems:

- it decides which backend image the compat check and C13 run (B-01);
- a planted higher version blocks the admission of every real release (B-03).

This was accepted as exception `EKO-1-15/security-1` (blocks again 2027-02-05). Issue #84 asks for
a proof that a writing workflow cannot set for itself.

Issue #84 recorded three constraints, written when the repository was private on the free plan:

- artifact attestations were unavailable;
- the public Sigstore log would expose the repository name and digests;
- a signing key would be a secret readable by unclear workflows.

The repository is now public (observed 2026-12-22, follow-up #423). Attestations are therefore
available, and the repository name and image digests are already public.

## Decision

A record entry counts as a release only when it is **proven**. There are two ways to prove it.

1. **Attested.** The `publish` job computes the entry's manifest digest before it pushes anything.
   The manifest is content-addressed and built deterministically by `releases.release_manifest`. The
   job then attests that digest with `actions/attest-build-provenance`: an SLSA v1 provenance
   attestation, signed by a short-lived Sigstore certificate that GitHub's OIDC issuer binds to the
   run. Only after that does it push. The push refuses any other manifest (`--expect-digest`).
   Only `publish` holds `id-token: write` and `attestations: write`.

   A reader checks three things:
   - the GitHub API lists at least one attestation for the digest;
   - `gh attestation verify` accepts the signatures on the manifest bytes for this repository;
   - one certificate names all of: `release.yml` of this repository (by URI and numeric repository
     id) at `refs/tags/<tag>`; the workflow file and source both at the entry's annotated commit;
     a `push` trigger; a GitHub-hosted runner.

2. **Legacy.** The two entries published before attestation existed are each accepted only at the
   manifest digest and commit their own release run logged. The two entries and their runs are:
   - `v0.1.1`: `sha256:52f8dcb0…`, release run of 2026-11-07;
   - `v0.1.2`: `sha256:a0b4ccf5…`, release run of 2026-11-20.

   This is a closed list in `backend/tests/support/releases.py`. Overwriting either entry changes
   its digest, and the entry then proves nothing.

An unproven entry is skipped. It is neither the previous release nor counted in the admission's
order check, so a planted higher version no longer blocks admission. If the verification itself
fails after an attestation exists, the result is "cannot tell" (exit 2, red), never a skip: a
forged bundle cannot be told apart from an unreachable trust root. A tag the record holds still
counts as published, proven or not, because pushing it again would overwrite an entry.

## Options considered

| Option | Cost | Closes off |
|---|---|---|
| A. GitHub artifact attestations (chosen) | Two job permissions on `publish`; `gh` on the readers; the Sigstore public-good instance and the GitHub attestations API become read dependencies of CI | Nothing; it can be layered with a protected environment later |
| B. Key-based signature (cosign with a stored key) | A long-lived secret, readable by whichever workflows the repository lets read it — the same "any pushed ref" problem unless an environment protects it | Keyless verification |
| C. Record nothing more, keep the exception | B-01/B-03 stay open | — |

## Controls

| Control | Acceptance criterion |
|---|---|
| ADR-0004-C39 | The `publish` job attests the entry's manifest digest before its push, and the push refuses any other manifest; no other job or workflow level holds `id-token: write` or `attestations: write` |
| ADR-0004-C40 | Every record reader skips an entry that is neither attested by `release.yml` on its own tag and commit nor a legacy entry at its logged digest and commit; a verification that cannot complete is red, never a skip |

## Residual risk

- An account that can push a release tag as `TanerCRB` onto a commit of `main` produces an
  attested release. This is the existing C-2 boundary (#83, #86, #87), unchanged.
- A tag name can be squatted. A planted entry under a not-yet-published tag makes the real release
  of that tag refuse with "already published", until the human deletes the planted package
  version. Integrity holds; availability of that tag name does not.
- A workflow with `attestations: write` on any ref can add attestations. A well-formed one fails
  the certificate check and changes nothing. A malformed one makes `gh attestation verify` fail,
  which turns readers red (denial of service, fail-closed) until it is removed.
- A workflow with `packages: write` can still delete or overwrite a published entry. Attestation
  proves who wrote an entry; it does not prevent its removal. An overwritten entry becomes
  unproven and is skipped, with a `::warning::` line in the job log. A deleted tag can be
  published again by a real release run.
- Flooding one entry with attestations from other workflows is bounded. The readers count
  attestations through the REST listing, and above 300 (the number `gh` verifies) the result is
  red, not a skip. A `release.yml` certificate on the entry's tag that differs in any other field
  is also red.
- The attestation path has not yet run against a real tag. The first human-pushed release after
  this change is its first live proof. The legacy path is exercised by every CI run that reads
  `v0.1.2`.

## Addendum text

- **2026-12-22 (EKO-1-48, #84):** Release-record entries carry provenance. A record entry is a
  release only if one of two things holds:
  - its manifest digest is attested by `release.yml` running on a push of the entry's own tag at
    the entry's own commit, on a GitHub-hosted runner (ADR-0004-C39);
  - it is one of the two legacy entries `v0.1.1`/`v0.1.2` at the digest its release run logged.

  Readers skip any other entry, and a verification that cannot complete is red (ADR-0004-C40). This
  closes exception `EKO-1-15/security-1`. The residual risks are listed in the EKO-1-48 draft.
