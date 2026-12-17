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
> request, and read the pull request's nSpect inventory through Charon. `/osrb-review` does **not**
> compute license findings or write anything to nSpect yet; it reports what it would act on.
> `/osrb-status` reports the OSRB guidance of whatever the inventory holds. Requesting the review
> (SBOM upload, OSRB request, association) arrives in a later release.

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
| `DRY_RUN_COMPLETE` | `/osrb-review` read the inventory; nothing was written |
| `NOT_REQUESTED` | `/osrb-status`: no inventory exists for this pull request yet |
| `APPROVED` | `/osrb-status`: every package is *Approved* or *Low Risk – Auto Approved* |
| `PENDING` | `/osrb-status`: the remaining packages need OSRB and have an associated OSRB bug |
| `ACTION_REQUIRED` | `/osrb-status`: a package needs action (no bug yet, SBOM correction, distribution method, conditional approval, legal review) |
| `ACCESS_DENIED` / `ERROR` | nSpect could not be read; the job fails |

OSRB bug status in nSpect refreshes nightly, so a recent approval can take up to a day to show.

## Prerequisites

- An nv-gha-runners grant for the repository.
- Repository variables `NSPECT_ID` and `NSPECT_PROGRAM_VERSION`.
- A Charon tenant that lists the **default-branch ref** (`issue_comment` runs there) and allows
  `GET /nspect/pm/api/v1.0/public/repos/osrb`. Later releases add the nSpect write routes and the
  Pulse upload routes, scoped to this workflow.

## Roadmap

| Milestone | Scope |
| --- | --- |
| M1 (this release) | Listener contract, authorization, live pull-request context, read-only inventory, one comment, `/osrb-status` |
| M2 | `/osrb-review` writes in Stage: license findings for the head (computed in the job, later read from the license gate), filtered SBOM upload to `ghf-pr-<number>`, lookup before create, one OSRB request, association, readback, OSRB spreadsheet artifact, `license/osrb` commit status |
| M3 | Reconciliation of uncertain writes, contract tests, `/osrb-status` commit status, production Charon routes, pilot repository |
