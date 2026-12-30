# ResolveAI-X

ResolveAI-X is a student project for investigating IT incidents in a local
checkout system. The proposed workflow compares likely causes, tests a fix
in isolation, checks permissions and measures whether orders recover.

**Phase 0 covers developer setup and planning.** There is no application to
start yet. Docker, database access, API keys and Node.js are unnecessary for
these checks.

## Use the prepared Windows workspace

In VS Code, run **Python: Select Interpreter** and choose
`.venv\Scripts\python.exe`. Run these PowerShell commands at the repository
root. They work without activating the environment.

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
git status --short --branch
```

Ruff may report that it found no Python files during Phase 0. To exercise
the linter and formatter without creating source files, use a sample on
standard input.

```powershell
'print("Phase 0")' | .\.venv\Scripts\ruff.exe check --stdin-filename smoke.py -
'print("Phase 0")' | .\.venv\Scripts\ruff.exe format --check --stdin-filename smoke.py -
```

## Set up a fresh checkout on Windows

Use Git and Python 3.12. With a registered 3.12 interpreter, create an
environment once using `py -3.12 -m venv .venv`.

If the launcher cannot find 3.12, the following alternative uses an existing
`uv` installation to keep Python inside the workspace. This is how the
current machine was set up.

```powershell
uv --no-cache python install 3.12 --install-dir .python-runtime --no-bin --no-registry
$python = Get-ChildItem '.python-runtime\cpython-3.12.*\python.exe' | Select-Object -First 1
& $python.FullName -m venv .venv
```

Keep `.python-runtime` in place while the virtual environment uses it. After
creating the environment by either route, install the development tools and
run the checks above.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## Repository guide

| File | Purpose |
| --- | --- |
| [PROJECT_PLAN.md](PROJECT_PLAN.md) | Problem, architecture diagram, proposed stack, roadmap and acceptance criteria |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Verified setup, checks, limitations and next milestone |
| [AGENTS.md](AGENTS.md) | Coding, testing, communication and safety rules |
| [CHANGELOG.md](CHANGELOG.md) | History of project changes |
| [pyproject.toml](pyproject.toml) | Shared Ruff lint and format settings |
| [requirements.txt](requirements.txt) | Runtime dependency list, currently empty |
| [requirements-dev.txt](requirements-dev.txt) | Runtime requirements plus pinned development tools |
| [.env.example](.env.example) | Safe configuration template for future settings |
| [.gitignore](.gitignore) | Exclusions for environments, local settings, keys and caches |

Do not put credentials in the template. No local `.env` file is required.
Add architecture, development, decision and testing subfolders under
`docs/` when the first documents for those topics are needed.
