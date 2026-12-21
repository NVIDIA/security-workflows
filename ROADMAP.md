# Roadmap

## Status legend

| Status | Meaning |
|---|---|
| Planned | In scope, not yet started |
| Design | Interface and policy under design with ProdSec |
| Pilot | Published; consumed by a small set of pilot repositories |
| GA | Generally available for any NVIDIA repository to consume |
| Deprecated | Scheduled for removal in a future major release |

## Scan categories

| Scan | Reusable workflow status | Pre-commit hook status | Notes |
|---|---|---|---|
| Secret scanning | Pilot (v0.1.0) — [`.github/workflows/secret-scan-pulse.yml`](.github/workflows/secret-scan-pulse.yml) | Pilot (v0.1.0) — `secret-scan-trufflehog` published in [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml) | Pulse is the CI enforcement lane (runs the Pulse image on `nv-gha-runners`); OSS TruffleHog is the local pre-commit advisory lane. |
| License scanning | Planned | Planned | — |
| Vulnerability scanning | Pilot (v0.5.0) — [`.github/workflows/vuln-scan-pulse-oss.yml`](.github/workflows/vuln-scan-pulse-oss.yml) (Pulse OSS → nSpect) | Out of scope (>10s DX budget) | CI workflow only. A repository needs a Charon tenant granting the Pulse backends, and each gating ref on its allowlist. SARIF publication is a follow-up. Container images: Design — [`.github/workflows/container-scan-pulse.yml`](.github/workflows/container-scan-pulse.yml) (Pulse Container Scanner, ProdSec release policy pinned); needs a `pulse-anchore` Charon grant with a Tier C write exception, and ProdSec's decision on SBOM imports into the shared Anchore account. |
| Malware scanning | Pilot (v0.5.0) — [`.github/workflows/malware-scan-pulse.yml`](.github/workflows/malware-scan-pulse.yml) (Pulse Malware Service, server-side fetch) | Out of scope (off-runner verdict service) | CI workflow only. Nothing is checked out — the service fetches the commit itself. Each consuming tenant needs Charon route approval, and the mirror refs to gate merges. Artifact scans: [`malware-file-scan-pulse.yml`](.github/workflows/malware-file-scan-pulse.yml) for one file, [`malware-image-scan-pulse.yml`](.github/workflows/malware-image-scan-pulse.yml) for a container image, and [`malware-oci-artifact-scan-pulse.yml`](.github/workflows/malware-oci-artifact-scan-pulse.yml) for an OCI artifact such as a Helm chart or binary, all three live through production Charon. The file scan's CI proves detection end-to-end, CLEAN for a clean file and MALICIOUS for a generated EICAR test file; the image scan's CI returns CLEAN for a public image, and the OCI artifact scan's CI scans a public Helm chart and one platform of a public binary index, each pinned by digest. |
| Static Application Security Testing (SAST) | Design — [`.github/workflows/sast-scan-codeql.yml`](.github/workflows/sast-scan-codeql.yml) (CodeQL candidate; **selection pending ProdSec**) | Out of scope (>10s DX budget) | CI workflow only. Customization-tier lever; fleet baseline is GitHub Default setup via org Security Configurations. Candidates: CodeQL/SonarQube/Coverity. |
| GuardWords scanning | Planned | Pilot (v0.5.0) — `guardwords-scan-code-scanning` in [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml) | The hook wraps NVIDIA's internal code-scanning service and skips wherever the service is unavailable (external contributors, off-network). No CI counterpart, so a skipped commit is not re-scanned before merge. |

## Cross-cutting work

| Item | Status | Notes |
|---|---|---|
| SHA-pinning policy and tooling | Planned | Enforce 40-char SHA pins on all `uses:` references in published workflows |
| Audit-log schema (v1) | Planned | Common shape for the structured run record emitted by every scan workflow |
| Pilot consumer onboarding guide | Planned | Will land alongside the first published workflow |

Roadmap ownership is handled by NVIDIA maintainers. External contribution
requests are not accepted for this repository at this time; see
[`CONTRIBUTING.md`](CONTRIBUTING.md).
