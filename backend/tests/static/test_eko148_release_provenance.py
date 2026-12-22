"""EKO-1-48 (#84, exception EKO-1-15/security-1): a release-record entry counts as a release only
when `release.yml` provably wrote it.

(a) ProvenRecord: an unproven entry is skipped by the previous-release choice and by the admission's
order check, so a planted entry neither runs as the previous release nor blocks a real one; a legacy
entry is proven only at its logged digest and commit. (b) GitHubAttestations: no attestation proves
nothing, a failed `gh` verification is red, and only a certificate naming release.yml on the entry's
own tag and commit proves it. (c) The workflows: the publish job attests the entry before pushing
it, it alone holds the OIDC and attestation write permissions, and every record reader may read
attestations. Doubles only: no network, no `gh`.
"""

import hashlib
import io
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.static.release_doubles import MAIN, MAIN_OLDER, ReachDouble, RecordDouble
from tests.support import releases as rel
from tests.support.releases import (
    LEGACY_RELEASES,
    CannotTell,
    Event,
    GitHubAttestations,
    ProvenRecord,
    Release,
    Response,
    admission,
    previous_release,
    release_manifest,
)
from tests.support.repo import REPO_ROOT

WORKFLOWS = REPO_ROOT / ".github" / "workflows"
NEW = "v1.3.0"


def sha(body: bytes) -> str:
    return "sha256:" + hashlib.sha256(body).hexdigest()


def entry(tag: str, commit: str = MAIN_OLDER) -> Release:
    composition = f"services:\n  backend:\n    image: x/backend:{tag}\n"
    return Release(tag, commit, composition, manifest=release_manifest(tag, commit, composition))


class Attested:
    """Provenance double: the tags whose entries carry a valid attestation."""

    def __init__(self, *tags: str, fail: bool = False) -> None:
        self.tags = set(tags)
        self.fail = fail
        self.asked: list[str] = []

    def attested(self, found: Release) -> bool:
        self.asked.append(found.tag)
        if self.fail:
            raise CannotTell("verification failed")
        return found.tag in self.tags


def proven_record(entries: list[Release], attested: Attested) -> ProvenRecord:
    return ProvenRecord(RecordDouble({e.tag: e for e in entries}), attested)


def tag_push(tag: str) -> Event:
    return Event("push", f"refs/tags/{tag}", MAIN, "TanerCRB", "TanerCRB")


# (a) ProvenRecord ------------------------------------------------------------------------------


def test_eko148_a_attested_entry_is_the_previous_release() -> None:
    record = proven_record([entry("v1.2.0")], Attested("v1.2.0"))
    found = previous_release(record, ReachDouble(), None)
    assert found is not None and found.tag == "v1.2.0"


def test_eko148_a_planted_higher_entry_is_skipped_for_the_previous_release() -> None:
    record = proven_record([entry("v1.2.0"), entry("v9.0.0")], Attested("v1.2.0"))
    found = previous_release(record, ReachDouble(), None)
    assert found is not None and found.tag == "v1.2.0"


def test_eko148_a_planted_higher_entry_does_not_block_the_admission() -> None:
    record = proven_record([entry("v1.2.0"), entry("v9.0.0")], Attested("v1.2.0"))
    decision = admission(tag_push(NEW), record, ReachDouble())
    assert decision.admitted, decision.reason


def test_eko148_a_contrast_attested_higher_entry_still_blocks_a_lower_tag() -> None:
    record = proven_record([entry("v9.0.0")], Attested("v9.0.0"))
    assert not admission(tag_push(NEW), record, ReachDouble()).admitted


def test_eko148_a_planted_entry_on_the_new_tag_still_counts_as_published() -> None:
    # A tag the record holds is never published twice, proven or not: the push would overwrite it.
    decision = admission(tag_push(NEW), proven_record([entry(NEW)], Attested()), ReachDouble())
    assert not decision.admitted and "already published" in decision.reason


class MalformedRecord(RecordDouble):
    """A record whose `malformed` tags hold something that is not a release artifact."""

    def __init__(self, entries: list[Release], malformed: set[str]) -> None:
        super().__init__({e.tag: e for e in entries})
        self.malformed = malformed

    def tags(self) -> list[str]:
        return [*super().tags(), *self.malformed]

    def release(self, tag: str) -> Release:
        if tag in self.malformed:
            raise rel.NotARelease(f"{tag}: not a release artifact")
        return super().release(tag)


def test_eko148_a_planted_malformed_higher_entry_is_skipped_not_red() -> None:
    record = ProvenRecord(MalformedRecord([entry("v1.2.0")], {"v9.0.0"}), Attested("v1.2.0"))
    found = previous_release(record, ReachDouble(), None)
    assert found is not None and found.tag == "v1.2.0"
    assert admission(tag_push(NEW), record, ReachDouble()).admitted


def test_eko148_a_contrast_malformed_entry_is_red_for_a_raw_reader() -> None:
    raw = MalformedRecord([entry("v1.2.0")], {"v9.0.0"})
    with pytest.raises(CannotTell):
        previous_release(raw, ReachDouble(), None)


def test_eko148_a_a_skipped_entry_is_a_visible_warning(capsys: pytest.CaptureFixture[str]) -> None:
    record = proven_record([entry("v1.2.0"), entry("v9.0.0")], Attested("v1.2.0"))
    previous_release(record, ReachDouble(), None)
    assert "::warning::release record: v9.0.0: no proof" in capsys.readouterr().err


def test_eko148_a_only_unproven_entries_means_no_previous_release() -> None:
    record = proven_record([entry("v1.2.0")], Attested())
    assert previous_release(record, ReachDouble(), None) is None


def test_eko148_a_verification_that_cannot_tell_is_red_not_a_skip() -> None:
    record = proven_record([entry("v1.2.0")], Attested(fail=True))
    with pytest.raises(CannotTell):
        previous_release(record, ReachDouble(), None)


def test_eko148_a_entry_without_its_manifest_is_unproven() -> None:
    attested = Attested("v1.2.0")
    bare = Release("v1.2.0", MAIN_OLDER, "services: {}\n")
    assert previous_release(proven_record([bare], attested), ReachDouble(), None) is None
    assert attested.asked == []


def legacy(tag: str, manifest: bytes, commit: str | None = None) -> Release:
    return Release(tag, commit or LEGACY_RELEASES[tag][1], "services: {}\n", manifest=manifest)


def test_eko148_a_legacy_entry_is_proven_by_its_logged_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = b'{"legacy": "v0.1.2"}'
    commit = LEGACY_RELEASES["v0.1.2"][1]
    monkeypatch.setitem(LEGACY_RELEASES, "v0.1.2", (sha(manifest), commit))
    attested = Attested()
    found = previous_release(
        proven_record([legacy("v0.1.2", manifest)], attested), ReachDouble({commit}), None
    )
    assert found is not None and found.tag == "v0.1.2"
    assert attested.asked == []


def test_eko148_a_overwritten_legacy_entry_is_unproven_even_if_attested() -> None:
    attested = Attested("v0.1.2")
    record = proven_record([legacy("v0.1.2", b'{"overwritten": true}')], attested)
    commit = LEGACY_RELEASES["v0.1.2"][1]
    assert previous_release(record, ReachDouble({commit}), None) is None
    assert attested.asked == []


def test_eko148_a_legacy_digest_naming_another_commit_is_unproven(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = b'{"legacy": "v0.1.2"}'
    monkeypatch.setitem(LEGACY_RELEASES, "v0.1.2", (sha(manifest), MAIN_OLDER))
    assert not rel.proven(legacy("v0.1.2", manifest, commit=MAIN), Attested("v0.1.2"))


def test_eko148_a_legacy_list_is_the_two_logged_entries() -> None:
    assert LEGACY_RELEASES == {
        "v0.1.1": (
            "sha256:52f8dcb0a7de3b420676e8f785a2c73e3cf92fc13f5cf1bfd7f464cce91a1d6f",
            "794c04abb0c92292c506861e819ea0919b8d5fb6",
        ),
        "v0.1.2": (
            "sha256:a0b4ccf53682bf5381712aeaa0d65db50af698077e00a9ce577b17324476f43d",
            "be0c5f73bc5d2b479ce912a2e398ffa663f6dee9",
        ),
    }


def test_eko148_a_record_from_environment_is_the_proven_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RELEASE_RECORD_TOKEN", "token")
    record = rel.record_from_environment()
    assert isinstance(record, ProvenRecord)
    assert isinstance(record.inner, rel.GhcrRecord)
    assert isinstance(record.provenance, GitHubAttestations)


def test_eko148_a_digest_command_prints_the_manifest_publish_pushes(tmp_path: Path) -> None:
    composition = tmp_path / "compose.release.yaml"
    composition.write_text("services: {}\n", encoding="utf-8")
    out = io.StringIO()
    code = rel.main(
        ["digest", "--tag", NEW, "--commit", MAIN, "--composition", str(composition)], out
    )
    assert code == 0
    assert (
        out.getvalue() == f"digest={sha(release_manifest(NEW, MAIN, 'services: {}' + chr(10)))}\n"
    )


def test_eko148_a_publish_refuses_a_manifest_other_than_the_attested_one(tmp_path: Path) -> None:
    composition = tmp_path / "compose.release.yaml"
    composition.write_text("services: {}\n", encoding="utf-8")
    out = io.StringIO()
    args = ["publish", "--tag", NEW, "--commit", MAIN, "--composition", str(composition)]
    code = rel.main([*args, "--expect-digest", "sha256:" + "0" * 64], out)
    assert code == 2 and "not the attested one" in out.getvalue()


# (b) GitHubAttestations ------------------------------------------------------------------------


def certificate(found: Release, **changes: str) -> dict[str, str]:
    signer = (
        f"https://github.com/TanerCRB/Eko_CRM/.github/workflows/release.yml@refs/tags/{found.tag}"
    )
    fields = {
        "issuer": "https://token.actions.githubusercontent.com",
        "buildSignerURI": signer,
        "buildSignerDigest": found.commit,
        "sourceRepositoryURI": "https://github.com/TanerCRB/Eko_CRM",
        "sourceRepositoryIdentifier": str(1_428_731_800),
        "sourceRepositoryDigest": found.commit,
        "sourceRepositoryRef": f"refs/tags/{found.tag}",
        "buildTrigger": "push",
        "runnerEnvironment": "github-hosted",
    }
    return {**fields, **changes}


def verified(*certificates: dict[str, str]) -> str:
    return json.dumps(
        [{"verificationResult": {"signature": {"certificate": c}}} for c in certificates]
    )


class Api:
    def __init__(self, status: int = 200, body: Any = None) -> None:
        self.status = status
        self.body = {"attestations": [{"bundle_url": "x"}]} if body is None else body
        self.urls: list[str] = []

    def __call__(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> Response:
        self.urls.append(url)
        return Response(self.status, {}, json.dumps(self.body).encode())


class Gh:
    def __init__(self, code: int = 0, stdout: str = "[]") -> None:
        self.code = code
        self.stdout = stdout
        self.calls: list[list[str]] = []
        self.artifact: bytes = b""

    def __call__(self, args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        self.artifact = Path(args[2]).read_bytes()
        assert env == {"GH_TOKEN": "token"}
        return subprocess.CompletedProcess(args, self.code, self.stdout, "")


def attestations(api: Api, gh: Gh) -> GitHubAttestations:
    return GitHubAttestations("token", transport=api, run=gh)


def test_eko148_b_release_workflow_on_its_own_tag_and_commit_proves_the_entry() -> None:
    found = entry("v1.2.0")
    api, gh = Api(), Gh(stdout=verified(certificate(found)))
    assert attestations(api, gh).attested(found)
    assert gh.artifact == found.manifest
    assert gh.calls[0][3:5] == ["--repo", "TanerCRB/Eko_CRM"]
    assert found.manifest_digest.replace(":", "%3A") in api.urls[0]


def test_eko148_b_no_attestation_proves_nothing() -> None:
    gh = Gh()
    assert not attestations(Api(404, {"message": "Not Found"}), gh).attested(entry("v1.2.0"))
    assert not attestations(Api(200, {"attestations": []}), gh).attested(entry("v1.2.0"))
    assert gh.calls == []


@pytest.mark.parametrize("status", [401, 403, 500, 502])
def test_eko148_b_a_listing_that_fails_cannot_tell(status: int) -> None:
    with pytest.raises(CannotTell):
        attestations(Api(status, {}), Gh()).attested(entry("v1.2.0"))


def test_eko148_b_an_unreadable_listing_cannot_tell() -> None:
    with pytest.raises(CannotTell):
        attestations(Api(200, {"other": 1}), Gh()).attested(entry("v1.2.0"))


def test_eko148_b_a_failed_gh_verification_is_red_not_a_skip() -> None:
    with pytest.raises(CannotTell):
        attestations(Api(), Gh(code=1)).attested(entry("v1.2.0"))


def test_eko148_b_unreadable_gh_output_cannot_tell() -> None:
    with pytest.raises(CannotTell):
        attestations(Api(), Gh(stdout="not json")).attested(entry("v1.2.0"))


SIGNER = "https://github.com/TanerCRB/Eko_CRM/.github/workflows"
# Another signer: the attestation is not release.yml's on this tag, so it proves nothing.
WRONG_CERTIFICATE = {
    "branch-workflow": {"buildSignerURI": f"{SIGNER}/ci.yml@refs/heads/feature"},
    "release-yml-on-a-branch": {"buildSignerURI": f"{SIGNER}/release.yml@refs/heads/feature"},
    "release-yml-on-another-tag": {"buildSignerURI": f"{SIGNER}/release.yml@refs/tags/v9.0.0"},
}
# release.yml's own signer on this tag, differing elsewhere: an anomaly, red rather than a skip.
ANOMALOUS_CERTIFICATE = {
    "workflow-file-of-another-commit": {"buildSignerDigest": MAIN},
    "another-commit": {"sourceRepositoryDigest": MAIN},
    "another-ref": {"sourceRepositoryRef": "refs/heads/main"},
    "another-repository": {"sourceRepositoryURI": "https://github.com/someone/Eko_CRM"},
    "re-created-repository": {"sourceRepositoryIdentifier": "1"},
    "not-a-push": {"buildTrigger": "workflow_dispatch"},
    "self-hosted-runner": {"runnerEnvironment": "self-hosted"},
    "another-issuer": {"issuer": "https://example.invalid"},
}


@pytest.mark.parametrize("case_id", sorted(WRONG_CERTIFICATE))
def test_eko148_b_any_other_signer_proves_nothing(case_id: str) -> None:
    found = entry("v1.2.0")
    gh = Gh(stdout=verified(certificate(found, **WRONG_CERTIFICATE[case_id])))
    assert not attestations(Api(), gh).attested(found)


@pytest.mark.parametrize("case_id", sorted(ANOMALOUS_CERTIFICATE))
def test_eko148_b_release_signer_differing_elsewhere_is_red(case_id: str) -> None:
    found = entry("v1.2.0")
    gh = Gh(stdout=verified(certificate(found, **ANOMALOUS_CERTIFICATE[case_id])))
    with pytest.raises(CannotTell):
        attestations(Api(), gh).attested(found)


@pytest.mark.parametrize("field", sorted(certificate(entry("v1.2.0"))))
def test_eko148_b_gh_output_lacking_a_checked_field_is_red(field: str) -> None:
    found = entry("v1.2.0")
    planted = certificate(found, buildSignerURI=f"{SIGNER}/ci.yml@refs/heads/feature")
    del planted[field]
    with pytest.raises(CannotTell, match=field):
        attestations(Api(), Gh(stdout=verified(planted))).attested(found)


def test_eko148_b_gh_reads_as_many_attestations_as_the_listing_allows() -> None:
    found = entry("v1.2.0")
    gh = Gh(stdout=verified(certificate(found)))
    attestations(Api(), gh).attested(found)
    assert gh.calls[0][-2:] == ["--limit", str(rel.MAX_ATTESTATIONS)]


class PagedApi(Api):
    def __init__(self, pages: list[int]) -> None:
        super().__init__()
        self.pages = pages

    def __call__(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None
    ) -> Response:
        page = len(self.urls)
        self.urls.append(url)
        more = page + 1 < len(self.pages)
        link = (
            {"link": f'<https://api.github.com/next?page={page + 2}>; rel="next"'} if more else {}
        )
        listing = {"attestations": [{"bundle_url": "x"}] * self.pages[page]}
        return Response(200, link, json.dumps(listing).encode())


def test_eko148_b_every_listing_page_is_counted() -> None:
    found = entry("v1.2.0")
    api = PagedApi([100, 100, 1])
    attestations(api, Gh(stdout=verified(certificate(found)))).attested(found)
    assert len(api.urls) == 3


def test_eko148_b_more_attestations_than_gh_reads_is_red() -> None:
    found = entry("v1.2.0")
    gh = Gh(stdout=verified(certificate(found)))
    with pytest.raises(CannotTell, match="more than"):
        attestations(PagedApi([100, 100, 100, 1]), gh).attested(found)
    assert gh.calls == []


def test_eko148_b_gh_that_cannot_run_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError("gh")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(CannotTell):
        rel.run_gh(["attestation"], {})

    def hung(*args: Any, **kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired("gh", rel.GH_TIMEOUT_SECONDS)

    monkeypatch.setattr(subprocess, "run", hung)
    with pytest.raises(CannotTell):
        rel.run_gh(["attestation"], {})


def test_eko148_b_a_planted_attestation_beside_the_real_one_does_not_hide_it() -> None:
    found = entry("v1.2.0")
    planted = certificate(found, buildSignerURI=f"{SIGNER}/ci.yml@refs/heads/feature")
    gh = Gh(stdout=verified(planted, certificate(found)))
    assert attestations(Api(), gh).attested(found)


def test_eko148_b_no_token_cannot_tell() -> None:
    with pytest.raises(CannotTell):
        GitHubAttestations("")


# (c) The workflows -----------------------------------------------------------------------------


def workflow(name: str) -> dict[Any, Any]:
    loaded: dict[Any, Any] = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    return loaded


def steps(job: dict[str, Any]) -> list[dict[str, Any]]:
    return list(job.get("steps") or [])


def index_of(job: dict[str, Any], predicate: Any) -> int:
    matches = [i for i, s in enumerate(steps(job)) if predicate(s)]
    assert len(matches) == 1, matches
    return matches[0]


def attest_step_violations(flow: dict[Any, Any]) -> list[str]:
    publish = flow["jobs"]["publish"]
    problems = []
    try:
        digest = index_of(publish, lambda s: "releases digest" in str(s.get("run", "")))
        attest = index_of(
            publish, lambda s: str(s.get("uses", "")).startswith("actions/attest-build-provenance@")
        )
        push = index_of(publish, lambda s: "releases publish" in str(s.get("run", "")))
    except AssertionError as error:
        return [f"publish: the digest, attest and publish steps are not each present once: {error}"]
    if not digest < attest < push:
        problems.append("publish: the entry is not attested between its digest and its push")
    attest_step, push_step = steps(publish)[attest], steps(publish)[push]
    digest_id = steps(publish)[digest].get("id")
    expected = f"${{{{ steps.{digest_id}.outputs.digest }}}}"
    if (attest_step.get("with") or {}).get("subject-digest") != expected:
        problems.append("publish: the attestation does not cover the computed digest")
    if (attest_step.get("with") or {}).get("subject-name") != "ghcr.io/tanercrb/eko-crm/release":
        problems.append("publish: the attestation names another subject")
    if (push_step.get("env") or {}).get("ENTRY_DIGEST") != expected or "--expect-digest" not in str(
        push_step.get("run")
    ):
        problems.append("publish: the push does not refuse a manifest other than the attested one")
    if "if" in attest_step or attest_step.get("continue-on-error"):
        problems.append("publish: the attest step can be skipped")
    return problems


def write_permission_violations(flows: dict[str, dict[Any, Any]]) -> list[str]:
    problems = []
    for file, flow in flows.items():
        if any(k in (flow.get("permissions") or {}) for k in ("id-token", "attestations")):
            problems.append(f"{file}: workflow-level OIDC or attestation permission")
        for name, job in flow["jobs"].items():
            permissions = job.get("permissions") or {}
            writes = {k for k in ("id-token", "attestations") if permissions.get(k) == "write"}
            if writes and (file, name) != ("release.yml", "publish"):
                problems.append(f"{file}: job {name} holds {sorted(writes)} write")
    publish = flows["release.yml"]["jobs"]["publish"].get("permissions") or {}
    if publish.get("id-token") != "write" or publish.get("attestations") != "write":
        problems.append("release.yml: publish cannot sign the attestation")
    return problems


def reader_permission_violations(flows: dict[str, dict[Any, Any]]) -> list[str]:
    problems = []
    for file, flow in flows.items():
        for name, job in flow["jobs"].items():
            if not any(rel_env(s) for s in steps(job)):
                continue
            if (job.get("permissions") or {}).get("attestations") not in ("read", "write"):
                problems.append(f"{file}: record reader {name} cannot read attestations")
    return problems


def rel_env(step: dict[str, Any]) -> bool:
    return "RELEASE_RECORD_TOKEN" in (step.get("env") or {})


def flows() -> dict[str, dict[Any, Any]]:
    return {name: workflow(name) for name in ("ci.yml", "release.yml")}


def test_eko148_c_publish_attests_the_entry_before_pushing_it() -> None:
    assert attest_step_violations(workflow("release.yml")) == []


def test_eko148_c_only_publish_holds_oidc_and_attestation_write() -> None:
    assert write_permission_violations(flows()) == []


def test_eko148_c_every_record_reader_can_read_attestations() -> None:
    assert reader_permission_violations(flows()) == []


def _publish(flow: dict[Any, Any]) -> dict[str, Any]:
    job: dict[str, Any] = flow["jobs"]["publish"]
    return job


def _drop_attest(flow: dict[Any, Any]) -> None:
    _publish(flow)["steps"] = [
        s for s in steps(_publish(flow)) if "attest-build-provenance" not in str(s.get("uses"))
    ]


def _attest_after_push(flow: dict[Any, Any]) -> None:
    job = _publish(flow)
    attest = [s for s in steps(job) if "attest-build-provenance" in str(s.get("uses"))]
    job["steps"] = [s for s in steps(job) if s not in attest] + attest


def _attest_other_digest(flow: dict[Any, Any]) -> None:
    for s in steps(_publish(flow)):
        if "attest-build-provenance" in str(s.get("uses")):
            s["with"]["subject-digest"] = "sha256:" + "0" * 64


def _push_without_expect(flow: dict[Any, Any]) -> None:
    for s in steps(_publish(flow)):
        if "releases publish" in str(s.get("run", "")):
            s["run"] = s["run"].split(" --expect-digest")[0]


def _attest_skippable(flow: dict[Any, Any]) -> None:
    for s in steps(_publish(flow)):
        if "attest-build-provenance" in str(s.get("uses")):
            s["continue-on-error"] = True


ATTEST_PLANTS = {
    "no-attest-step": _drop_attest,
    "attest-after-push": _attest_after_push,
    "attest-another-digest": _attest_other_digest,
    "push-without-expected-digest": _push_without_expect,
    "attest-step-skippable": _attest_skippable,
}


@pytest.mark.parametrize("case_id", sorted(ATTEST_PLANTS))
def test_eko148_c_attest_check_fails_on_a_plant(case_id: str) -> None:
    flow = workflow("release.yml")
    ATTEST_PLANTS[case_id](flow)
    assert attest_step_violations(flow) != []


def test_eko148_c_write_check_fails_when_another_job_can_sign() -> None:
    planted = flows()
    planted["ci.yml"]["jobs"]["backend"]["permissions"]["id-token"] = "write"
    assert write_permission_violations(planted) != []
    planted = flows()
    planted["release.yml"]["permissions"] = {"contents": "read", "attestations": "write"}
    assert write_permission_violations(planted) != []


def test_eko148_c_write_check_fails_when_publish_cannot_sign() -> None:
    planted = flows()
    del planted["release.yml"]["jobs"]["publish"]["permissions"]["id-token"]
    assert write_permission_violations(planted) != []


@pytest.mark.parametrize("job", ["backend", "runtime", "runtime-checked"])
def test_eko148_c_reader_check_fails_when_a_ci_reader_loses_attestations_read(job: str) -> None:
    planted = flows()
    del planted["ci.yml"]["jobs"][job]["permissions"]["attestations"]
    assert reader_permission_violations(planted) != []
