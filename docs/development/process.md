# How queve-nano is developed

queve-nano follows the practices of [dev-with-agents](https://github.com/micaelgallego/dev-with-agents), a guide to develop a web service when a coding agent does most of the work and a
person decides. Many of them were learned here first. Below is [which ones it follows](#the-practices-that-it-follows), and from which version.

## Step by step

A coding agent ([Claude Code](https://claude.com/claude-code)) works on its own
virtual machine and uses GitHub through a bot account. Every change leaves a public
trail:

1. **Requirements.** The [requirements](requirements.md) say what to
   build, with an ID for each one, and what is done.
2. **Issue.** Every task starts with a GitHub issue.
3. **Specification.** A change in behaviour is first described with
   [OpenSpec](https://github.com/Fission-AI/OpenSpec): why, what and with which
   tasks. The current behaviour is in [`openspec/specs`](https://github.com/queve-ai/queve-nano/tree/main/openspec/specs) and the
   history of changes in [`openspec/changes/archive`](https://github.com/queve-ai/queve-nano/tree/main/openspec/changes/archive).
4. **Test, then code.** The test that fails is written before the implementation.
5. **Pull request.** It closes the issue and brings the code, the tests, the
   documentation and the archived specification.
6. **Automated checks.** If they pass, the pull request is merged without waiting
   for a person, and a development image is published.
7. **Release.** The developer decides when to publish a version with something new. The ones that only have
   fixes are published by themselves, once a week.

[CONTRIBUTING.md](https://github.com/queve-ai/queve-nano/blob/main/CONTRIBUTING.md) has the details of each step.

## Replicate it

Most changes are made by a coding agent that follows this same process, without a
detailed human review of each pull request. To replicate it in another project:

- **Isolation.** The agent works on a virtual machine used only for development,
  without production data or credentials.
- **Its own identity.** It uses a GitHub bot account with write access to this
  repository only, without administration rights. The bot's profile says who is
  responsible for it.
- **Written rules.** [AGENTS.md](https://github.com/queve-ai/queve-nano/blob/main/AGENTS.md) has the rules, and the context in
  `openspec/config.yaml` reaches every specification. The OpenSpec skills are in
  `.agents/skills`.
- **Rules the agent cannot skip.** `main` only accepts squash-merged pull requests
  that pass `ci-ok`, and only an administrator can change that. This replaces the
  mandatory approval, so the checks and the tests matter more than usual.
- **A person decides.** The developer owns the requirements, the main decisions,
  the credentials and the releases, and tests the result from time to time.

To start your own project in this way, use the guide: it has templates, and a skill for Claude Code that applies them with you.

## The practices that it follows

These are the ones of the **version 0.1.0** of dev-with-agents. Each link opens the practice as it was in that version, with the problem that it solves, its options and when not to use it. The
file [`dev-with-agents.yaml`](https://github.com/queve-ai/queve-nano/blob/main/dev-with-agents.yaml) has the same, for the programs and the agents.

| | Practice | How it is here |
|---|---|---|
| 1.1 | [`bot-account`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/bot-account.md) | The agent has its own account on GitHub, and its merges are automatic |
| 1.2 | [`agent-session`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/agent-session.md) | Its own virtual machine, the rules of [AGENTS.md](https://github.com/queve-ai/queve-nano/blob/main/AGENTS.md), and decisions in a conversation, several at a time |
| 1.3 | [`decision-log`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/decision-log.md) | In a private repository, because it names machines and deployments. The reasons of the product are public, in the OpenSpec changes |
| 2.1 | [`issue-to-merge`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/issue-to-merge.md) | An issue for each task, and one commit for each pull request |
| 2.2 | [`specifications`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/specifications.md) | OpenSpec, for each change in behaviour |
| 2.3 | [`checks-instead-of-review`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/checks-instead-of-review.md) | The whole platform is tested, with its real components |
| 2.4 | [`public-and-private`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/public-and-private.md) | A private list of terms, that is checked before each commit and in the CI |
| 2.5 | [`documentation-by-reader`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/documentation-by-reader.md) | This site, with the last release: users, administrators and developers |
| 2.6 | [`little-own-code`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/little-own-code.md) | The [code overview](code-overview.md), checked in the CI |
| 3.1 | [`compose-with-a-script`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/compose-with-a-script.md) | `./queve-nano` |
| 3.2 | [`configuration`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/configuration.md) | One `.env`, with few options and generated secrets |
| 3.3 | [`safe-containers`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/safe-containers.md) | Images by digest, that only listen on the machine itself. **Partly**: some services still have privileges that they do not need, [#216](https://github.com/queve-ai/queve-nano/issues/216) |
| 3.4 | [`development-and-release`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/development-and-release.md) | The same Compose files, and one more with what is only for development |
| 3.5 | [`trial-and-production`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/trial-and-production.md) | One installation, with an option. **Partly**: a real production deployment has not been tested, [#233](https://github.com/queve-ai/queve-nano/issues/233) |
| 3.6 | [`optional-modules`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/optional-modules.md) | Three editions, and modules that can be left out |
| 4.1 | [`releases`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/releases.md) | release-please. A person decides the versions with something new |
| 4.2 | [`backup-and-way-back`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/backup-and-way-back.md) | A copy on the same machine before each upgrade, and a restore that is tested |
| 4.3 | [`upgrade-without-interruptions`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/upgrade-without-interruptions.md) | On one machine, tested with people using it |
| 4.4 | [`alerts-and-logs`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/alerts-and-logs.md) | Grafana and VictoriaLogs |
| 5.1 | [`dependency-lanes`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/dependency-lanes.md) | Renovate, in our own GitHub Actions: [automatic updates](dependencies.md) |
| 5.2 | [`unattended-review`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/unattended-review.md) | Claude Code in GitHub Actions. **With a known risk**: [#211](https://github.com/queve-ai/queve-nano/issues/211) |
| 5.3 | [`maintenance-branch`](https://github.com/micaelgallego/dev-with-agents/blob/2ce54f8da6b7cacf381ac8812a4d7ab37a1d6158/practices/maintenance-branch.md) | A branch for the last version, with its patches each week |
