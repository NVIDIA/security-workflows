| [Contributing](CONTRIBUTING.md) | [Security](SECURITY.md) | [Support](SUPPORT.md) | [Governance](GOVERNANCE.md) | [Maintainers](MAINTAINERS.md) | [Changelog](CHANGELOG.md) | [Third-Party Notices](THIRD_PARTY_NOTICES.md) |
|-|-|-|-|-|-|-|

# NVIDIA Security Workflows

Centrally maintained, reusable GitHub Actions workflows for the security-compliance scans rolled out by the NVIDIA GitHub-First initiative.

This repository is the single source of truth for the security-compliance machinery that powers pre-merge and pre-release security scanning across NVIDIA's GitHub repositories. It publishes two artifact types: **reusable GitHub Actions workflows** (`workflow_call`) under [`.github/workflows/`](.github/workflows/README.md) for job-level server-side enforcement, and **pre-commit hooks** declared in [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml) and catalogued in [`hooks/`](hooks/README.md) for local-advisory checks on the developer's machine. Both surfaces are pinned per the [surface-specific policy below](#pin-policy-per-surface).

Pre-commit and CI are complementary, not alternatives: pre-commit is local-advisory (best-effort, optimized for developer experience) and CI is server-side enforcement (authoritative, fail-closed). The CI surface is a reusable workflow (declared `permissions:`, isolated job) — the preferred shape for security gates. A scan category may ship the CI workflow, the pre-commit hook, or both, depending on whether it fits the <10s local-execution budget.

The repository covers six scan categories:

- [Secret scanning](#secret-scanning)
- [License scanning](#license-scanning)
- [Vulnerability scanning](#vulnerability-scanning)
- [Malware scanning](#malware-scanning)
- [Static Application Security Testing (SAST)](#static-application-security-testing-sast)
- [GuardWords scanning](#guardwords-scanning)

This repository focuses on the reusable security workflow surface for NVIDIA repositories. Project support, governance, and release rules are documented in the linked repository policy files above.

## Overview

The goal of this repository is to give every NVIDIA repository a consistent, audit-ready security-scan surface without forcing each team to reinvent it. By consuming reusable workflows from one central location, downstream repositories inherit the policy, telemetry, and runner-isolation choices that are made once at the org level and reviewed by NVIDIA Product Security (ProdSec).

Workflows in this repository are designed around a few shared principles:

- **One contract per scan.** Each scan category is exposed as a reusable workflow with a stable `workflow_call` interface; malware has one per target: the commit, a file, and a container image. Callers depend on the interface, not the implementation underneath. Repositories that want several scans behind one pinned reference can use the `security-suite.yml` aggregate, which fans out in parallel to the scans the caller explicitly enables; its full contract is in the [workflow catalogue](.github/workflows/README.md).
- **Self-hosted runners required for internal-service scans.** Workflows that use NVIDIA-internal services — Vault (OIDC) and `nvcr.io` scanner images, e.g. the Pulse secret scan — run **only** on `nv-gha-runners`; those services are unreachable from GitHub-hosted runners. Workflows with no such dependency (e.g. CodeQL SAST) may run on GitHub-hosted runners.
- **Fail-closed by default.** A finding blocks the merge unless an explicit, documented exception applies. **Documented exception — CodeQL SAST:** [`sast-scan-codeql.yml`](.github/workflows/sast-scan-codeql.yml) publishes findings to code scanning and always exits 0. CodeQL results are gated through code-scanning alert rules and branch protection rather than a workflow exit code, so enforcement for that scan is a repository-side setting, not an input.
- **Audit-ready output.** Each run emits a structured audit record for downstream compliance roll-up.
- **Compose, don't reimplement.** Workflows here orchestrate lower-level building blocks — upstream scanner actions (pinned by SHA inside each workflow) and, where appropriate, vetted internal actions — rather than re-implementing scanner integrations. The version, default args, and fail policy of each scan are owned in this repository so that every consumer inherits one audited contract.

The six scan categories below are the in-scope surface for this repository. Specific tool selections are made per scan in coordination with ProdSec and may evolve; the `workflow_call` interface is the stable contract for consumers.

### Secret scanning

Detects credentials, API keys, tokens, and other sensitive material introduced in a pull request before they merge. Runs on the diff for performance and on full-repo for periodic baseline sweeps.

The CI surface is `secret-scan-pulse`, which runs NVIDIA's licensed TruffleHog Enterprise (Pulse Secret Scanner) on `nv-gha-runners`. Each run publishes redacted findings to the repository Security tab (maintainers only); raw scanner output is not written to the job log. Local pre-commit checks use `secret-scan-trufflehog`, built on the open-source [`trufflesecurity/trufflehog`](https://github.com/trufflesecurity/trufflehog) CLI. See the [workflow catalogue](.github/workflows/README.md) for the CI interface and the [hook catalogue](hooks/README.md) for the hook.

### License scanning

Verifies that source files carry approved license headers and that direct and transitive dependencies use licenses compatible with NVIDIA's open-source distribution policy.

### Vulnerability scanning

Identifies known vulnerabilities (CVEs) and risky packages in third-party dependencies pulled in by the repository, across supported language ecosystems. Sometimes referred to as Software Composition Analysis (SCA).

The CI surface is `vuln-scan-pulse-oss`, which runs NVIDIA's Pulse OSS scanner on `nv-gha-runners` and reports to the nSpect vulnerability backend, so findings become records of account rather than only CI output. The scanner image is pinned by digest inside the workflow and reaches nSpect over a loopback tunnel; GitHub OIDC is the only identity presented. It is a post-merge and scheduled gate today — pull-request coverage depends on a platform-side change described in the [workflow catalogue](.github/workflows/README.md#vulnerability-scan-sca--vuln-scan-pulse-ossyml), which also covers the interface and the `report-only` → `fail-on-vulnerability` rollout.

For a built container image, [`container-scan-pulse`](.github/workflows/README.md#container-scan--container-scan-pulseyml) runs the Pulse Container Scanner on each platform and gates on ProdSec's release policy, which is pinned in the workflow. It runs after the job that pushes the image, outside the security suite, and returns the platform digests it covered.

### Malware scanning

Inspects committed and incoming files for malicious binaries, packers, droppers, and known indicators of compromise. Targeted at repositories that ingest binaries, models, or other non-source artifacts.

The CI surface for a commit is `malware-scan-pulse`, which asks NVIDIA's Pulse Malware Service to scan the run's commit with ReversingLabs. Nothing is checked out: the service fetches the commit itself, and the target is always the run's own repository and commit, so a caller cannot redirect the scan. It runs on `nv-gha-runners` with its scanner image pinned by digest inside the workflow, reaches the service over the production Charon tunnel on loopback, and presents GitHub OIDC to it as its only identity. A MALICIOUS verdict always blocks, SUSPICIOUS blocks by default, and a scan that ends without a verdict never passes. It gates merges only where the repository's Charon tenant lists the copy-pr-bot mirror refs, and is otherwise a post-merge and scheduled gate; the [workflow catalogue](.github/workflows/README.md#malware-scan--malware-scan-pulseyml) covers that and the other Charon requirements, along with the interface.

For what a repository ships, [`malware-file-scan-pulse`](.github/workflows/README.md#malware-file-scan--malware-file-scan-pulseyml) scans one file, such as a release archive, [`malware-image-scan-pulse`](.github/workflows/README.md#malware-image-scan--malware-image-scan-pulseyml) scans a container image per platform digest, and [`malware-oci-artifact-scan-pulse`](.github/workflows/README.md#malware-oci-artifact-scan--malware-oci-artifact-scan-pulseyml) scans an OCI artifact, such as a Helm chart or a binary published to a registry. All three run after the job that builds the artifact, outside the security suite, and tie their verdict to what was scanned: the file's SHA-256, the platform digests the service resolved, and the artifact digest the Pulse Validation Service resolved, which a release then promotes.

### Static Application Security Testing (SAST)

Performs static code analysis to surface security defects in first-party source code (e.g. injection, unsafe deserialization, weak cryptographic primitives).

### GuardWords scanning

Flags terminology and content that conflicts with NVIDIA brand, legal, or inclusivity guidance.

The pre-commit surface is `guardwords-scan-code-scanning`, which sends the staged diff to NVIDIA's internal code-scanning service. It is for NVIDIA employees only and skips with a notice for everyone else. There is no GuardWords CI workflow yet. See the [GuardWords hook guide](hooks/guardwords/README.md).

## Example

The expected consumption pattern for each surface is shown below. See [Pin policy per surface](#pin-policy-per-surface) for the recommended pin in each context (a 40-character commit SHA on both surfaces; pre-commit pins carry the release tag in a `# frozen:` comment).

**Reusable workflow** — drop into a new isolated job (the CI security gate):

```yaml
on: [pull_request]

permissions:
  contents: read
  id-token: write          # OIDC → Vault → nvcr.io image pull
  security-events: write   # publish redacted SARIF to code scanning
  actions: read            # required by upload-sarif action

jobs:
  secret-scan:
    uses: NVIDIA/security-workflows/.github/workflows/secret-scan-pulse.yml@<COMMIT-SHA>
    # Optional overrides — see the workflow file for the full interface:
    # with:
    #   runs-on: linux-amd64-cpu4   # nv-gha-runners label
    #   failure_policy: strict      # fail on any finding (default: unverified — fail verified, warn unverified)
```

The full catalogue lives in [`.github/workflows/`](.github/workflows/README.md). Each workflow's inputs, required permissions, and security trade-offs are documented in the workflow catalogue README and inline in each workflow's `workflow_call` block.

**Pre-commit hook** (in a consumer's `.pre-commit-config.yaml`):

```yaml
- repo: https://github.com/NVIDIA/security-workflows
  rev: c736f0454dc99764a66af6b906adfcdfbf621985  # frozen: v0.4.0 — see Pin policy per surface below
  hooks:
    - id: secret-scan-trufflehog
```

Every hook, what it needs on the developer's machine, and the rules shared by all hooks are in the [hook catalogue](hooks/README.md).

## Getting Started

### Consumers (downstream NVIDIA repositories)

Reusable workflows are consumed via GitHub Actions' [`workflow_call`](https://docs.github.com/en/actions/using-workflows/reusing-workflows) mechanism — a job-level `uses:` reference in the consumer's workflow, pinned by 40-character commit SHA. Pre-commit hooks are consumed via the [pre-commit](https://pre-commit.com/) framework, which references this repository by URL and `rev:` (commit SHA, with the release tag in a `# frozen:` comment) in the consumer's `.pre-commit-config.yaml`. The full per-surface pin policy is documented in [Pin policy per surface](#pin-policy-per-surface) below.

Per-surface onboarding instructions — runner labels, trigger model, hook arguments, required developer-side tooling, security trade-offs — are in the [workflow catalogue](.github/workflows/README.md) and the [hook catalogue](hooks/README.md), and inline in each workflow file's `workflow_call` definition and [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml). Higher-level guidance lands in [`SUPPORT.md`](SUPPORT.md) as each surface stabilizes.

The current release status of each scan category lives in [`ROADMAP.md`](ROADMAP.md).

### Contributors

This is an NVIDIA OSS Type 2 repository: the source code is public, but development and contribution intake are handled inside NVIDIA.
This project is currently not accepting contributions (see [`CONTRIBUTING.md`](CONTRIBUTING.md)).

NVIDIA maintainers should follow [`GOVERNANCE.md`](GOVERNANCE.md#maintainer-workflow)
for the pull request process and the NVIDIA IP review requirement.
Maintainer escalation paths are in [`MAINTAINERS.md`](MAINTAINERS.md).

## Platform Support

**Objective:** This section describes where workflows in this repository are expected to run successfully.

### Runners

The Vault- and `nvcr.io`-backed CI workflows (e.g. the Pulse secret scan) run **only on NVIDIA's self-hosted runners (`nv-gha-runners`)**. They mint short-lived credentials to pull the scanner image and are reachable only from self-hosted runners. On GitHub-hosted runners (`ubuntu-latest`) the Vault step fails and the scan cannot run. Workflows without those dependencies (e.g. CodeQL SAST) may use GitHub-hosted runners.

Pass an actual runner **label** to `runs-on` (e.g. `linux-amd64-cpu4`). CPU-only pools are sufficient for every scan category in scope. See the [runner label catalog](https://nv/gha-runner-labels) for the label↔group mapping and the [runner platform documentation](https://nv/gha-runners-docs) for the platform itself.

> `nv/…` links in this document are NVIDIA-internal and resolve only from the NVIDIA network. NVIDIA maintainers of consumer repositories are the audience for the runner onboarding steps.

### GitHub repository requirements

Consumer repositories are expected to:

- Have GitHub Actions enabled.
- Use branch protection to require the relevant scan checks before merge.
- For downstream consumer repositories that accept external-contributor pull requests on `nv-gha-runners`: have the `copy-pr-bot` GitHub App installed and configured per the runner platform's onboarding guidance. This does not change this repository's no-external-contributions policy.

Specific per-workflow requirements are documented inline in each workflow file's `workflow_call` definition.

### Onboarding a repository

To run the CI security workflows in your repository:

1. **Get self-hosted runner access.** Your org must have the [`nvidia-runner-mgmt`](https://nv/gha-runner-app) app installed, and your repo must be granted a runner group (e.g. `nv-cpu-general`) via a PR to the [runner configuration repository](https://nv/gha-runner-config) — see [Requesting access](https://nv/gha-runner-access).
2. **Confirm the Vault Actions variables exist** (secret-scan only). The Pulse workflow reads repo/org variables `NV_VAULT_URL` and `NVCR_VAULT_*`. If unset, the Vault step fails with `Input required and not supplied: url` — ask the GitHub-First platform team to provision them.
3. **Add the caller workflow** — reference the reusable workflow pinned by commit SHA, grant the permissions it declares, and set `runs-on` to a real label (see the [Example](#example)).
4. **Add the pre-commit hook** (optional, local-advisory) — see the [hook catalogue](hooks/README.md).
5. **Require the check** in branch protection once it is green.

Reference onboarding PRs: [`NVIDIA/cccl#10010`](https://github.com/NVIDIA/cccl/pull/10010) and [`NVIDIA/cuda-python#2405`](https://github.com/NVIDIA/cuda-python/pull/2405).

## Versioning

**Objective:** This section describes how workflows in this repository are versioned and how consumers should reference them.

- Releases follow [semantic versioning](https://semver.org/) — `MAJOR.MINOR.PATCH` — published as Git tags on this repository. The same release tag covers both surfaces (reusable workflows and pre-commit hooks).
- A breaking change to a workflow's `workflow_call` interface, or a pre-commit hook's id, arguments, or default policy bumps the **major** version.
- New optional inputs, additional scan categories, or additional hooks bump the **minor** version.
- Bug fixes and tightening of internal implementation bump the **patch** version.
- Tags are immutable — see [`GOVERNANCE.md`](GOVERNANCE.md#release-tagging) for the release-tag policy.

### Pin policy per surface

Consumers must pin every reference. The recommended pin differs by surface because the underlying tooling differs.

| Where the reference appears | Recommended pin | Rationale |
|---|---|---|
| Job-level `uses:` in a consumer workflow (reusable workflow) | 40-character commit SHA | GitHub Actions has no autoupdate mechanism; a force-pushed tag is exploited on the next CI run. |
| `rev:` in a consumer `.pre-commit-config.yaml` | 40-character commit SHA with the release tag as a comment (e.g. `rev: <commit SHA>  # frozen: v0.4.0`) | `pre-commit autoupdate --freeze` writes this form and is the gated refresh mechanism. A SHA cannot be re-pointed, so the pin holds even if a tag were moved; the comment keeps the version readable. |

Branch references (`@main`, `@latest`) are not acceptable on any surface — they defeat reproducibility and supply-chain controls.

A changelog of each release lives in [`CHANGELOG.md`](CHANGELOG.md).

## Deprecation Policy

Breaking changes to a published workflow will be announced at least one minor version in advance, when feasible. Deprecation notices appear in:

- The workflow's `workflow_call` description.
- Release notes in [`CHANGELOG.md`](CHANGELOG.md).
- The maintainers' communication channels (see [`SUPPORT.md`](SUPPORT.md)).

The deprecation window will depend on the impact of the change but will usually last at least one minor version release.

## Related Projects

- [`pre-commit`](https://pre-commit.com/) — Upstream framework that consumes the `.pre-commit-hooks.yaml` manifest in this repository. The [Installation](https://pre-commit.com/#install) and [Usage](https://pre-commit.com/#usage) sections cover `pre-commit install`, `pre-commit run`, and `pre-commit autoupdate` — the commands consumers will use to install and refresh the hooks defined here.
- [NVIDIA OSS repository template](https://nv/oss-repo-template) — Template NVIDIA maintainers start new OSS repositories from.

## Repositories Using These Workflows

This list will be populated by NVIDIA maintainers as pilot consumers onboard.

- NVIDIA/cccl

## Security

For vulnerability reporting, see [`SECURITY.md`](SECURITY.md). **Do not file public GitHub issues for security reports.**

## License

This project is licensed under the Apache License 2.0 — see [`LICENSE`](LICENSE) for details. The project-level NVIDIA notice is in [`NOTICE`](NOTICE), and third-party license notices are in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

This project is distributed as source code only. It does not distribute binary
versions of this project or any copyleft-licensed components.
