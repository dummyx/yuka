# Primary references

Consulted on **2026-09-25**. These describe upstream facilities, not completed Yuka integrations. Pin actual source commits, packages and built artifacts during live-study preparation. Pilot choices, identity rules, evidence semantics and analysis presets are Yuka design decisions.

**[H1] Harbor job configurations.** Retained integration reference; the endpoint could not be fetched during this revision. Exact job fields must be validated against the pinned implementation. The one-job-per-attempt rule is a Yuka decision, not a claim about an upstream limitation.
`https://docs.harborframework.com/core-concepts/jobs/configs`

**[H2] Harbor custom agents.** Installed agents run in the task environment; external agent loops use `BaseAgent` and control `BaseEnvironment`.
`https://docs.harborframework.com/core-concepts/agents/custom-agents`

**[H3] Harbor custom plugins.** Lifecycle hooks run in the Harbor process; runtime plugin configuration is not stored in `config.json`.
`https://docs.harborframework.com/core-concepts/plugins/custom-plugins`

**[H4] Harbor ATIF.** Tool calls, observations, trajectory IDs, and step-local identity; current documentation describes ATIF-v1.7. Imports retain and validate their actual schema version.
`https://docs.harborframework.com/core-concepts/agents/atif`

**[H5] Harbor separate verifier.** Separate environments and declared artifact transfer.
`https://docs.harborframework.com/core-concepts/tasks/separate-verifier`

**[H6] Harbor trajectory loading.** Session/conversation restoration is distinct from sandbox filesystem restoration.
`https://docs.harborframework.com/core-concepts/jobs/loading-trajectories`

**[H7] Harbor network policies.** Baseline and phase overrides, environment capability validation, and the distinction between agent setup and run phases.
`https://docs.harborframework.com/core-concepts/tasks/network-policies`

**[M1] Mypy command line.** Untyped-body checking, the remaining `Any` behavior, and strictness options. The consulted stable documentation identifies mypy 2.3.1. The implementation's isolated checker component now has local tests against this release; the full pilot integration still requires its own conformance evidence.
`https://mypy.readthedocs.io/en/stable/command_line.html`

**[M2] Mypy configuration.** Configuration precedence and version-sensitive flags.
`https://mypy.readthedocs.io/en/stable/config_file.html`

**[M3] Mypy inline configuration.** `# mypy:` directives override other configuration mechanisms.
`https://mypy.readthedocs.io/en/stable/inline_config.html`

**[P1] Python dataclasses.** Class field annotations participate in generated dataclass behavior; this motivates distinguishing field annotations from selected function signatures.
`https://docs.python.org/3.12/library/dataclasses.html`
