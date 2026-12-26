# Notes for coding agents

- Source of truth: `Cesium-Kitchen-Implementation-Spec.md`. Work checkpoint by checkpoint
  (§15). Record deviations in `docs/DECISIONS.md` and results in
  `docs/IMPLEMENTATION_STATUS.md`. Never report a test as passing unless you ran it.
- Keep `docs/CHECKLIST.md` (checkpoint and acceptance-test checklist) current: tick
  items as they are verified and update the "Current" line at the end of every
  checkpoint.
- Use synthetic data only. Never deploy, push, or touch real servers or credentials
  without explicit owner approval.
- Run `make verify` before claiming work is done. Integration tests need PostgreSQL
  (`make db-start`); SQLite is not a substitute.
- Backend: type-hint every signature (mypy strict). Stock mutations go through service
  functions in transactions, never through route handlers. Use Alembic migrations, never
  `create_all`. Errors use `app.errors.ApiError` and the §5.3 envelope.
- Frontend: TypeScript strict. Feature code imports platform pieces only from
  `src/platform/index.ts` (ESLint enforces this). Use the generated API client
  (`make openapi`); never hand-write API types.
- Logging: never log secrets, cookies, request bodies, inventory names, or notes. Access
  logs record route templates, not raw paths.
