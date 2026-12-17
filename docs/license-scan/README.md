# License scan (Pulse)

[`license-scan-pulse.yml`](../../.github/workflows/license-scan-pulse.yml) tells maintainers whether a
change brings open-source packages whose licenses nSpect has not approved. It scans the tree with
Pulse (Black Duck), decides each package against nSpect, and reports one verdict:

| Verdict | Meaning | Job result |
| --- | --- | --- |
| `ALLOW` | Every package is low risk or already approved, and the scan had no gaps. | Passes |
| `REVIEW_REQUIRED` | At least one package needs OSRB review, or the scanner left a gap. | Passes with a warning under `report-only`; fails under `fail-on-review-required` |
| `ERROR` | The scan, its analysis or an nSpect call did not complete. Nothing was allowed. | Always fails |

> **Release status: not yet run live, and not part of `security-suite.yml`.** The step scripts are
> covered by contract tests in `ci.yml`. A full scan on pull-request mirrors departs from the suite's
> RAPID-only rule for mirrors and needs Pulse (Black Duck capacity) and ProdSec agreement first.

## When it runs

Only on `push`, and only on these refs:

- `refs/heads/pull-request/<N>`, the copy-pr-bot mirror of a pull request.
- The branch registered in nSpect (`registered_branch`, default `main`).

It refuses `pull_request`, `pull_request_target` and `issue_comment`. The job scans contributor
content, so its OIDC token must carry the mirror ref, never the default branch.

One scan runs per ref at a time. A newer push waits and replaces any older run still waiting. A
running scan is never cancelled, because Pulse removes its temporary Black Duck project only when the
scan ends by itself.

## Calling it

```yaml
name: License scan
on:
  push:
    branches: [main, "pull-request/[0-9]+"]
permissions: {}
jobs:
  license-scan:
    permissions:
      contents: read
      id-token: write
    uses: NVIDIA/security-workflows/.github/workflows/license-scan-pulse.yml@<commit-sha>  # vX.Y.Z
    with:
      nspect_id: ${{ vars.NSPECT_ID }}
      program_version: ${{ vars.NSPECT_PROGRAM_VERSION }}
```

| Input | Default | Meaning |
| --- | --- | --- |
| `nspect_id` | required | nSpect ID of the calling repository. |
| `program_version` | required | nSpect program version name the repository is registered under. |
| `registered_branch` | `main` | Branch registered in nSpect. Its approvals are reused. |
| `sbom_name` | empty | SBOM name of the registration, when it has one. |
| `source_pointer` | `ssh://git@github.com/<owner>/<repo>.git` | Repository URL as registered in nSpect. The `https://` form is also accepted. It must name the calling repository. |
| `scan_path` | `.` | Directory to scan, inside the repository. |
| `snippet_report` | `false` | Also export Pulse's snippet matches and check them against the SBOM. See [Limits](#limits). |
| `environment` | `prod` | `prod` or `stage`. The Charon endpoints are fixed in the workflow. |
| `failure_policy` | `report-only` | `report-only` or `fail-on-review-required`. |
| `timeout_seconds` | `1800` | Pulse scan timeout, 60 to 2400. |
| `runs-on` | `linux-amd64-cpu4` | An nv-gha-runners label. |

Outputs: `verdict`, `needs_review` (count) and `bundle_artifact` (artifact name).

### Prerequisites

- The repository is registered in nSpect for `registered_branch`, as for the vulnerability scan.
- The repository variables the vulnerability scan uses for the scanner image pull: `NV_VAULT_URL`,
  `NVCR_VAULT_ROLE`, `NVCR_VAULT_JWT_PATH`, `NVCR_VAULT_NAMESPACE`, `NVCR_VAULT_SECRET_PATH`.
- The repository's Charon grant covers, **on the mirror refs as well as the registered branch**:
  the Pulse routes the vulnerability scan's full mode uses, `GET` on nSpect's `repos/osrb`, and
  `POST` on nSpect's `osrb/license-classifications`.

## How the verdict is reached

1. **Scan.** Pulse runs with `--no-override --no-build --sbom` and snippet matching on. Nothing is
   written to nSpect, and no build tool runs on the scanned tree. Pulse removes the temporary Black
   Duck project after the SBOM export.
2. **Confirm the analysis.** Detect's detailed status must show that every engine succeeded and that
   the signature (snippet) scan ran. A scanner exit of 0 with an SBOM is not enough. An unconfirmed
   analysis ends as `ERROR`, and no findings bundle is computed from it.
3. **Build the findings bundle.** Each SBOM component with a usable name, version and license
   becomes a package. A component without them is a scanner gap, never a package.
4. **Decide.** The same code as `/osrb-review` ([how it decides](../osrb-review/README.md#how-osrb-review-decides-what-needs-review)):
   low risk by nSpect's license classification, already approved on the registered branch, or needing
   OSRB review. A contract test keeps the two workflows' decision code identical.
5. **Report.** The job summary shows the verdict, the counts, the packages that need review, the
   scanner gaps and whether the registered branch's approvals were found.

Scanner gaps keep the verdict from `ALLOW`. A missing registered-branch inventory is not an error: it
means no approvals to reuse, and the summary says so, because a wrong `nspect_id`, `program_version`
or `source_pointer` looks the same.

## The findings bundle

The job uploads `license-findings-<head12>-<run>-<attempt>` (30 days) with `findings.json` and the
decision. [`/osrb-review`](../osrb-review/README.md) takes its findings from this artifact.

```json
{
  "schema_version": 1,
  "repository": "<owner>/<repo>",
  "pr": 123,
  "head_sha": "<40-hex>",
  "source": "pulse-sbom",
  "status": "COMPUTED",
  "packages": [{"name": "…", "version": "…", "licenses": ["…"], "purl": "pkg:…"}],
  "unresolved": ["missing_package_identity_or_license"],
  "coverage": {"build": false, "snippet_matching": true, "snippet_export": null},
  "provenance": {"workflow_ref": "…", "workflow_sha": "…", "ref": "refs/heads/pull-request/123", "run_id": 0, "run_attempt": 1}
}
```

A bundle whose `status` is not `COMPUTED` carries no packages. The `provenance` block is what the job
recorded about itself; a consumer must still confirm the run, ref and head through the GitHub API.

## Security model

- **The scanned tree is untrusted.** The scanner container gets no capabilities, cannot gain any, and
  mounts only a throwaway copy of the tree. No build tool runs.
- **The scanner holds the job's OIDC request credentials**, as in the vulnerability scan: Pulse needs
  them to reach Charon. They carry the mirror ref, so Charon grants only what the repository's
  tenant allows for mirrors. This is why the scan never runs on a default-branch token.
- **Only regular files leave the container.** A symlink or directory left under an expected name is
  dropped before any step on the runner reads it.
- **Registry credentials stay out of the job environment.** They are step outputs read by the login
  step only, and the login is removed before the scan starts.
- **The scanner image is pinned by digest**, to the same release as the vulnerability scan. A
  contract test keeps the two pins equal.
- **Scanned names are never rendered as markup.** Package names and licenses appear in code spans.

## Limits

- **No build.** Dependencies that only a build resolves are not listed. An `ALLOW` covers what the
  scanner could see without building.
- **Snippet export is off by default.** With `snippet_report: true` the job also exports Pulse's
  snippet matches and treats a match that is not ignored and not covered by an SBOM package as a
  scanner gap. Leave it off until the pinned scanner release exports snippets reliably.
- **License text without a package is not detected.** Black Duck misses files that carry only an
  `SPDX-License-Identifier`. A text scanner (ScanCode) is not part of this workflow yet.
- **A failed or interrupted scan can leave its temporary Black Duck project behind.** The project
  name, `GHF-License-<run>-<attempt>`, is in the job summary so it can be found and removed.
