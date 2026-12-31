# CLAUDE.md

> Stacks on the workspace root `CLAUDE.md`, which loads by itself. Only what the code does not show.

Public monorepo of middleware packages (`@mcp-toolkit/*`: auth, cache, rate-limit, logger, cors) for MCP servers built with the TypeScript SDK. Beta, and not on npm: users clone it and build from source.

## Run and check

```
npm install
npm run build                 # first: tests and examples run against dist/
npm run lint                  # per-package tsc --noEmit; there is no ESLint or Biome
npm run typecheck             # packages only
npm test                      # unit tests on a fake server object, no SDK or zod needed
npm run typecheck:examples    # examples import the packages by name
npm run test:e2e              # real McpServer and Client
```

CI runs all of these. The Redis tests in `test/redis.test.ts` skip unless `REDIS_URL` is set; CI runs them against Redis and Valkey. Locally without Docker, `uv run --with "fakeredis[lua]"` with `fakeredis.TcpFakeServer` gives a RESP server that runs the Lua script.

npm workspaces with a committed `package-lock.json`: keep npm, CI and the scripts assume it.

## Not visible in the code

- The `@mcp-toolkit` npm scope already exists and Sagar is not a member (`npm team ls mcp-toolkit` returned 403), so publishing under these names fails. Settle the scope (join it, or rename) before adding any release workflow.
- No release workflow exists. Before a tag, `node scripts/check-release.mjs vX.Y.Z` checks that every manifest has one version and CHANGELOG has its heading.
- `.nvmrc` pins Node 26, but the shared `node-ci` job runs 24; the examples and e2e jobs run 26.
- The README figure is generated from `docs/diagrams/request-path.yaml` (command in its header). Edit the spec, never the SVGs.
- The two animated README pictures in `docs/readme/` are drawn by `python scripts/build_pictures.py`, which checks its quotes against the source and the README. Edit the script, never the SVGs.

## Gotchas

- The `withX` calls wrap tools registered after them, and the last one applied runs innermost, so apply auth before cache.
- The block at the bottom of auth, cache, cors and rate-limit (`splitHandlerArgs`, `McpServerLike`, `patchToolRegistrars`, `guardRegisteredHandler`) is duplicated on purpose (no internal package dependency), identical apart from the `withX` name in one doc comment. Change all four together.
- `RedisCommand` and the Redis store pattern are likewise in both cache and rate-limit. The stores take a command function, never a client, so no package gains a runtime dependency; keep it that way.
- `extra` is the last handler argument, and the only one for a tool with no `inputSchema`: use `splitHandlerArgs`, never `handlerArgs[0]`.
- Header extraction is per package on purpose: auth accepts a credential from `requestInfo.headers` or `params._meta`; cors takes the origin from `requestInfo.headers` only, because `_meta` is written by the caller.
- Tool params are Zod raw shapes, never JSON Schema.
- The README examples are the API contract: check `packages/*/src/index.ts` before changing what the README says a package does.
