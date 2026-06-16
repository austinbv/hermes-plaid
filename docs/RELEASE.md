# Public Release Checklist

Use this checklist before making the repository public.

## Release Posture

- License: MIT.
- Intended audience: people who want to inspect, learn from, or fork the code for their own private
  deployment.
- Contribution posture: external PRs, feature requests, and support requests are not accepted.
- Deployment posture: localhost or private VPN/tailnet only; public internet hosting is out of
  scope.

## Required Checks

Run these from a clean worktree:

```bash
git pull --ff-only
uv sync --dev --frozen
uv run ruff check .
uv run pytest
git diff --check
```

Run a full-history secret scan with at least one dedicated scanner before publishing:

```bash
gitleaks detect --source . --log-opts --all
trufflehog git file://. --only-verified
```

If either scanner is not installed locally, install it in a trusted environment or run it in CI
before changing repository visibility.

## History Decision

The current file tree should not contain real Plaid secrets, account data, SQLite databases, logs, or
exports. Git history may still contain old local examples such as private hostnames or absolute local
paths. Prefer publishing from a squashed clean initial commit if you do not want that history to be
public.

Rotate any Plaid secret, access token, key file, or other credential that ever appeared in Git
history, chat logs, terminal output, issue text, or copied documentation.

## Security Boundaries To Re-Check

- `.env`, `.env.*`, SQLite databases, key files, logs, exports, CSV/TSV/JSONL files, and local caches
  are ignored.
- `HERMES_PLAID_LINK_HOST` remains `127.0.0.1` or `localhost`.
- Any private HTTPS proxy for Plaid OAuth is protected by VPN ACLs, proxy auth, or equivalent access
  control so only the operator can load the setup page.
- `PLAID_PRODUCTS` contains only `transactions`, `investments`, and `liabilities`.
- Hermes `tools.include` excludes setup and lifecycle tools during steady-state use.

## Publish Flow

1. Commit the public-readiness changes.
2. Re-run tests and full-history secret scanning.
3. Create a fresh public branch or a squashed public initial commit.
4. Push to GitHub.
5. Confirm GitHub Actions passes.
6. Add README badges only after CI is green on the public repository.
7. Flip the repository visibility to public.
8. Re-check the rendered README, security policy, issue templates, and docs on GitHub.
