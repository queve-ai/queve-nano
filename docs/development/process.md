# How queve-nano is developed

A coding agent ([Claude Code](https://claude.com/claude-code)) works on its own
virtual machine and uses GitHub through a bot account. Every change leaves a public
trail:

1. **Requirements.** The [product requirements](requirements.md) say what to
   build, with an ID for each one and the milestones.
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
