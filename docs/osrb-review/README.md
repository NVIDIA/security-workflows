# OSRB review commands on pull requests

[`osrb-review.yml`](../../.github/workflows/osrb-review.yml) lets a maintainer handle Open Source
Review Board (OSRB) review of a pull request's license findings from the pull request itself:

| Command | What it does |
| --- | --- |
| `/osrb-review` | Request OSRB review for the license findings of the pull request's current head. |
| `/osrb-status` | Report whether OSRB has approved them. |

Type the command as the **first line** of a new pull-request comment. Optionally follow it with the
full 40-character head SHA (`/osrb-review <sha>`); the command is refused if the pull request has
moved on since. Edited comments are ignored.

> **Release status: dry run.** In this release both commands are authorized, resolve the live pull
> request, and read the pull request's nSpect inventory through Charon. `/osrb-status` reports the
> OSRB guidance of whatever the inventory holds. `/osrb-review` takes the license findings for the
> head from the license scan's run on the pull request's copy-pr-bot mirror (`license-scan-pulse.yml`),
> decides which packages need OSRB review, and uploads a filtered SBOM and an OSRB request sheet as
> run artifacts. Nothing is written to nSpect. Requesting the review (SBOM upload, OSRB request,
> association) arrives in a later release.

## How it works

- **The trigger never comes from the pull request.** A small listener on the repository's default
  branch handles `issue_comment` events and calls the central workflow pinned by commit SHA.
  `issue_comment` workflows run the default branch's YAML, so a fork cannot change the trigger.
- **Only maintainers can run it.** The commenter must hold the `write`, `maintain`, or `admin` role,
  read from GitHub's collaborator-permission API. The comment text and `author_association` are never
  trusted. Anyone else gets a 👎 reaction and a one-line reply; nothing else happens.
- **Nothing from the pull request is checked out or run.** The head SHA and metadata come from the
  GitHub API.
- **nSpect access uses GitHub OIDC through Charon.** No credential enters the job. The Charon
  environment (prod or Stage) is fixed in the workflow.
- **One comment per pull request.** The workflow keeps a single comment, marked
  `<!-- ghf-osrb:v1 ... -->`, and updates it on each command. It never shows the nSpect ID or internal
  links, because pull requests can be public.
- **One command at a time per pull request** (concurrency group per pull request).

Each pull request gets its own named nSpect inventory, `ghf-pr-<number>`, under the repository's
registered branch. Later releases upload review SBOMs into it.

### Where the findings come from

The input is the findings bundle for the head: package name, version, license set, optional package
URL and scanner gaps. The license scan writes it on the pull request's `pull-request/<N>` mirror.
`/osrb-review` never scans in its own job, because that job's OIDC token carries the default branch.

A bundle is accepted only when all of these hold:
- It comes from a completed `push` run of this repository on `refs/heads/pull-request/<N>`, at the
  pull request's current head.
- That run has the `License scan (Pulse)` job and the exactly named artifact
  `license-findings-<head12>-<run>-<attempt>`.
- Its contents name the same repository, pull request, head, run and ref.

The download never forwards the token to the storage redirect.

A bundle is as trustworthy as the maintainer review that let the mirror run (copy-pr-bot
`/ok to test`). If no bundle exists, the comment says so: run the license scan, then comment again.

### How `/osrb-review` decides what needs review

Scanner gaps, such as a package with no usable license, are reported separately from findings.

1. **Low risk.** nSpect classifies every license
   (`POST /nspect/api/v2/public/osrb/license-classifications`). A package whose licenses are all
   permissive and not proprietary needs no review.
2. **Already approved.** For the rest, the workflow reads the registered branch's inventory. A
   package is already approved when that inventory has an approved row for the same name and license
   set, with every completeness flag clear. The version is ignored, as nSpect reuses approvals across
   versions. Any other row for the same pair blocks the reuse.
3. **Needs OSRB review.** Everything else. The run uploads `osrb-review-sbom.cdx.json` (CycloneDX 1.5,
   these packages only) and `osrb-review-request.csv`, which has the columns of the "Table of SW
   Components" in OSRB's NVBug spreadsheet template. Package name, version and license are prefilled,
   and the package URL goes in Comments. The maintainer fills the license link, method of
   distribution, usage with NVIDIA proprietary code, download location and internal repository link.
   Cells that start like a formula are prefixed with `'`.

The comment shows the three counts and up to 50 packages that need review, in code spans.

## Listener template

Add this to the consuming repository's **default branch**, and pin `uses:` to a reviewed commit SHA:

```yaml
# .github/workflows/osrb-review-listener.yml
name: OSRB review commands

on:
  issue_comment:
    types: [created]

permissions: {}

jobs:
  osrb:
    # Cheap prefilter; the workflow parses and authorizes the command itself.
    if: >-
      github.event.issue.pull_request &&
      (startsWith(github.event.comment.body, '/osrb-review') ||
       startsWith(github.event.comment.body, '/osrb-status'))
    permissions:
      contents: read
      actions: read         # the license scan's findings for the head
      id-token: write       # Charon (OIDC)
      issues: write         # reaction and the pull request's OSRB comment
      pull-requests: write
    uses: NVIDIA/security-workflows/.github/workflows/osrb-review.yml@<40-character-commit-sha>  # vX.Y.Z
    with:
      nspect_id: ${{ vars.NSPECT_ID }}
      program_version: ${{ vars.NSPECT_PROGRAM_VERSION }}
      # registered_branch: main          # branch registered in nSpect
      # source_pointer: ''               # defaults to https://github.com/<owner>/<repo>.git
      # environment: prod                # or stage while onboarding
      # runs-on: linux-amd64-cpu4        # nv-gha-runners label for the nSpect job
```

## Inputs

| Input | Default | Meaning |
| --- | --- | --- |
| `nspect_id` | required | nSpect ID for the repository (`NSPECT-XXXX-XXXX`) |
| `program_version` | required | nSpect program version name the repository is registered under |
| `registered_branch` | `main` | Branch registered in nSpect. Never a `pull-request/*` mirror |
| `source_pointer` | `https://github.com/<owner>/<repo>.git` | Repository URL as registered in nSpect. Must name the calling repository (`https://` or `ssh://git@`) |
| `environment` | `prod` | Charon environment: `prod` or `stage` |
| `mode` | `dry-run` | The only mode in this release |
| `runs-on` | `linux-amd64-cpu4` | nv-gha-runners label for the nSpect job |
| `authorize_runs_on` | `ubuntu-latest` | Runner for the authorization job, which only calls the GitHub API |

Outputs: `command` (`review`, `status`, or empty), `authorized`, and `state`:

| `state` | Meaning |
| --- | --- |
| `DRY_RUN_COMPLETE` | `/osrb-review` read the inventory (and decided the findings, when present); nothing was written |
| `NOT_REQUESTED` | `/osrb-status`: no inventory exists for this pull request yet |
| `APPROVED` | `/osrb-status`: every package is *Approved* or *Low Risk – Auto Approved* |
| `PENDING` | `/osrb-status`: the remaining packages need OSRB and have an associated OSRB bug |
| `ACTION_REQUIRED` | `/osrb-status`: a package needs action (no bug yet, SBOM correction, distribution method, conditional approval, legal review) |
| `ACCESS_DENIED` / `ERROR` | nSpect could not be read; the job fails |

When `/osrb-review` has findings but cannot classify them or read the registered branch, the job also
fails and the comment says the findings could not be decided.

OSRB bug status in nSpect refreshes nightly, so a recent approval can take up to a day to show.

## Prerequisites

- An nv-gha-runners grant for the repository.
- Repository variables `NSPECT_ID` and `NSPECT_PROGRAM_VERSION`.
- A Charon grant on the **default-branch ref** (`issue_comment` runs there) for
  `GET /nspect/pm/api/v1.0/public/repos/osrb` and
  `POST /nspect/api/v2/public/osrb/license-classifications`. Charon's `nvidia` enterprise grant already
  covers both for the repositories it lists; other repositories need adding there or a tenant grant.
  Later releases add the nSpect write routes and the Pulse upload routes.

## Roadmap

| Milestone | Scope |
| --- | --- |
| M1 | Listener contract, authorization, live pull-request context, read-only inventory, one comment, `/osrb-status` |
| M2a (this release) | Read-only decision: license classification, reuse of the registered branch's approvals, filtered SBOM and OSRB request sheet as artifacts; findings from the license scan's mirror run, with provenance checks |
| M2b | `/osrb-review` writes in Stage: filtered SBOM upload into a per-PR review inventory, lookup before create, one OSRB request, association, readback, `license/osrb` commit status |
| M3 | Reconciliation of uncertain writes, contract tests, `/osrb-status` commit status, production pilot |
