# ResolveAI-X contributor instructions

## Working agreement

- Read [the status](PROJECT_STATUS.md) and [the plan](PROJECT_PLAN.md) before
  starting. Work within the requested phase. Keep the status and changelog
  current when milestones or verification results change.
- Keep code, identifiers, comments and Git commits in English. Explain technical
  concepts to the student in simple Hinglish.
- Inspect the working tree before edits. Preserve existing functionality, user
  data and unrelated changes. Stage only the intended files.
- Local commits are allowed. Ask before pushing, installing system-wide
  software or using paid APIs. Stay away from production infrastructure,
  unrelated projects and unrelated databases.

## Python standards

- Write simple, human-readable, modular and maintainable code. Follow PEP 8.
- Choose meaningful variable names and descriptive function names. Use type
  hints where they make intent clearer.
- Prefer explicit control flow. Avoid deep nesting and complex one-liners.
- Keep functions focused. Avoid unnecessary abstractions, excessive classes
  and dependencies without a present use.
- Write short, meaningful docstrings. Comment on important decisions and
  constraints. Skip obvious explanations, decorative comments and emojis.
- Handle expected errors specifically. Preserve useful context without
  exposing sensitive data. Never hardcode or commit passwords or API keys.
- Use the project virtual environment and Ruff configuration. Put runtime
  packages in requirements.txt and development tools in requirements-dev.txt.

## Verification

- Write automated tests for implemented features, including relevant failures.
  When implementing authorization, cover denied actions as well as approvals.
- Run applicable tests, Ruff lint and format checks before committing. Review
  the staged diff and check for secrets.
- Report actual commands and results. Record skipped checks and blockers.
  Never fabricate results or treat setup checks as application tests.
