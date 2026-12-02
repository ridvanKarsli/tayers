# Contributing

Thanks for your interest. Issues and pull requests are welcome, in English or Turkish.

## Ground rules

- Keep the three projects separate: `analysis/` computes, `backend/` owns the schema and serves the API, `frontend/` only calls the API.
- Only the backend changes the database schema, through a new Flyway migration. Never edit a migration that has run.
- The analysis engine and the site make no calls to external services at runtime.
- Visible site text is Turkish; code, comments and commit messages are English.
- Record any assumption or threshold change in [docs/DECISIONS.md](docs/DECISIONS.md) (newest on top).
- Scores are never presented as certain; keep the warning language.

## Before opening a pull request

Run the tests of the project you changed (see [docs/gelistirme-gunlugu.md](docs/gelistirme-gunlugu.md)); CI runs each project separately. Keep changes focused, and describe what changed and why.

## Data

Do not commit raw or processed data, `.env` files or TÜİK files. See [docs/LICENSES.md](docs/LICENSES.md) for data terms.
