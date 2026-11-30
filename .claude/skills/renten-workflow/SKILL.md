---
name: renten-workflow
description: Use when starting, branching, committing, testing, pushing or opening a pull request for any task in the Renten car_rental repo, or when promoting dev to staging or main.
---

# Renten Git, CI and PR workflow

Every change reaches `main` only through `task branch → dev → staging → main`.
Full rules: `docs/code-standard.md` sections 8–10.

## Start a task

```bash
git fetch origin
git switch -c claude/<type>-<name> origin/dev   # type: feature | fix | refactor | docs
```

- Name the branch before the first push. Renaming a pushed branch closes its PR.
- Put the requirement ID in the name when there is one: `claude/feature-fr05-booking-hold`.
- Continue an existing branch only for follow-up work on the same task.

## Before every commit

Run what CI runs (`.github/workflows/ci.yml`); all must pass with no warnings:

```bash
ruff check .
black --check .
python manage.py check --fail-level WARNING
python manage.py makemigrations --check --dry-run
python manage.py test        # pytest once the foundation PR lands
```

Setup: Python 3.14 virtualenv, `pip install -r requirements-dev.txt`.
Never run `migrate` or `runserver` against the tracked `db.sqlite3` unless asked.

## Commits

- One concern per commit: dependency bumps, bug fixes, tests and mechanical
  formatting each go in their own commit.
- Stage files by name; never `git add -A` blindly.
- Every bug fix gets a regression test that fails without the fix.

## Pull request

1. Push the branch, then `gh pr create --base dev`.
2. The description has four parts, in order: **Problem**, **Changes**,
   **Validation** (the exact commands run and their results), **Known issues /
   risks**.
3. Read the PR's checks after pushing; report the actual results.

## Never

- Commit to `dev`, `staging` or `main` directly.
- Force-push, rewrite published history, or merge without the owner's yes.
- Promote `dev → staging → main` unless asked, or skip a stage.
- Weaken assertions, add skips, or silence lint findings to get green.
- Commit secrets, `.env` files, `media/` uploads or build output.
