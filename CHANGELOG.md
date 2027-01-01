# Changelog

Versions before `0.2.0` were numbered inconsistently: entries below were tagged `1.0.0`,
`1.1.0` and `1.1.1` in this file while every published artifact stayed on `0.1.x`. They
are left as written rather than rewritten. From `0.2.0` on, the root `package.json` and
all five `packages/*/package.json` carry one version, and it matches the heading here.

## [0.3.4] - 2027-01-01

### Security

- `withAuth` with `type: "custom"` let a call through when `verify` returned `null`,
  `undefined` or another falsy value, which is what a lookup returns for an unknown token.
  Only an `AuthPayload` or `true` is accepted now.
- `withAuth` with `type: "jwt"` accepted an empty `secret`, so a blank `JWT_SECRET=` line
  let anyone sign a valid token. It throws at setup now, as `api-key` does for an empty key
  list.
- The JWT verifier skipped an `exp` or `nbf` that was not a number, so an expired token with
  a string `exp` never expired. Such a token is refused, and a token is refused from the
  second of its `exp` on, not one second later (RFC 7519).
- `withCache` served one caller's answer to another when `payload.sub` was a number, when a
  JWT had no `sub`, or when a `custom` verifier returned `true`. `payload.sub` is now always
  a string of that caller: a number is converted, and a missing or empty one becomes
  `credential:<sha256 of the credential>` (it was `"unknown"` or `"custom-user"`).
- `withCache` ignored the SDK's own bearer auth, so signed-in users shared entries. The key
  now carries a digest of the token in `extra.authInfo`, beside the `sub` when there is one.
- The logger's `text` format wrote line breaks and ANSI codes of a message or an error as
  they came, so caller text could forge a log line. Control characters (C0, DEL, C1) and the
  Unicode line separators are escaped now, in the data too, and of an error's stack only the
  frame lines are printed.

### Changed

- The rate-limit README no longer suggests the whole `X-Forwarded-For` header or the session
  id as a bucket key. A caller who sends a new value on each call got a new, full bucket each
  time. It shows the verified `sub` first, and the last entry of the header behind a proxy.

## [0.3.3] - 2026-10-24

### Security

- Lockfile bumps for transitive dev dependencies of `@modelcontextprotocol/sdk`:
  `body-parser` 2.3.0 to 2.4.0 (GHSA-27r3-jxmh-p828, with `qs` 6.16.0 to 6.16.1),
  `fast-uri` 4.2.1 to 4.2.3 (GHSA-w74x-v6f9-j3xg, GHSA-wjr9-j795-jxcr,
  GHSA-xhq7-xmqj-769h, GHSA-333x-w4r6-6crp) and `ip-address` 10.7.3 to 10.7.4
  (GHSA-rxp7-6hxx-x8q5, CVE-2026-111997). The packages have no runtime dependencies,
  so nothing they ship changes.

## [0.3.2] - 2026-10-24

### Changed

- Redrew the README architecture diagram with orrery 0.12.0's 64 px icons (they were
  48 px). The spec, `docs/diagrams/request-path.yaml`, is unchanged; only the light and
  dark SVGs were re-rendered. No code changes.

## [0.3.1] - 2026-10-21

### Changed

- The README architecture diagram is now an orrery figure,
  `docs/diagrams/request-path.yaml`, rendered to light and dark SVGs that follow the
  reader's theme. It draws the same call path as the Mermaid flowchart it replaces, plus
  what that one left out: `withCors` belongs on HTTP transports only, the handler is
  registered after the `withX` calls, and the store is outside the server process.
  Every box carries the file and line it comes from. No code changes.

## [0.3.0] - 2026-10-18

### Added

- Pluggable stores for the cache and the rate limit. `withCache` takes a `store`
  (`CacheStore`: `get` and `set`, sync or async) and `withRateLimit` takes a `store`
  (`RateLimitStore`: `consume`). Without one, behaviour is unchanged.
- `redisCacheStore` and `redisRateLimitStore`, for Redis 5+ and Valkey. Both take a
  function that sends one command (`(args) => client.sendCommand(args)` for node-redis),
  so the packages still have no runtime dependencies. The token bucket runs as one Lua
  script on the Redis clock, so concurrent replicas cannot overspend it, and each bucket
  expires after one refill window. Cache entries are JSON with a `PX` expiry.
- End-to-end tests (`npm run test:e2e`): a real `McpServer` and SDK `Client` over the
  in-memory transport (auth, rate limit, cache, schema-less tools, `update({ callback })`)
  and over Streamable HTTP (Origin and API key as real headers), plus Redis store tests
  that run when `REDIS_URL` is set. A new CI job runs them against Redis 8 and Valkey 9
  service containers.
- `bench/overhead.ts` (`npm run bench`): per-call middleware overhead at handler level
  and through the SDK. Results are in the README.
- `examples/shared-state-redis.ts`: a stdio server whose cache and rate limit live in
  Redis.
- `scripts/check-release.mjs`: confirms every manifest carries one version, the changelog
  has a heading for it and, when given, the tag matches. Nothing is published to npm yet:
  the `@mcp-toolkit` scope belongs to an npm org this account is not a member of, so
  there is no release workflow until the scope is settled.

### Changed

- Package manifests carry `homepage`, `bugs`, `engines` and `publishConfig.access: public`.
- `getCache(server)` returns `undefined` when `withCache` was given a `store`.
- Dev dependency: `redis` 6.3.0, used only by the tests and the example.
- Tests: 85 unit (was 78) and 10 end-to-end.

## [0.2.1] - 2026-10-18

### Fixed

- `withCache` no longer caches a tool result that has `isError: true`. MCP tools report
  failure that way rather than by throwing, so a transient failure used to be replayed
  from the cache for the whole TTL. Reproduced against a real `McpServer` on SDK 1.31.0:
  the first call failed, and the retry got the cached failure without the handler
  running again.
- The JSON logger no longer lets `data` or `defaultMeta` overwrite `timestamp`, `level`
  or `message`. `logger.info("x", { level: "error" })` used to emit an entry labelled
  `error`.
- CI declares `permissions: contents: read` at the workflow level, which closes the two
  open `actions/missing-workflow-permissions` code scanning alerts. The `security` job
  keeps its own wider grant.

### Changed

- Dev dependencies: `@modelcontextprotocol/sdk` 1.32.1, `hono` 4.13.13, `zod` 4.6.7,
  `@hono/node-server` 2.1.5, `@types/node` 25.9.9.
- The root and package README examples use `server.registerTool()`, the SDK's current
  API, instead of the deprecated `server.tool()`. Both are still wrapped.
- The README architecture diagram is now a Mermaid flowchart of the real call path. The
  old one drew the logger as a layer between the cache and the server, which it is not.
  Added a design decisions table and a compatibility note (SDK 1.x; the v2
  `@modelcontextprotocol/server` packages are not supported yet).
- The stdio logging quote now cites the 2026-07-28 MCP spec revision.
- Tests: 78 (was 76).

## [0.2.0] - 2026-09-06

### Fixed

- `McpServerLike` no longer rejects a real `McpServer`. The `tool` signature was narrow
  enough that parameter contravariance made all four `withX(server, ...)` calls a type
  error from strict TypeScript (`withAuth`, `withCache`, `withCors`, `withRateLimit`;
  the logger ships no server middleware).
- Middleware now wraps `server.registerTool()` in addition to the deprecated
  `server.tool()`. Tools registered through the current SDK API previously bypassed auth,
  rate limiting, caching and origin checks silently.
- A handler replaced after registration is wrapped too. `registerTool` returns a
  `RegisteredTool` whose `update({ callback })` assigns to `registered.handler`, which
  installed an unwrapped handler and dropped the middleware.
- Tools registered without an `inputSchema` are no longer skipped. The SDK invokes those
  handlers as `handler(extra)` with no params object, and every wrapper read `extra` only
  from arity two up: auth and origin checks saw no credential and no headers and rejected
  every call, and the cache keyed off request internals so it never hit.
- Credentials are resolved from the places the SDK actually puts them: HTTP headers at
  `extra.requestInfo.headers`, then the request's `params._meta`. Lookups are
  case-insensitive, and a header delivered as a single-element array now resolves
  (`IsomorphicHeaders` allows `string[]`); a repeated header is treated as absent rather
  than resolved to one of its values.
- `withCors` takes the `Origin` only from `extra.requestInfo.headers`. It previously fell
  back to `extra._meta`, which is JSON-RPC body content the caller writes, so any client
  could name an allowed origin and satisfy the allowlist.
- `withCors` no longer rejects every request when `allowedMethods` is set. A tool handler
  usually cannot see the HTTP method, so an undetectable method now fails open.
- `createLogger` defaults to the `stderr` transport instead of `stdout`. Under the stdio
  transport, stdout carries JSON-RPC only, so the previous default corrupted the session.
- Per-key rate limit buckets are now bounded by a `maxBuckets` cap (default 5000) plus
  idle eviction after a full refill window. The map previously grew without limit from
  caller-supplied keys.
- `withAuth` with an `api-key` strategy now rejects an empty or all-undefined `keys` list
  at configuration time instead of throwing a confusing `TypeError` on the first request.
- The README Quick Start and all three examples now pass Zod raw shapes for tool
  parameters. The JSON Schema objects they used threw at registration on SDK 1.x.
- Both `.github/PULL_REQUEST_TEMPLATE.md` and `.github/pull_request_template.md` were
  tracked; the duplicate index entry is gone.
- Issue template contact links pointed at a nonexistent `prsagar16` account.

### Added

- Tests. 76 of them across the five packages, run by `node --test`. The per-package test
  script used a `dist/**/*.test.js` glob that `sh` cannot expand recursively, so it could
  never have matched a compiled test.
- A README per package, plus an `examples/README.md` covering prerequisites, environment
  variables and how to exercise a running server.
- README sections on middleware ordering and on the toolkit's limitations.
- `maxBuckets` option on `withRateLimit`.
- CI now typechecks the repo (`run-typecheck: true`) and compiles `examples/` in a
  dedicated job, on Node 24 to match `.nvmrc`.

### Changed

- All packages and the root are versioned `0.2.0`, including in `package-lock.json`.
- `bucketKey` on `withRateLimit` receives the SDK's `extra` object directly. It used to be
  handed `extra.meta ?? extra`, a key the SDK never sets, and the README example keyed off
  `sessionId` without saying that stdio leaves it undefined for every caller.
- `.editorconfig` and `.prettierrc` now say 2-space indent, matching the code.
- Removed `.maintenance`, `.python-version` and `.dockerignore`, none of which applied to
  this repo.

## [1.1.1] - 2026-09-02

- Bump hono to 4.13.5, fast-uri to 3.1.7, ip-address to 10.7.0 to patch Dependabot security alerts

## [1.1.0] - 2026-03-16

- Add PR template for standardized PRs
- Fix repo URLs, update Node engine

## [1.0.0] - 2026-03-09

- Add CORS middleware package with configurable allowed methods

## [0.1.0] - 2026-03-04

- Initial release: MCP middleware monorepo
- Packages: auth, cache, rate-limit, logger
- Production-ready middleware for MCP servers
