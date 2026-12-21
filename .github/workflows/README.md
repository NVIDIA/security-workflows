# Reusable Workflows

Job-level surface (`workflow_call`). Each workflow declares its own `permissions:` and runs in an isolated job — this is the surface for CI security gates.
Inputs and defaults are documented inline in each workflow's `workflow_call` block; per-scan release status is in [`ROADMAP.md`](../../ROADMAP.md).

## Catalogue

| Workflow | Scan | Scanner |
|---|---|---|
| [`security-suite.yml`](security-suite.yml) | Opt-in set of the scans below | Fans out in parallel to the scans the caller enables |
| [`secret-scan-pulse.yml`](secret-scan-pulse.yml) | Secret | Pulse Secret Scanner — TruffleHog Enterprise, NVIDIA-licensed, Self-hosted runners only |
| [`vuln-scan-pulse-oss.yml`](vuln-scan-pulse-oss.yml) | Vulnerability (SCA) | Pulse OSS CLI reporting to nSpect over a Charon tunnel, NVIDIA-internal, Self-hosted runners only |
| [`malware-scan-pulse.yml`](malware-scan-pulse.yml) | Malware | Pulse Malware Service (ReversingLabs), which fetches the commit itself over a Charon tunnel, NVIDIA-internal, Self-hosted runners only |
| [`malware-file-scan-pulse.yml`](malware-file-scan-pulse.yml) | Malware (one file, e.g. a release artifact) | Pulse Malware Service (ReversingLabs) on a file the job uploads, over a Charon tunnel plus a direct S3 upload, NVIDIA-internal. Needs an nv-gha-runners label (OIDC → Vault for the `nvcr.io` scanner pull); `runs-on` is not checked |
| [`malware-image-scan-pulse.yml`](malware-image-scan-pulse.yml) | Malware (container image) | Pulse Malware Service (ReversingLabs), which pulls the image itself and scans each platform, over a Charon tunnel, NVIDIA-internal. Needs an nv-gha-runners label (OIDC → Vault for the `nvcr.io` scanner pull); `runs-on` is not checked |
| [`malware-oci-artifact-scan-pulse.yml`](malware-oci-artifact-scan-pulse.yml) | Malware (OCI artifact, e.g. a Helm chart or binary) | Pulse Malware Service (ReversingLabs), which pulls the artifact itself at the digest the Pulse Validation Service resolved and scans each platform, over a Charon tunnel, NVIDIA-internal. Needs an nv-gha-runners label (OIDC → Vault for the `nvcr.io` scanner pull); `runs-on` is not checked |
| [`container-scan-pulse.yml`](container-scan-pulse.yml) | Vulnerability, license and content checks (container image) | Pulse Container Scanner (pulse-cli with Anchore). The runner pulls the image and builds the SBOM, which reaches Anchore over a Charon tunnel; ProdSec's release policy is pinned in the workflow. NVIDIA-internal. Needs an nv-gha-runners label (OIDC → Vault for the `nvcr.io` scanner pull); `runs-on` is not checked |
| [`sast-scan-codeql.yml`](sast-scan-codeql.yml) | SAST | CodeQL (`github/codeql-action`, pinned inside the workflow) |

## Using a workflow

These rules apply to **every** workflow in this directory. Scan-specific details are under [Scans](#scans).

**1. Pin by commit SHA.** Reference each workflow by a 40-character commit SHA, per the [pin policy](../../README.md#pin-policy-per-surface).
Branch or tag references (`@main`, `@latest`) are not acceptable.

**2. Grant every permission the workflow declares.** A caller must grant *at least* what the reusable workflow declares, or the run fails at load time with `requesting '<scope>', but is only allowed '<scope>: none'`.
Copy the `permissions:` block from the scan's section — do not trim it to what looks necessary.

**3. Set `runs-on` to a real label.** Scans that reach NVIDIA-internal services (OIDC → Vault, `nvcr.io`) run **only** on self-hosted runners and need an `nv-gha-runners` label (e.g. `linux-amd64-cpu4`) — see the [runner label catalog](https://nv/gha-runner-labels) (NVIDIA-internal).
Scans with no internal dependency (CodeQL SAST) default to a GitHub-hosted runner and need no label. Each scan's section below states which applies.

**4. Onboard the repository first.** Runner access and repository-level expectations (Actions enabled, branch protection, `copy-pr-bot` for fork PRs) are in [Onboarding a repository](../../README.md#onboarding-a-repository).

### Caller skeleton

```yaml
# In a consumer's `.github/workflows/<your-name>.yml`:
on: [pull_request]

permissions:
  # copy from the scan's section below

jobs:
  scan:
    uses: NVIDIA/security-workflows/.github/workflows/<workflow>.yml@<COMMIT-SHA>
    with:
      # scan-specific inputs — see the workflow's `workflow_call` block
```

## Scans

### Security suite — [`security-suite.yml`](security-suite.yml)

One pinned reference that runs the scans you enable, each in its own job so they
run in parallel. Use it instead of one caller block per scan.

**Every scan is opt-in.** A suite call with no `enable-*` input runs nothing and
emits a warning — it does not fail, but it also does not mean anything, so set at
least one. Scans added to the suite in future releases will also default to off;
turning a default on is treated as a breaking change (see [Versioning](../../README.md#versioning)).

| Input | Enables | Notes |
|---|---|---|
| `enable-secret-scan` | [`secret-scan-pulse.yml`](secret-scan-pulse.yml) | Self-hosted `nv-gha-runners` and the Vault / Pulse variables required. |
| `enable-vuln-scan` | [`vuln-scan-pulse-oss.yml`](vuln-scan-pulse-oss.yml) | Needs self-hosted `nv-gha-runners`, the Vault / Pulse variables, and a Charon tenant granting the Pulse backends with the calling ref allowlisted. `nspect-id` is optional: without it the scan runs unregistered. |
| `enable-malware-scan` | [`malware-scan-pulse.yml`](malware-scan-pulse.yml) | Requires `nspect-id` (the repository's nSpect ID), self-hosted `nv-gha-runners`, the Vault, scanner-image, and Charon variables, and the calling ref and the scan's routes on the repository's Charon tenant. |
| `enable-sast-scan` | [`sast-scan-codeql.yml`](sast-scan-codeql.yml) | Requires `sast-languages` — accepted values are listed under [Accepted `languages` values](#accepted-languages-values) — and requires CodeQL Default setup to be **off**. Most repositories should stay on Default setup and leave this off. |

**Grant the union of every scan's permissions, not just the ones you enable.** GitHub
validates a caller against what the called workflow *declares*, before any `if:` is
evaluated, so a suite call that grants less fails at startup with
`The nested job '<scan>' is requesting '<scope>'` even when that scan is disabled:

```yaml
permissions:
  actions: read
  contents: read
  id-token: write
  security-events: write

jobs:
  security-scans:
    uses: NVIDIA/security-workflows/.github/workflows/security-suite.yml@<COMMIT-SHA>
    with:
      enable-secret-scan: true
      # Requires an nSpect registration — see the vulnerability and malware scan sections.
      # nspect-id carries no scan prefix: it identifies the repository, not one scan.
      # enable-vuln-scan: true
      # enable-malware-scan: true
      # nspect-id: ${{ vars.NSPECT_ID }}
      # Advanced-setup repositories only — leave off if you use CodeQL Default setup:
      # enable-sast-scan: true
      # sast-languages: '["actions"]'
      #
      # Optional category-prefixed overrides:
      # secret-failure-policy: strict
      # secret-runs-on: linux-amd64-cpu4
      # vuln-runs-on: linux-amd64-cpu4
      # vuln-scan-path: .
      # vuln-scan-mode: auto
      # vuln-build: true                          # Maven / Go
      # vuln-failure-policy: fail-on-vulnerability
      # vuln-registered-branch: main
      # vuln-sbom-name: <SBOM_NAME>               # several SBOM entries on that branch
      # vuln-inventory-writeback: true            # persistent scans only; needs vuln-sbom-name
      # vuln-upload-report: true
      # vuln-timeout-seconds: 1800
      # vuln-python-wheels-artifact: ''           # set with vuln-python-project
      # vuln-python-project: ''
      # vuln-detect-properties: '{}'              # typed JSON allowlist
      # vuln-show-console: false                  # redacted output only
      # vuln-debug-logging: false
      # malware-runs-on: linux-amd64-cpu4
      # malware-failure-policy: malicious-only
      # malware-upload-report: true
      # malware-timeout-minutes: 90
      # sast-runs-on: ubuntu-latest
      # sast-build-mode: autobuild
      # sast-queries: +security-and-quality
      # sast-config-file: .github/codeql/codeql.yml
      #
      # Runner for the preflight job, which is scheduled only to report an empty or
      # invalid selection. Set this if you cannot use GitHub-hosted runners:
      # suite-runs-on: linux-amd64-cpu4
```

Enabling a scan without the input it needs fails the suite with an explicit error rather
than starting a scan that cannot work — `enable-sast-scan` without `sast-languages`, or
`enable-malware-scan` without `nspect-id`. Every missing companion input is reported in
one run.

The suite does not expose the vulnerability scan's `ci_test_setup` input; it exists only
for this repository's own self-tests.

### Secret scan — [`secret-scan-pulse.yml`](secret-scan-pulse.yml)

CI enforcement lane. Runs the Pulse Secret Scanner container and publishes redacted SARIF to the repository Security tab.
The filesystem scan covers checked-out files, not Git history. Its shallow checkout avoids downloading unrelated branch histories.
The companion local-advisory lane is the `secret-scan-trufflehog`.
**pre-commit hook** (open-source [`trufflesecurity/trufflehog`](https://github.com/trufflesecurity/trufflehog)) declared in [`.pre-commit-hooks.yaml`](../../.pre-commit-hooks.yaml).

Scan-specific prerequisites:

- **Self-hosted runners only.** The job authenticates via OIDC → Vault and pulls the scanner image from `nvcr.io`; neither is reachable from GitHub-hosted runners.
- **Vault Actions variables** must be visible to the repository (`NV_VAULT_URL`, `NVCR_VAULT_*`). The scanner image is pinned by digest in the workflow.

Key inputs: `runs-on` (default `linux-amd64-cpu4`), `failure_policy` (`unverified` default — fail on verified secrets, warn on unverified; `strict` — fail on any finding; `all` — warn only).

```yaml
permissions:
  contents: read
  id-token: write          # OIDC → Vault → nvcr.io image pull
  security-events: write   # publish redacted SARIF to code scanning
  actions: read

jobs:
  secret-scan:
    uses: NVIDIA/security-workflows/.github/workflows/secret-scan-pulse.yml@<COMMIT-SHA>
    # Optional overrides — see the workflow file for the full interface:
    # with:
    #   runs-on: linux-amd64-cpu4   # nv-gha-runners label
    #   failure_policy: strict      # fail on any finding (default: unverified — fail verified, warn unverified)
```

### Vulnerability scan (SCA) — [`vuln-scan-pulse-oss.yml`](vuln-scan-pulse-oss.yml)

See the [vulnerability scan guide](../../docs/vuln-scan/README.md) for scan modes,
build preparation, Detect properties, diagnostics and validation limits.

Runs NVIDIA's **Pulse OSS scanner** against the dependency graph under `scan_path` and reports findings to the **nSpect** vulnerability backend, so they become findings of record rather than only CI output.
The scanner is pulled from `nvcr.io` and reaches nSpect through a Charon application tunnel on loopback. **Callers do not supply credentials.** The workflow uses GitHub OIDC for Charon access and to retrieve a registry credential from Vault for the image pull. That registry credential enters the job, but is not passed into the scanner container. The scanner image is **pinned by digest inside the workflow** (the approved `charon-stable` release), so a caller cannot substitute another image, and every run records the digest it executed in the job summary and the `scanner_image_digest` output. A scanner upgrade is a digest change in this repository. The container runs with no capabilities, cannot acquire any, and never sees your checkout: it is given a disposable copy, which is discarded when the job ends. The copy is writable, because Detect's language detectors generate metadata next to each project they find and a read-only tree turns those into scan failures.

Scan-specific prerequisites:

- **Self-hosted runners only.** OIDC → Vault, `nvcr.io`, and the Charon tunnel are all unreachable from GitHub-hosted runners.
- **nSpect registration, if you want findings of record.** Register the repository, set its ID as a repository variable `NSPECT_ID` (format `NSPECT-xxxx-xxxx`), and pass it as `nspect_id`; a malformed ID is refused. Leave it empty and the scan runs unregistered (`--no-nspect`): findings appear in the job but are not recorded against a registration, and the scan is rapid-only, because a persistent scan has no registration to write back to. The variable carries no scan prefix because an nSpect ID belongs to the repository, not to one scan — any future scan reporting to nSpect reads the same one.
- **Platform variables**, provisioned for the organization by the GitHub-First platform team: `NV_VAULT_URL`, `NVCR_VAULT_ROLE`, `NVCR_VAULT_JWT_PATH`, `NVCR_VAULT_NAMESPACE`, `NVCR_VAULT_SECRET_PATH`. A missing one is named by the preflight rather than surfacing as the Vault action's `Input required and not supplied: url`. The scanner image and the Charon tunnel settings belong to the workflow and are not caller-configurable.
- **Optional `VULN_SCAN_TUNNEL_CLIENT_VERSION`** pins the Teleport tunnel client to an approved bare semver. Leave it unset and the version is resolved from the Charon proxy; pinning is the supply-chain-safer choice. It is a variable rather than a secret because a client version is configuration — masking it would only remove it from the audit trail.
- **Trigger model**, identical to the secret scan: the workflow **rejects `pull_request` and `pull_request_target`**, so call it from `push`, `schedule`, or `workflow_dispatch`. Pull-request coverage comes from `copy-pr-bot`'s `pull-request/<n>` mirror branches, added to your `push` filter as the [pilot consumers already do](../../README.md#onboarding-a-repository).
- **Pull-request mirrors are RAPID-only.** On a `refs/heads/pull-request/*` ref, `scan_mode: auto` resolves to `rapid`, and `persistent` or `inventory_writeback: true` is refused; `registered_branch` can never name a mirror. A mirror carries pull-request content, so it must not create backend state, upload an SBOM, or write inventory. Persistent and write-back scans belong to the registered branch.
- **Charon tenant and ref allowlist.** Charon authorizes per tenant *and per ref*. Your repository needs a tenant granting the Pulse backends — `pulse-nspect`, `pulse-pms`, `pulse-pcsf`, `pulse-exception-tracker`, `pulse-blackduck`, `pulse-nvdataflow` — and every ref you scan from on its allowlist, including the `pull-request/*` mirrors if the scan is to gate pull requests. A missing backend or an unlisted ref surfaces as an opaque `HTTP 403` from inside the scanner, so get the tenant in place before debugging anything else.

Behaviours to know about before you point it at a path:

- **A symbolic link that points outside the checkout blocks the scan.** Anything under `scan_path` linking out of the scanned tree is refused, because it would smuggle unreviewed content into the container mount. A repository holding one cannot scan `.` until the link is removed or `scan_path` is narrowed around it.
- **`build: true` executes the repository's build logic.** Maven and Go resolve their dependency graphs only through a build, so the scanner runs that build inside its container, on a host network, with the job's OIDC request variables present. On a `pull-request/*` mirror that build logic comes from the pull request. `copy-pr-bot` mirrors only approved PRs with signed commits from org members or trustees, so this is reviewed rather than arbitrary content, and the container holds no capabilities and works on a disposable copy rather than your checkout — but an approving maintainer is the control, and under `build: true` that build may write anywhere inside the copy. **Prefer `build: true` on post-merge and scheduled runs**, and treat approving a PR that changes build files as approving code execution.
- **`registered_branch` is the branch reported to nSpect, whichever ref is scanned.** A `rapid` scan of a `pull-request/*` mirror still presents `registered_branch` to the backend, because the registration lookup is keyed on it and sending the mirror's name would not resolve. Rapid scans are stateless and record nothing, so this affects request metadata rather than findings of record — but do not read an nSpect branch as proof of which tree was scanned. A `persistent` scan is refused unless the checked-out ref really is `registered_branch`.
- **Local allowlisting in no-nSpect mode is TBD.** Local allowlisting is being explored and is not yet validated or supported by this reusable workflow. No-nSpect scans do not retrieve approved exceptions. The CLI may still apply rules found in repository allowlist files, which can affect filtered results and whether the job passes.

`failure_policy` decides only whether *findings* fail the job — the scan always produces the full report. `report-only` (default) warns; `fail-on-vulnerability` blocks on any finding. **Scanner, transport, and report-validation failures block under both**: a missing, malformed, or credential-bearing report is never a pass. The CLI always runs with `--no-fail` and the policy is applied to the validated report, so a non-zero scanner exit is always a failed scan — no finding message in the log can turn it into a pass. **Start on `report-only`** — turning on `fail-on-vulnerability` in an established repository blocks everything on day one over pre-existing findings. Triage first, then flip.

`scan_mode: auto` runs a full `persistent` scan only on `registered_branch` with an nSpect ID, and a stateless `rapid` scan everywhere else. The current CLI removes full-scan backend results after report retrieval when inventory write-back is off; the mode name does not guarantee retained results. Pass `rapid` explicitly where backend state is not wanted at all. Set `build: true` for **Maven** and **Go**, whose dependency graphs resolve only through a build.

Persistent scans set `detect.wait.for.results=true`; PR scans remain RAPID-only.
Snippet scanning and downloadable snippet-match reports are being validated and
will be added in a follow-up release. Binary and signature-only STATELESS modes
are not exposed. See the [scan guide](../../docs/vuln-scan/README.md).
A backend policy violation without reported findings, including a license-only
violation, is refused rather than passed; the enforcement contract above is unchanged.

Results are the run's job summary plus, with `upload_report: true`, a 3-day artifact. **SARIF publication is a follow-up**, so unlike the secret scan these findings do not appear under code scanning yet.

Key inputs: `nspect_id` (optional — empty runs unregistered), `runs-on` (default `linux-amd64-cpu4`), `registered_branch` (default `main`), `sbom_name` (optional — selects the registration when `registered_branch` has more than one SBOM entry; needs `nspect_id`, required with `inventory_writeback`), `scan_path` (default `.`), `scan_mode` (default `auto`), `build` (default `false`), `failure_policy` (default `report-only`), `inventory_writeback` (default `false`, persistent scans only), `upload_report` (default `false`), `timeout_seconds` (default `1800`, range 60–3600).

Optional controls, also forwarded by the suite under hyphenated `vuln-` names:

| Input | Default | Purpose / limits |
| --- | --- | --- |
| `python_wheels_artifact` | empty | Same-run artifact with all intended runtime wheels for Python 3.12 / Linux amd64. Requires `python_project`, `build: false` and the `registered_branch` ref, never a PR mirror. |
| `python_project` | empty | Installed distribution to inspect in the separate, offline-prepared runtime, read-only during scanning. `.pth` hooks are removed before checks; no native GPU build. |
| `detect_properties` | `{}` | Typed JSON allowlist. Cannot override workflow-owned settings or prepared-Python detector selection, root or project settings. |
| `show_console` | `false` | Redacted scanner console output with mandatory service-destination abstraction. |
| `debug_logging` | `false` | Pulse DEBUG logging; use with `show_console`. No raw diagnostic ZIP support or unmasking option. |

The guide contains the [wheel artifact example](../../docs/vuln-scan/README.md#python-projects)
and [supported property table](../../docs/vuln-scan/README.md#detect-property-allowlist).

Outputs: `resolved_mode`, `finding_count`, `scanner_exit_code`, `scanner_image_digest`.

```yaml
on:
  push:
    branches: [main]
  schedule:
    - cron: '17 4 * * 1'

permissions:
  contents: read
  id-token: write          # OIDC → Vault for the image pull, and → Charon for the scan

jobs:
  vulnerability-scan:
    uses: NVIDIA/security-workflows/.github/workflows/vuln-scan-pulse-oss.yml@<COMMIT-SHA>
    with:
      nspect_id: ${{ vars.NSPECT_ID }}
    # Optional overrides — see the workflow file for the full interface:
    #   runs-on: linux-amd64-cpu4       # nv-gha-runners label
    #   scan_path: services/api
    #   build: true                     # Maven / Go
    #   failure_policy: fail-on-vulnerability
    #   upload_report: true
```

### Malware scan — [`malware-scan-pulse.yml`](malware-scan-pulse.yml)

Asks NVIDIA's **Pulse Malware Service** to scan the calling run's commit with ReversingLabs. **Nothing is checked out**: the job sends only identifiers — the repository, commit SHA, nSpect ID, and tenant — through the production Charon application tunnel on loopback, and the service fetches that commit from GitHub itself. **GitHub OIDC is the only identity the scan presents**: Charon adds the service credential on its side, so no service account or backend token enters the job. Apart from tokens minted from OIDC, the job's only credential is the `nvcr.io` pull login, which it reads from Vault with its OIDC token. The scanner container runs with no capabilities and cannot acquire any.
The scan target is always `github.repository` at `github.sha`; no input can point the service at another repository, or at a commit already known to be clean.

Scan-specific prerequisites:

- **Self-hosted runners only.** OIDC → Vault, `nvcr.io`, and the Charon tunnel are all unreachable from GitHub-hosted runners.
- **nSpect registration.** Register the repository and set its ID as a repository variable `NSPECT_ID`, then pass it as `nspect_id`. The scanner accepts only the uppercase form, `NSPECT-XXXX-XXXX`, so the workflow refuses anything else before it pulls the image.
- **Platform variables**, provisioned for the organization by the GitHub-First platform team: `NV_VAULT_URL`, `NVCR_VAULT_ROLE`, `NVCR_VAULT_JWT_PATH`, `NVCR_VAULT_NAMESPACE`, `NVCR_VAULT_SECRET_PATH`. A missing one is named by the workflow rather than surfacing later as a Vault failure. The Charon tunnel settings are owned by the workflow, not read from variables: it fixes the production proxy, join token, application, and local port, so a caller cannot send the scan, or the job's OIDC token, through another proxy.
- **Scanner image pinned by digest inside the workflow** (the approved `2.1.0` release), so a caller cannot substitute another image, and every run records the digest it executed in the job summary and the `scanner_image_digest` output. Neither `MALWARE_SCAN_PULSE_IMAGE` nor `MALWARE_SCAN_PULSE_IMAGE_TAG` is read. A scanner upgrade is a digest change in this repository, so a new scanner release reaches callers as a new release of this workflow.
- **Optional `MALWARE_SCAN_TUNNEL_CLIENT_VERSION`** pins the Teleport tunnel client to an approved bare semver. Leave it unset and the version is resolved from the Charon proxy; pinning is the supply-chain-safer choice.
- **Trigger model**, identical to the secret scan: the workflow **rejects `pull_request` and `pull_request_target`**, so call it from `push`, `schedule`, or `workflow_dispatch`. Pull-request coverage comes from `copy-pr-bot`'s `pull-request/<n>` mirror branches, added to your `push` filter as the [pilot consumers already do](../../README.md#onboarding-a-repository).
- **Charon allowlist — refs *and* routes.** Charon authorizes per tenant, per ref, and per route, so the repository's tenant must list the calling ref and every nSpect and Pulse Malware Service route the scan uses. The scan-submission route is not in the set tenants are granted by default and needs platform approval. A ref or route the tenant does not list fails the scan; it never passes it. A tenant that does not list the copy-pr-bot mirror refs (`refs/heads/pull-request/*`) makes this scan a post-merge and scheduled gate rather than a merge gate.
- **The service must be able to read the repository.** It fetches the commit with its own GitHub access; a repository it cannot read fails the scan.

`failure_policy` decides only what a **SUSPICIOUS** verdict does: `strict` (default) blocks it, `malicious-only` reports it as a warning. **A MALICIOUS verdict blocks under both, and so does every scan that ends without a verdict** — a transport failure, timeout, scanner crash, FAILED scan, or a report that disagrees with the scanner's exit code is never a pass. The job log names the cause as a diagnostic category, and a sanitized copy of the scanner's output is printed and kept as a 3-day artifact: tokens, auth headers, cookies, and signed-URL credentials are redacted from it, and it is withheld entirely if anything credential-shaped survives. Prefer `strict`. `malicious-only` is a triage mode for repositories that must work through SUSPICIOUS results before they can gate on them, not a release gate: a release needs a CLEAN verdict, which only `strict` enforces.

A MALICIOUS verdict is a security event, not a flaky check: re-running the job scans the same commit again, so it is not a way to clear one. Escalate it to NVIDIA Product Security.

Every run scans the whole tree at the commit, not a diff; a commit the service has already scanned may be served from its cache.

`timeout_minutes` (default `60`, from 10 to 360) is the job timeout, and the scanner's report polling is derived from it: the sleep between attempts doubles from 2 seconds to a 120-second cap, and polling stops 5 minutes before the timeout, which leaves time for the steps around it. With the default, the scan waits up to about 54 minutes for its report. A scan that outlasts the budget fails as `timeout`, closed like every scan without a verdict, rather than as a cancelled job with no diagnostic. Raise it for repositories the service takes longer to scan.

Results are the job summary — verdict, flagged-item breakdown, allowlist and cache state, and the **Pulse scan ID**, the join key to the service's record of the scan — plus, with `upload_report: true`, the validated report as a 3-day artifact with the nSpect ID redacted. A report carrying anything credential-shaped is withheld from the artifact with a warning; the verdict is unaffected. Findings do not appear under code scanning.
The scanner image and the Charon tunnel are fixed in the workflow, but the runner and the Vault variables are still the *caller's*, so the service's record found by the Pulse scan ID — not the job's own verdict — is the record of account. The job summary and the `scanner_image_digest` output record the image digest each run used.

Key inputs: `nspect_id` (required), `runs-on` (default `linux-amd64-cpu4`), `failure_policy` (default `strict`), `upload_report` (default `false`), `timeout_minutes` (default `60`).
Outputs: `verdict`, `flagged_count`, `scanner_exit_code`, `scan_id`, `scanner_image_digest`.

```yaml
on:
  push:
    branches: [main]
  schedule:
    - cron: '23 4 * * 1'

permissions:
  id-token: write          # OIDC → Vault for the image pull, and → Charon for the scan

jobs:
  malware-scan:
    uses: NVIDIA/security-workflows/.github/workflows/malware-scan-pulse.yml@<COMMIT-SHA>
    with:
      nspect_id: ${{ vars.NSPECT_ID }}
    # Optional overrides — see the workflow file for the full interface:
    #   runs-on: linux-amd64-cpu4       # nv-gha-runners label
    #   failure_policy: malicious-only  # warn on SUSPICIOUS (default: strict — block it)
    #   upload_report: true
    #   timeout_minutes: 90             # job timeout; report polling is derived from it
```

### Malware file scan — [`malware-file-scan-pulse.yml`](malware-file-scan-pulse.yml)

Asks the Pulse Malware Service to scan **one file** with ReversingLabs: a file from the run's checkout, or one from an artifact that an earlier job in the same run uploaded, such as a release binary, wheel, or archive. The scanner sees that file alone, copied into a read-only directory. Symbolic links, directories, empty files, and paths that lead out of the checkout or the artifact are refused before anything is uploaded. nSpect and the service are reached through the production Charon tunnel, as for the source-code scan, but **the file's bytes go directly from the runner to the service's S3 bucket** through a presigned upload, which Charon does not carry. Files of 5 GB or more upload in parts.

The verdict is **bound to the file**: the job records the SHA-256 of the bytes it staged, the report must name the same hash, and the `file_sha256` output carries it, so a release job can check that it publishes what was scanned.

This scan is not part of the [security suite](#security-suite--security-suiteyml): it scans build output, so call it after the job that produces the file. Scan several files with a matrix over `file_path`.

Scan-specific prerequisites, on top of the [malware scan](#malware-scan--malware-scan-pulseyml)'s self-hosted runners, nSpect registration, platform variables, and trigger model:

- **Egress from the runner to the service's S3 bucket** (`*.s3.us-west-2.amazonaws.com`). Charon lists this upload as a direct-egress exclusion, so the runner network must allow it.
- **Charon routes.** The tenant must list the calling ref and the file-scan routes: nSpect's, and `POST /v4/initiate`, `POST /v4/complete`, and `GET /v4/report/*` on the Pulse Malware Service. The two write routes need a write-method exception approved for the environment. A missing route or ref fails the scan as `access-denied`.
- **Permissions:** `contents: read` for the checkout, and `id-token: write`.

`failure_policy`, the fail-closed handling of a scan without a verdict, the sanitized diagnostics, and `timeout_minutes` work as for the [malware scan](#malware-scan--malware-scan-pulseyml).

Key inputs: `nspect_id` and `file_path` (required), `artifact_name`, `runs-on` (default `linux-amd64-cpu4`; it must be an nv-gha-runners label, which the workflow does not check), `failure_policy` (default `strict`), `upload_report` (default `false`), `timeout_minutes` (default `60`).
Outputs: `verdict`, `flagged_count`, `scanner_exit_code`, `scan_id`, `scanner_image_digest`, `file_sha256`.
`ci_expected_verdict` exists only for this repository's own detection self-test; the workflow refuses it in any other repository.

```yaml
jobs:
  build:
    runs-on: linux-amd64-cpu4
    steps:
      - uses: actions/checkout@<COMMIT-SHA>
      - run: make dist                      # writes dist/tool-linux-amd64.tar.gz
      - uses: actions/upload-artifact@<COMMIT-SHA>
        with:
          name: release-binaries
          path: dist/

  malware-file-scan:
    needs: build
    permissions:
      contents: read
      id-token: write
    uses: NVIDIA/security-workflows/.github/workflows/malware-file-scan-pulse.yml@<COMMIT-SHA>
    with:
      nspect_id: ${{ vars.NSPECT_ID }}
      artifact_name: release-binaries
      file_path: tool-linux-amd64.tar.gz    # relative to the artifact root

  publish:
    needs: [build, malware-file-scan]       # publishes only after a passing scan
    runs-on: linux-amd64-cpu4
    steps:
      - uses: actions/download-artifact@<COMMIT-SHA>
        with:
          name: release-binaries
          path: dist/
      - name: Publish only the bytes that were scanned, and only if CLEAN
        env:
          VERDICT: ${{ needs.malware-file-scan.outputs.verdict }}
          SCANNED_SHA256: ${{ needs.malware-file-scan.outputs.file_sha256 }}
        run: |
          set -euo pipefail
          # Under failure_policy: malicious-only, a SUSPICIOUS verdict passes the scan job.
          if [ "$VERDICT" != CLEAN ]; then
            echo "::error::The scan verdict is ${VERDICT:-unavailable}, not CLEAN."
            exit 1
          fi
          actual="$(sha256sum dist/tool-linux-amd64.tar.gz | cut -d' ' -f1)"
          if [ -z "$SCANNED_SHA256" ] || [ "$actual" != "$SCANNED_SHA256" ]; then
            echo "::error::dist/tool-linux-amd64.tar.gz is not the file that was scanned."
            exit 1
          fi
          # ... publish dist/tool-linux-amd64.tar.gz
```

### Malware image scan — [`malware-image-scan-pulse.yml`](malware-image-scan-pulse.yml)

Asks the Pulse Malware Service to scan a **container image**. PCSF resolves the reference to one digest per platform, or to the one `platform` you request, and the service pulls and scans each digest itself, so the runner neither pulls the image nor needs registry credentials for it. Every call the runner makes goes through the production Charon tunnel. The image's verdict is the worst of its platforms: MALICIOUS if any platform is, then SUSPICIOUS, and CLEAN only when every platform the CLI submitted came back CLEAN with a report and a scan ID of its own. A platform that never reports fails the scan.

This scan is not part of the [security suite](#security-suite--security-suiteyml) either: the image must already be in a registry the service can pull from, so a release pushes to a staging location, scans it by digest, and promotes it only after the scan passes. Pass a **digest reference**: a tag is resolved when the scan runs and may name a different image by the time you publish. The `scanned_digests` output records the `platform@digest` pairs the verdict covers.

**The verdict covers what the service resolved when the scan ran, and the workflow does not compare it with `image_ref`.** Each report names a platform manifest digest, which matches an `@sha256:` digest in `image_ref` only for a single-platform image; for a multi-platform index, the platform digests cannot be traced back to the index without registry access. Promote exactly the digests in `scanned_digests`: the example below checks every platform digest of the image it promotes before promoting it.

Scan-specific prerequisites, on top of the [malware scan](#malware-scan--malware-scan-pulseyml)'s:

- **Charon routes.** The tenant must list the calling ref and the image-scan routes: nSpect's, `POST /v4/containerImage/scan` and `GET /v4/report/*` on the Pulse Malware Service, and `GET /health` and **`GET /api/v2/digest/**`** on PCSF. The recursive digest route is what a registry-qualified reference such as `ghcr.io/org/image` needs; a tenant granted only the single-segment `/api/v2/digest/*` is refused for it, and the scan fails as `access-denied`. The scan-submission route needs a write-method exception approved for the environment.
- **The service must be able to pull the image.** It pulls as its `svcsectool` service account, so a private image must grant that account pull access; an image it cannot pull fails the scan. Public images need nothing.
- **Permissions:** `id-token: write` only.

`failure_policy`, the fail-closed handling, the diagnostics, and `timeout_minutes` work as for the [file scan](#malware-file-scan--malware-file-scan-pulseyml).

Key inputs: `nspect_id` and `image_ref` (required), `platform` (default: every platform), `runs-on` (an nv-gha-runners label, as for the file scan), `failure_policy`, `upload_report`, `timeout_minutes`.
Outputs: `verdict`, `flagged_count`, `scanner_exit_code`, `scan_ids`, `scanned_digests`, `platform_count`, `scanner_image_digest`.
As in the file scan, `ci_expected_verdict` is for this repository's self-test only.

```yaml
jobs:
  build-and-push:
    # ... pushes the image to a staging location; outputs digest: sha256:<...>

  malware-image-scan:
    needs: build-and-push
    permissions:
      id-token: write
    uses: NVIDIA/security-workflows/.github/workflows/malware-image-scan-pulse.yml@<COMMIT-SHA>
    with:
      nspect_id: ${{ vars.NSPECT_ID }}
      image_ref: ghcr.io/<org>/<image>@${{ needs.build-and-push.outputs.digest }}
      # platform: linux/amd64             # default: every platform digest

  promote:
    needs: [build-and-push, malware-image-scan]   # promotes only after a passing scan
    runs-on: linux-amd64-cpu4
    steps:
      # ... log in to the staging registry
      - name: Promote only the platform digests that were scanned, and only if CLEAN
        env:
          VERDICT: ${{ needs.malware-image-scan.outputs.verdict }}
          IMAGE: ghcr.io/<org>/<image>@${{ needs.build-and-push.outputs.digest }}
          SCANNED: ${{ needs.malware-image-scan.outputs.scanned_digests }}
        run: |
          set -euo pipefail
          # Under failure_policy: malicious-only, a SUSPICIOUS verdict passes the scan job.
          if [ "$VERDICT" != CLEAN ]; then
            echo "::error::The scan verdict is ${VERDICT:-unavailable}, not CLEAN."
            exit 1
          fi
          # An index lists its platform manifests (attestation manifests have platform
          # "unknown"); a single-platform image is its own manifest.
          raw="$(docker buildx imagetools inspect --raw "$IMAGE")"
          digests="$(jq -r '.manifests[]? | select(.platform.os != "unknown") | .digest' <<<"$raw")"
          [ -n "$digests" ] || digests="${IMAGE##*@}"
          for digest in $digests; do
            case ",${SCANNED}," in
              *"@${digest},"*) ;;
              *) echo "::error::${digest} was not scanned (scanned: ${SCANNED})."; exit 1 ;;
            esac
          done
          # ... promote "$IMAGE" by digest
```

### Malware OCI artifact scan — [`malware-oci-artifact-scan-pulse.yml`](malware-oci-artifact-scan-pulse.yml)

Asks the Pulse Malware Service to scan an **OCI artifact** other than a container image: a Helm chart, an agent skill, a binary, or a package published to a registry. The Pulse Validation Service (PVS) verifies the reference, identifies the artifact, and resolves it to a manifest digest; the service then pulls and scans that digest itself, so the runner neither pulls the artifact nor needs registry credentials for it. Every call the runner makes goes through the production Charon tunnel. A multi-platform artifact, such as a binary published for several operating systems, is scanned once per platform, or only for the `platform` you request, and its verdict is the worst of its reports, as for the image scan. A container image is refused as `container-image`; scan it with the [image scan](#malware-image-scan--malware-image-scan-pulseyml).

The verdict is **bound to the digest PVS resolved**, which the `resolved_digest` output carries. When `oci_reference` names an `@sha256:` digest, the scan fails as `digest-mismatch` unless PVS resolved exactly that digest. Pass a digest reference and promote by `resolved_digest`: a tag is resolved when the scan runs and may name a different artifact by the time you publish.

Like the image scan, this scan is not part of the [security suite](#security-suite--security-suiteyml): the artifact must already be in a registry the service can pull from, so a release pushes it to a staging location, scans it by digest, and promotes it only after the scan passes.

Scan-specific prerequisites, on top of the [malware scan](#malware-scan--malware-scan-pulseyml)'s:

- **Charon routes.** The tenant must list the calling ref and the artifact-scan routes: nSpect's, `POST /v1/artifacts/validate` on PVS, and `POST /v1/artifact/scan` and `GET /v4/report/*` on the Pulse Malware Service. Both `POST` routes need a write-method exception approved for the environment. A missing route or ref fails the scan as `access-denied`.
- **Pulse must be able to pull the artifact.** PVS and the service read it with Pulse's own registry credentials, so a private artifact must grant Pulse's service account pull access, as for the image scan. Public artifacts need nothing.
- **Permissions:** `id-token: write` only.

`failure_policy`, the fail-closed handling, the diagnostics, and `timeout_minutes` work as for the [file scan](#malware-file-scan--malware-file-scan-pulseyml).

Key inputs: `nspect_id` and `oci_reference` (required; an `oci://` prefix is accepted), `platform` (default: every platform), `runs-on` (an nv-gha-runners label, as for the file scan), `failure_policy`, `upload_report`, `timeout_minutes`.
Outputs: `verdict`, `flagged_count`, `scanner_exit_code`, `scan_ids`, `resolved_digest`, `artifact_type`, `scanned_platforms`, `report_count`, `scanner_image_digest`.

```yaml
jobs:
  package-and-push:
    # ... pushes the chart to a staging location; outputs digest: sha256:<...>

  malware-oci-artifact-scan:
    needs: package-and-push
    permissions:
      id-token: write
    uses: NVIDIA/security-workflows/.github/workflows/malware-oci-artifact-scan-pulse.yml@<COMMIT-SHA>
    with:
      nspect_id: ${{ vars.NSPECT_ID }}
      oci_reference: ghcr.io/<org>/charts/<chart>@${{ needs.package-and-push.outputs.digest }}
      # platform: linux/amd64             # default: every platform the artifact offers

  promote:
    needs: [package-and-push, malware-oci-artifact-scan]   # promotes only after a passing scan
    runs-on: linux-amd64-cpu4
    steps:
      # ... log in to the staging and release registries
      - name: Promote only the digest that was scanned, and only if CLEAN
        env:
          VERDICT: ${{ needs.malware-oci-artifact-scan.outputs.verdict }}
          SCANNED: ${{ needs.malware-oci-artifact-scan.outputs.resolved_digest }}
          PUSHED: ${{ needs.package-and-push.outputs.digest }}
        run: |
          set -euo pipefail
          # Under failure_policy: malicious-only, a SUSPICIOUS verdict passes the scan job.
          if [ "$VERDICT" != CLEAN ]; then
            echo "::error::The scan verdict is ${VERDICT:-unavailable}, not CLEAN."
            exit 1
          fi
          if [ "$SCANNED" != "$PUSHED" ]; then
            echo "::error::${PUSHED} is not the digest that was scanned (${SCANNED:-none})."
            exit 1
          fi
          # ... promote ghcr.io/<org>/charts/<chart>@${SCANNED}
```

### Container scan — [`container-scan-pulse.yml`](container-scan-pulse.yml)

Scans a **container image** with the Pulse Container Scanner: OSS vulnerabilities, licenses, an SBOM, and ProdSec's global content checks (for example a `.git` directory or internal URLs left in the image). The scanner covers one platform per run, so the workflow runs one job per entry in `platforms` and the `pulse-container` job aggregates them; require that job's check, not the per-platform ones. Unlike the [malware image scan](#malware-image-scan--malware-image-scan-pulseyml), **the runner pulls the image** and builds the SBOM itself, then imports it into Anchore through the production Charon tunnel; a digest Anchore already holds is not rebuilt. Malware is out of scope here: run the malware image scan on the same digests.

**The policy is ProdSec's, and callers cannot replace it.** ProdSec's `prodsec_approved_release_policy.json` (blocks anything above medium severity) is embedded in the workflow, pinned by SHA-256, and applied to every scan with ProdSec's global VEX merged in. A result stands only where the scanner's exit code, its message and its reports agree:

| Result | Meaning | Blocks |
|---|---|---|
| `success` | The policy passed (or only warned) and the content checks passed | No |
| `policy-failure` | A finding the policy stops on, such as a High or Critical vulnerability | Yes, unless `failure_policy: report-vulnerabilities` |
| `content-check-failure` | ProdSec's global content checks failed | Always |
| `infrastructure-failure` | Anything else: the scan did not complete, its reports do not add up, or Anchore reports it could not complete an evaluation (`evaluation-error`) | Always |

`report-vulnerabilities` is for onboarding; a release gate uses the default `strict`.

**`image_ref` is a tag.** Digest references are refused: the scanner imports an image Anchore has not analysed only by tag, and refuses a tag combined with a digest. The tag is resolved when the scan runs, so a release promotes the `platform@digest` pairs in `scanned_digests` after checking them against the digests it built.

Scan-specific prerequisites:

- **Charon routes.** The tenant must list the calling ref and grant nSpect's ID lookup and the `pulse-anchore` routes, including the import and policy-upload `POST` routes, which need a Tier C write exception. Charon serves the Anchore backend only to `push` and `workflow_dispatch`, so the workflow refuses every other event, `schedule` and `pull_request` included. Limit `pulse-anchore` to the refs that publish images, such as `refs/heads/main` and release tags, with the tenant's `backend_allowed_refs`, so that copy-pr-bot mirror branches cannot import SBOMs.
- **Read access to the image.** For `ghcr.io`, the job's GitHub token is used; grant `packages: read`. For another private registry, pass `registry` with the `registry_username` and `registry_password` secrets, and use a short-lived credential. The credentials reach only the scanner on the runner, never Anchore.
- **Disk.** The runner pulls every layer of the platform it scans; size the runner for the image.
- **Permissions:** `id-token: write` and `packages: read`.

Charon mode applies ProdSec's global VEX and vendor VEX, but not Exception Tracker digest VEX, VEXStream's in-triage VEX, or approved-parent VEX, and it does not write results to nSpect. An image can therefore fail here and pass in a GitLab pipeline.

Key inputs: `nspect_id` and `image_ref` (required; a tag), `platforms` (JSON array, default `["linux/amd64"]`, at most 8), `failure_policy` (`strict` or `report-vulnerabilities`), `registry`, `upload_report`, `timeout_minutes` (per platform), `runs-on`.
Outputs: `scan_result`, `results` (one JSON record per platform), `scanned_digests`, `platform_count`, `scanner_image_digest`.
`ci_expected_result` is for this repository's self-test only.

```yaml
jobs:
  build-and-push:
    # ... pushes the image to a staging tag; outputs tag and digest: sha256:<...>

  container-scan:
    needs: build-and-push
    permissions:
      id-token: write
      packages: read
    uses: NVIDIA/security-workflows/.github/workflows/container-scan-pulse.yml@<COMMIT-SHA>
    with:
      nspect_id: ${{ vars.NSPECT_ID }}
      image_ref: ghcr.io/<org>/<image>:${{ needs.build-and-push.outputs.tag }}
      platforms: '["linux/amd64","linux/arm64/v8"]'

  # promote: needs [build-and-push, container-scan, malware-image-scan], as in the
  # malware image scan example, checking the platform digests against scanned_digests.
```

### SAST — [`sast-scan-codeql.yml`](sast-scan-codeql.yml)

**Choose the right delivery model first.** CodeQL is native to GitHub, so the baseline for most repositories is **Default setup applied via an org/enterprise Security Configuration** — zero YAML in the repo, GitHub-managed CodeQL upgrades, auto-applied to current and future repos.

| Model | Use for | How |
|---|---|---|
| **Default setup** (Security Configuration) | The vast majority of repos | Org/enterprise owner enables it centrally; no file in the repo |
| **This reusable workflow** | Repos needing path filters, a non-default query suite, or a centrally-pinned action | Add a caller (below) |
| **Standalone advanced** | Rare repos with a bespoke, non-generalizable build | Repo-local `codeql.yml` |

Use `sast-scan-codeql.yml` only when you actually need the customization. If you don't, use Default setup.

Scan-specific prerequisites:

- **Licensing.** Public repos get code scanning free. Private/internal repos require GitHub Advanced Security (Code Security).
- **Default setup must not cover the same languages.** Default setup and this workflow both publish the `/language:<lang>` SARIF category, so any language covered by both makes the two uploads collide. Default setup covering *other* languages is fine and common — this repository runs exactly that way, with an org Security Configuration analyzing `python` while the self-test analyzes `actions`.
- **Runner toolchain.** `build-mode: none` needs no toolchain. `build-mode: autobuild` needs the language's build tools.
- **This workflow never fails a pull request.** It publishes findings to code scanning and always exits 0 — there is no `failure_policy` equivalent, unlike [`secret-scan-pulse.yml`](secret-scan-pulse.yml). Enabling it buys visibility, not a merge gate. Gating is a separate, repository-side decision: configure it through code-scanning alert rules and branch protection once the backlog is triaged. Plan the rollout that way deliberately — turning enforcement on fleet-wide on day one lights every repo red.
- **`queries` defaults to `security-extended`, which is broader than Default setup's `default` suite.** Expect a larger initial backlog than an equivalent Default-setup repo, and name a triage owner before enabling. Pass `queries: default` to match Default setup's volume.
- **GHCR-hosted query `packs` are not usable.** The workflow does not declare `packages: read` and a called workflow's token cannot exceed what it declares, so granting the scope in the caller has no effect.

Key inputs: `languages` (required, JSON array — one matrix leg per entry), `runs-on` (default `ubuntu-latest`), `build-mode` (default `none`), `resolve-runs-on` (default `ubuntu-latest`), `queries` (default `security-extended`), `packs`, `config-file`.

#### Accepted `languages` values

`languages` takes CodeQL's supported languages. Anything else fails validation before any scan starts.

| Value | Covers | Buildless (`none`) | Resolved mode by default |
|---|---|---|---|
| `actions` | GitHub Actions workflows | yes | `none` |
| `c-cpp` | C, C++ | yes | `none` |
| `csharp` | C# | yes | `none` |
| `go` | Go | **no** | `autobuild` |
| `java-kotlin` | Java, Kotlin | Java only — **Kotlin needs a build** | `none` |
| `javascript-typescript` | JavaScript, TypeScript | yes | `none` |
| `python` | Python | yes | `none` |
| `ruby` | Ruby | yes | `none` |
| `rust` | Rust | yes — **only** `none` | `none` |
| `swift` | Swift | **no** (and macOS runners only) | `autobuild` |

**You do not have to work this table out yourself.** The workflow resolves a build mode per language, mirroring what GitHub Default setup picks,
so languages with incompatible requirements can be combined in one call: `'["go","rust"]'` is valid even though Go rejects `none` and Rust accepts
nothing else. Each substitution is reported as a notice in the job log, and the resolved matrix is written to the job summary.

`build-mode` sets your *preference*, applied wherever the language supports it. For exact control, use the object form of an entry:

```yaml
sast-languages: '[{"language":"c-cpp","build-mode":"autobuild"},{"language":"swift","runs-on":"macos-14"},"rust"]'
```

An explicit per-language `build-mode` that CodeQL does not support is an error, not a silent substitution — the run fails in the resolver with the offending
pair named, before any analysis starts. `manual` is rejected everywhere: a reusable workflow cannot carry repo-specific build steps.

Two coverage gaps to plan around:

- **No shell analyzer.** CodeQL cannot analyze Bash or other shell. Cover shell with a linter such as [`shellcheck`](https://www.shellcheck.net/), typically at pre-commit.
- **No CUDA analyzer.** The `c-cpp` extractor does not understand CUDA, so `.cu` / `.cuh` device code is not analyzed. A CUDA-heavy repository pays full C/C++ extraction cost for coverage of its host-side translation units only — measure that trade before enabling `c-cpp`.

Every entry is its own matrix leg, so scan cost scales with the list. Start with the languages carrying the most risk, then widen once you have a runtime and alert-volume baseline.

```yaml
permissions:
  contents: read
  security-events: write
  actions: read

jobs:
  codeql:
    uses: NVIDIA/security-workflows/.github/workflows/sast-scan-codeql.yml@<COMMIT-SHA>
    with:
      languages: '["actions"]'
```

## Adding a workflow

1. Land the file as `<scan>-<tool>.yml` in this directory.
2. Add a row to the [Catalogue](#catalogue).
3. Add a section under [Scans](#scans) with **only** what is specific to that scan — prerequisites, key inputs, permissions block, and a minimal caller snippet. Do not restate the rules in [Using a workflow](#using-a-workflow).
4. Update [`ROADMAP.md`](../../ROADMAP.md) and add a bullet under `[Unreleased]` in [`CHANGELOG.md`](../../CHANGELOG.md).
5. Update the top-level [`README.md`](../../README.md) only if the canonical usage pattern changes.
