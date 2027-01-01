# MCP Toolkit

![CI](https://img.shields.io/github/actions/workflow/status/Sagargupta16/mcp-toolkit/ci.yml?branch=main&style=flat-square&label=CI)
![GitHub stars](https://img.shields.io/github/stars/Sagargupta16/mcp-toolkit?style=flat-square&cacheSeconds=86400)
![GitHub forks](https://img.shields.io/github/forks/Sagargupta16/mcp-toolkit?style=flat-square&cacheSeconds=86400)
![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)
![Last Commit](https://img.shields.io/github/last-commit/Sagargupta16/mcp-toolkit?style=flat-square&cacheSeconds=86400)
![Status](https://img.shields.io/badge/status-beta-orange?style=flat-square)

TypeScript middleware for MCP servers: authentication, rate limiting, caching and an origin check around your tools, plus a logger. One line per concern, and your tool handlers do not change.

<p>
<picture>
  <source media="(max-width: 1011px) and (prefers-color-scheme: dark)" srcset="docs/readme/install-dark-phone.svg">
  <source media="(max-width: 1011px)" srcset="docs/readme/install-light-phone.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/install-dark.svg">
  <img src="docs/readme/install-light.svg" width="880" alt="Left, a terminal: git clone, cd mcp-toolkit, npm install and npm run build. That builds five packages: auth, cache, cors, logger and rate-limit. Right, one MCP Inspector command starts examples/basic-auth-server.ts and calls its tool greet with the name Ada and an API key. The auth package checks the key, and the answer is: Hello, Ada! You have been successfully authenticated. The same call without the key gets: Missing API key in x-api-key header, isError true.">
</picture>
</p>

```bash
git clone https://github.com/Sagargupta16/mcp-toolkit
cd mcp-toolkit
npm install
npm run build
```

Then call an example server, once with the key and once without the last option:

```bash
npx -y @modelcontextprotocol/inspector --cli npx tsx examples/basic-auth-server.ts --method tools/call --tool-name greet --tool-arg name=Ada --metadata x-api-key=dev-api-key-12345
```

After that, [add the packages to your own server](#use-it-in-your-server). They are not on npm yet; the npm package called `mcp-toolkit` is another project.

**[How it works](#how-it-works) | [Packages](#packages) | [Use it in your server](#use-it-in-your-server) | [Options](#package-details) | [Performance](#performance) | [Limitations](#limitations-and-compatibility) | [Contribute](#contributing)**

## How It Works

<p>
<picture>
  <source media="(max-width: 1011px) and (prefers-color-scheme: dark)" srcset="docs/readme/how-it-works-dark-phone.svg">
  <source media="(max-width: 1011px)" srcset="docs/readme/how-it-works-light-phone.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/how-it-works-dark.svg">
  <img src="docs/readme/how-it-works-light.svg" width="880" alt="Five tool calls go into one server, where withCors wraps withAuth, withRateLimit, withCache and your tool. A new call passes all four layers, the tool runs, and Data for: tea comes back. The same call again is a cache hit: the same answer, and the tool does not run. One call too many stops at withRateLimit: Rate limited. Retry after 1.0s. A call without a key stops at withAuth: Missing API key in x-api-key header. A call from another site stops at withCors: Origin https://evil.example is not allowed. The three refused calls carry isError true.">
</picture>
</p>

1. **Each `withX(server, ...)` call wraps the tools you register after it.** The last one you apply is the innermost, so your code reads in the order in which a call travels.
2. **A refused call never reaches your tool.** The layer throws, and the SDK hands that to the client as a tool error: the message with `isError: true`. Over HTTP the status is still 200.
3. **A repeat is answered from the cache.** The key is the caller, the tool and its arguments. It still takes a rate limit token, because the limit is the layer outside the cache.

The five calls are a real run of the [HTTP server below](#a-complete-server), with a bucket of two tokens.

### Order matters

Apply the layers outermost first: cors, auth, rate limit, cache.

```typescript
withCors(server, { allowedOrigins: ["https://claude.ai"] }); // outermost, HTTP only
withAuth(server, { type: "api-key", keys: [apiKey] });
withRateLimit(server, { strategy: "token-bucket", maxTokens: 100, refillRate: 10 });
withCache(server, { strategy: "lru", ttl: 300, maxSize: 1000 }); // innermost
```

Getting this backwards is a data leak, not a style problem:

```typescript
// WRONG - cache is outside auth, so a cache hit returns before auth ever runs.
// An unauthenticated caller gets another user's cached response.
withCache(server, { strategy: "lru", ttl: 300 });
withAuth(server, { type: "api-key", keys: [apiKey] });
```

With auth applied first, `withCache` prefixes each key with the caller's `payload.sub`. What that is worth depends on the strategy: `api-key` reports the same `sub` (`"api-key-user"`) for every valid key, so all API key callers share one cache namespace. Use `jwt` or `custom` auth, which carry a `sub` per caller, when cached responses differ by caller. Behind the SDK's own bearer auth the key carries a digest of the token, beside the `sub` when there is one.

<details>
<summary><b>The path in detail: errors, Redis or Valkey, and the logger</b></summary>

There is no middleware runtime. Each `withX(server, options)` call replaces `server.tool` and `server.registerTool` with a version that wraps the handler before registering it, so a tool registered afterwards runs inside every layer applied so far. A guard on the returned `RegisteredTool` re-wraps a handler swapped in later through `update({ callback })`, so the layers cannot be dropped after registration.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/request-path-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/diagrams/request-path-light.svg">
  <img width="880" src="docs/diagrams/request-path-light.svg" alt="One tools/call through mcp-toolkit. An MCP client such as Claude or Cursor sends tools/call to the McpServer in your server process, over stdio or Streamable HTTP. The call then runs through the wrapped tool handler, outermost first: withCors (an Origin allowlist, HTTP only), withAuth (API key, JWT or custom), withRateLimit (token bucket), withCache (keyed by caller sub, tool and arguments), and on a cache miss your tool handler, registered after them. withCors, withAuth and withRateLimit can each deny the call with a thrown CorsError, AuthError or RateLimitError, which the SDK returns to the client as a tool error. The rate limit takes a token from, and the cache gets and sets entries (never isError results) in, an optional Redis or Valkey store shared by every replica; without one, state stays in process memory. The handler calls createLogger's logger, which is not a layer and writes JSON to stderr.">
</picture>

The spec behind the picture is [`docs/diagrams/request-path.yaml`](docs/diagrams/request-path.yaml), rendered with [orrery](https://github.com/Sagargupta16/orrery).

`@mcp-toolkit/logger` is not a layer: it is a plain logger that your handlers (and callbacks such as `onLimited`) call.

</details>

<details>
<summary><b>Design decisions</b></summary>

| Decision | Why |
|----------|-----|
| Patch the registration methods instead of the request router | `McpServer` has no per-call middleware hook (the SDK's own middleware is Express-level OAuth). Wrapping the handler at registration works on every transport without forking the SDK or replacing its `tools/call` handler. |
| Last applied runs innermost | It follows from wrapping at registration. Documented loudly because the wrong order puts the cache in front of auth. |
| Cache keys carry the caller's `sub`, or a digest of the SDK's bearer token | Without it one caller's identity-dependent response is served to the next. |
| `Origin` read only from real HTTP headers | `params._meta` is body content the caller writes, so trusting it would let any client name an allowed origin. |
| Credentials accepted from headers or `params._meta` | stdio has no headers; `_meta` is its only per-request channel. |
| Bounded rate-limit buckets (`maxBuckets`, idle eviction) | Bucket keys come from callers, so an unbounded map is a memory-exhaustion vector. |
| Stores take a `(args) => Promise` command function, not a Redis client | Keeps zero runtime dependencies, and node-redis, ioredis and Valkey clients all fit without an adapter package. |
| Redis token bucket is one Lua script using `TIME` | A read-then-write from Node would let two replicas spend the same token; the server clock removes host clock skew. Each bucket expires after one refill window, which bounds the key count. |
| Store errors fail the call | A rate limiter that lets traffic through when Redis is down is not a rate limiter. Wrap the cache store if you want it to fail open. |
| Logger defaults to `stderr` | On stdio, stdout is the JSON-RPC stream. |
| No internal shared package | Each package publishes on its own. The registration-patching block is copied into four packages and kept byte-identical. |

</details>

## Packages

| Package | What it does | Status |
|---------|--------------|--------|
| [`@mcp-toolkit/auth`](packages/auth/) | `withAuth` checks an API key, an HMAC-signed JWT or your own verifier before the tool runs | Beta |
| [`@mcp-toolkit/rate-limit`](packages/rate-limit/) | `withRateLimit` takes a token from a bucket for each call, one bucket for all callers or one per key | Beta |
| [`@mcp-toolkit/cache`](packages/cache/) | `withCache` answers a repeated call from memory, Redis or Valkey until its TTL ends | Beta |
| [`@mcp-toolkit/cors`](packages/cors/) | `withCors` rejects a call whose `Origin` header is not on your list (HTTP only) | Beta |
| [`@mcp-toolkit/logger`](packages/logger/) | `createLogger` writes JSON or text lines with levels to stderr or a file; it wraps nothing | Beta |

- **Zero runtime dependencies.** Each package is a single TypeScript file on Node's own `crypto`, `fs` and `Map`. The SDK is a peer dependency, never bundled.
- **Works past one process.** Pass a Redis or Valkey store and the cache and the rate limit are shared by every replica. The token bucket runs as one Lua script, so the limit stays exact under concurrency.
- **Tested.** 91 unit tests (`node --test`, no test framework) cover every package, including the ordering, header-lookup and bypass cases listed under [Limitations](#limitations-and-compatibility). 6 end-to-end tests drive a real `McpServer` from a real SDK `Client`, over the in-memory transport and over Streamable HTTP, and 4 more run the Redis stores against Redis 8 and Valkey 9 in CI.

It needs Node 20 or later and `@modelcontextprotocol/sdk` 1.x (the tests run on 1.32.1, the servers on this page also ran on 1.32.3). There is no Python version. The Inspector commands on this page need a newer Node: Inspector 2.21.0 asks for 22.23.4, 24.22.1 or 26.12.1 and later.

## Use It in Your Server

Build the clone first ([the four commands at the top](#mcp-toolkit)). These commands expect your project, here `my-server`, next to the clone.

<details open>
<summary><b>Link the packages from the clone</b></summary>

```bash
cd ../my-server
npm install @modelcontextprotocol/sdk zod
npm install ../mcp-toolkit/packages/auth ../mcp-toolkit/packages/rate-limit ../mcp-toolkit/packages/cache ../mcp-toolkit/packages/cors ../mcp-toolkit/packages/logger
```

npm links the folders, so `import { withAuth } from "@mcp-toolkit/auth"` works and a new `npm run build` in the clone is picked up at once. The clone has to stay where it is.

</details>

<details>
<summary><b>Copy them in as tarballs</b> (for CI, Docker or a team)</summary>

In the clone:

```bash
mkdir ../my-server/vendor
npm pack --workspaces --pack-destination ../my-server/vendor
```

In your project:

```bash
npm install @modelcontextprotocol/sdk zod
npm install ./vendor/mcp-toolkit-auth-0.3.4.tgz ./vendor/mcp-toolkit-cache-0.3.4.tgz
```

The other three are `mcp-toolkit-rate-limit`, `mcp-toolkit-cors` and `mcp-toolkit-logger`, with the same ending.

Commit `vendor/` and nobody else needs the clone.

</details>

<details>
<summary><b>Only one package</b></summary>

```bash
npm run build --workspace @mcp-toolkit/auth
cd ../my-server
npm install ../mcp-toolkit/packages/auth
```

No package needs another one. For a tarball: `npm pack --workspace @mcp-toolkit/auth`.

You can also copy the one source file, for example `packages/cache/src/index.ts`, into your project and import it from there. `auth` is the exception: it calls `require("crypto")`, so its source works only in a CommonJS project. The built package works in both.

</details>

<details>
<summary><b>Straight from the git URL</b> (does not work)</summary>

`npm install github:Sagargupta16/mcp-toolkit` gives you nothing to import: the root of the repo is a private workspace, and the compiled `dist/` folders are not in git. Use the clone or the tarballs.

</details>

### A complete server

This is `server.ts`, a stdio server with three layers and one tool:

```typescript
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { withAuth } from "@mcp-toolkit/auth";
import { withCache } from "@mcp-toolkit/cache";
import { withRateLimit } from "@mcp-toolkit/rate-limit";
import { createLogger } from "@mcp-toolkit/logger";

// Logs go to stderr by default, which is the only stream a stdio MCP server may
// write non-protocol bytes to.
const logger = createLogger({ level: "info", format: "json" });

const apiKey = process.env.MCP_API_KEY;
if (!apiKey) throw new Error("MCP_API_KEY is not set");

const server = new McpServer({ name: "my-server", version: "1.0.0" });

// Outermost first.
withAuth(server, { type: "api-key", keys: [apiKey] });
withRateLimit(server, { strategy: "token-bucket", maxTokens: 100, refillRate: 10 });
withCache(server, { strategy: "lru", ttl: 300, maxSize: 1000 });

// Tools registered from here on run inside every layer.
// inputSchema is a Zod raw shape (a plain object of Zod schemas), not JSON Schema.
// The deprecated `server.tool()` is wrapped the same way.
server.registerTool(
  "get-data",
  {
    description: "Fetch data with auth + cache + rate limiting",
    inputSchema: { query: z.string().describe("Search query") },
  },
  async ({ query }) => {
    logger.info("Fetching data", { query });
    return { content: [{ type: "text", text: `Data for: ${query}` }] };
  },
);

server.connect(new StdioServerTransport()).catch((error) => {
  logger.error("Failed to start", error as Error);
  process.exit(1);
});
```

Call it. Under stdio the key travels in the request's `_meta`:

```bash
npx -y @modelcontextprotocol/inspector --cli -e MCP_API_KEY=test-key npx tsx server.ts --method tools/call --tool-name get-data --tool-arg query=tea --metadata x-api-key=test-key
```

<details>
<summary><b>The same over HTTP, with all four layers</b> (the server in the picture)</summary>

`http-server.ts`:

```typescript
import { createServer } from "node:http";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";
import { z } from "zod";
import { withAuth } from "@mcp-toolkit/auth";
import { LRUCache, withCache } from "@mcp-toolkit/cache";
import { withCors } from "@mcp-toolkit/cors";
import { TokenBucket, withRateLimit } from "@mcp-toolkit/rate-limit";

const apiKey = process.env.MCP_API_KEY;
if (!apiKey) throw new Error("MCP_API_KEY is not set");

// Stateless HTTP makes a new McpServer for every request, so the cache and the
// bucket live out here. Created inside, they would be empty and full each time.
const cache = new LRUCache(1000, 300); // 1000 entries, 300 seconds
const bucket = new TokenBucket(2, 1); // 2 calls at once, then 1 per second

const makeServer = () => {
  const server = new McpServer({ name: "my-http-server", version: "1.0.0" });

  withCors(server, { allowedOrigins: ["https://claude.ai"] });
  withAuth(server, { type: "api-key", keys: [apiKey] });
  withRateLimit(server, { strategy: "token-bucket", store: { consume: () => bucket.consume() } });
  withCache(server, { strategy: "lru", store: cache });

  server.registerTool(
    "get-data",
    { description: "Fetch data", inputSchema: { query: z.string() } },
    async ({ query }) => ({ content: [{ type: "text", text: `Data for: ${query}` }] }),
  );
  return server;
};

createServer(async (req, res) => {
  const server = makeServer();
  const transport = new StreamableHTTPServerTransport({ sessionIdGenerator: undefined });
  res.on("close", () => {
    void transport.close();
    void server.close();
  });
  await server.connect(transport);
  await transport.handleRequest(req, res);
}).listen(3000, "127.0.0.1");
```

Start it (in PowerShell: `$env:MCP_API_KEY = "test-key"; npx tsx http-server.ts`):

```bash
MCP_API_KEY=test-key npx tsx http-server.ts
```

Call it from a second terminal. Over HTTP the key and the origin are real headers:

```bash
npx -y @modelcontextprotocol/inspector --cli http://127.0.0.1:3000/mcp --header "Origin: https://claude.ai" "X-API-Key: test-key" --method tools/call --tool-name get-data --tool-arg query=tea
```

Leave out a header or change the origin, and you get those refusals of the picture. The rate limit answer needs three calls within a second, faster than separate Inspector runs: lower the refill to `new TokenBucket(2, 0.05)` to see it.

</details>

<details>
<summary><b>Several replicas: share the cache and the limit in Redis or Valkey</b></summary>

By default the cache and the token buckets live in process memory, so three replicas behind a load balancer allow three times the rate limit and cache three times. Give both a store and they share one Redis or Valkey (`npm install redis`):

```typescript
import { createClient } from "redis";
import { withCache, redisCacheStore } from "@mcp-toolkit/cache";
import { withRateLimit, redisRateLimitStore } from "@mcp-toolkit/rate-limit";

const redis = await createClient({ url: process.env.REDIS_URL }).connect();
const command = (args: string[]) => redis.sendCommand(args);

withRateLimit(server, {
  strategy: "token-bucket",
  maxTokens: 60,
  refillRate: 1,
  store: redisRateLimitStore(command),
});
withCache(server, { strategy: "ttl", ttl: 300, store: redisCacheStore(command) });
```

The stores take a function that sends one command, not a client, so the packages keep zero runtime dependencies and any client works (ioredis: `(args) => redis.call(args[0]!, ...args.slice(1))`). The rate limit runs refill, take and write back as one `EVAL`, on the Redis server's clock, so two replicas cannot both spend the last token. Details in the [cache](packages/cache/README.md#sharing-the-cache-across-replicas) and [rate-limit](packages/rate-limit/README.md#one-limit-across-replicas) READMEs, and a runnable server in [examples/shared-state-redis.ts](examples/shared-state-redis.ts).

</details>

### Examples

Run one from the clone with `npx tsx examples/<file>`, or start it through the Inspector as at the top. The [examples README](examples/README.md) has the environment variables and raw JSON-RPC calls.

| File | What it shows |
|------|---------------|
| [basic-auth-server.ts](examples/basic-auth-server.ts) | API key auth, JWT auth, reading the auth context in a handler |
| [full-middleware-stack.ts](examples/full-middleware-stack.ts) | All five packages on one server |
| [production-server.ts](examples/production-server.ts) | Auth, rate limit, cache and logging with realistic tools and stats |
| [shared-state-redis.ts](examples/shared-state-redis.ts) | Cache and rate limit in Redis or Valkey, shared by every replica |

## Package Details

The options you reach for first. Every option, default and caveat is in the README of the package.

<details>
<summary><b>Auth</b>: API key, JWT or your own check</summary>

```typescript
// API Key
withAuth(server, { type: "api-key", header: "X-API-Key", keys: ["key1", "key2"] });

// JWT
withAuth(server, { type: "jwt", secret: process.env.JWT_SECRET!, algorithms: ["HS256"] });

// Custom
withAuth(server, { type: "custom", verify: async (token) => isValid(token) });
```

Pick one: each call adds a layer. The verified context is at `extra.auth` in your handler. More in the [auth README](packages/auth/README.md).

</details>

<details>
<summary><b>Rate limit</b>: a token bucket</summary>

```typescript
withRateLimit(server, {
  strategy: "token-bucket",
  maxTokens: 100,
  refillRate: 10,            // per second
  onLimited: (req) => logger.warn("Rate limited", { tool: req.toolName }),
});
```

Without `bucketKey` all callers share one bucket. More in the [rate-limit README](packages/rate-limit/README.md).

</details>

<details>
<summary><b>Cache</b>: LRU with a TTL</summary>

```typescript
withCache(server, {
  strategy: "lru",       // lru | ttl
  ttl: 300,              // seconds
  maxSize: 1000,         // max entries
  keyGenerator: (toolName, args) => `${toolName}:${JSON.stringify(args)}`,
});
```

Both strategy values are served by one LRU-with-TTL cache: an entry leaves when it exceeds `ttl` or when `maxSize` is reached, whichever comes first. `"ttl"` does not currently select a different eviction policy. More in the [cache README](packages/cache/README.md).

</details>

<details>
<summary><b>CORS</b>: an origin allowlist for HTTP and SSE</summary>

```typescript
import { withCors } from "@mcp-toolkit/cors";

withCors(server, {
  allowedOrigins: ["https://myapp.com"],
});
```

The origin is read only from the real HTTP headers the SDK exposes at `extra.requestInfo.headers`, case-insensitively. A caller cannot supply it through `params._meta`: that is JSON-RPC body content the caller writes, so honouring it would let any client name an allowed origin. A request with no origin is blocked whenever an allowlist is configured, which is why applying `withCors` to a stdio server rejects every call: stdio has no `Origin` to validate.

`allowedMethods` is optional and best-effort. The SDK's `RequestInfo` carries only `headers` and `url`, so a tool handler usually cannot see the HTTP method at all; when it is undetectable the request is allowed through. Enforce methods at your HTTP layer, not here. More in the [cors README](packages/cors/README.md).

</details>

<details>
<summary><b>Logger</b>: JSON or text, stderr or a file</summary>

```typescript
const logger = createLogger({
  level: "info",             // debug | info | warn | error
  format: "json",            // json | text
  transports: ["stderr", { type: "file", path: "./mcp-server.log" }],
});
```

Transports default to `["stderr"]`. Do not switch to `"stdout"` on a stdio server: per the [MCP stdio transport spec](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio) (2026-07-28 revision), the server "MUST NOT write anything to its `stdout` that is not a valid MCP message", and "MAY write UTF-8 strings to `stderr` for any logging purposes". A log line on stdout corrupts the JSON-RPC stream. `"stdout"` is only safe when the server does not speak MCP over stdio. More in the [logger README](packages/logger/README.md).

</details>

## Performance

The full stack (cors, api-key auth, rate limit, cache) adds a few microseconds to a tool call: 3.6 to 5.8 in four benchmark runs on a laptop. That is noise next to any tool that does I/O.

<details>
<summary><b>How it is measured, and the numbers per layer</b></summary>

[`bench/overhead.ts`](bench/overhead.ts) measures what the middleware adds to a tool call, two ways: calling the wrapped handler directly (the middleware's own cost) and calling a real `McpServer` from a real `Client` over the SDK's in-memory transport (what a tool call pays end to end, JSON-RPC and zod validation included). Every case is warmed up, then timed in 15 interleaved rounds; the tables show the median round.

```bash
npm run build
npm run bench
```

One run on 2026-10-18, Node 26.10.0, Windows 11, Intel Core i9-14900HX:

| Layers (handler level) | us per call | Added (us) |
|------------------------|------------:|-----------:|
| bare handler (baseline) | 0.16 | - |
| cors | 0.31 | 0.15 |
| auth (api-key) | 1.90 | 1.74 |
| auth (jwt HS256) | 10.94 | 10.78 |
| rate-limit | 0.46 | 0.30 |
| cache, every call a miss | 2.38 | 2.22 |
| cache, every call a hit | 1.31 | 1.15 |
| cors + auth (api-key) + rate-limit + cache (miss) | 5.57 | 5.41 |
| cors + auth (jwt) + rate-limit + cache (miss) | 16.01 | 15.85 |

| Through the SDK | us per `tools/call` | Added (us) |
|-----------------|--------------------:|-----------:|
| bare `McpServer` | 12.66 | - |
| auth + rate-limit + cache, cache miss | 20.50 | 7.84 |
| auth + rate-limit + cache, cache hit | 18.85 | 6.19 |

Read these as orders of magnitude, not exact figures: four runs on the same laptop the same day put the full api-key stack between 3.75 and 5.98 us, and one on 2026-12-31 (Node 26.13.1) at 2.45 us. What holds in every run is that the stack costs a few microseconds per call and that JWT verification is the most expensive layer (HMAC plus JSON parsing on every call). The Redis stores add one network round trip each and are not in these tables.

</details>

## Limitations and Compatibility

This is beta software. What does not work yet, stated plainly:

- **Tool registration only.** The middleware patches `server.tool()` and `server.registerTool()`. It does not intercept resources, prompts, or completions, so those run unauthenticated and unlimited.
- **Task-based tool handlers are not wrapped.** A handler registered as an object with a `createTask` method (the SDK's task execution shape) is not a function, so the patch forwards it untouched and no middleware runs for that tool.
- **SDK 1.x only.** The SDK v2 split packages (`@modelcontextprotocol/server`) are not supported yet. On 2.6.0 TypeScript rejects the server, and `withAuth` does not find a key sent in `_meta`, so it refuses the call.
- **Credentials come from request metadata, not from a session.** A credential is looked up in the HTTP headers at `extra.requestInfo.headers` (Streamable HTTP and SSE) or in the MCP request's `params._meta` (the only per-request channel stdio offers). `params._meta` is caller-written body content, which is fine for a credential the caller has to present anyway, but it is why the `withCors` origin check ignores it. There is no session-level authentication and no integration with the SDK's own OAuth support.
- **The `api-key` strategy does not distinguish callers.** Every valid key authenticates as one subject (`"api-key-user"`), so per-caller behaviour that keys off `payload.sub` -- notably cache scoping -- treats all API key holders as one caller. Use `jwt` or `custom` auth for a real per-caller identity.
- **The JWT verifier is HMAC-only.** `HS256`, `HS384` and `HS512` are verified with Node's `crypto`. `RS*`, `ES*` and `PS*` throw; use `type: "custom"` with a real library such as [`jose`](https://github.com/panva/jose) for asymmetric algorithms.
- **`withCors` is an origin allowlist, not CORS.** It is evaluated per tool call, so there is no preflight handling and no response headers, and it cannot reliably see the HTTP method. Under stdio there is no origin at all, so an allowlist blocks everything.
- **State is in-process memory unless you pass a store.** By default cache entries and token buckets belong to one `McpServer` object, so nothing is shared across workers, replicas, or restarts. A stateless HTTP server that makes a new `McpServer` for each request never gets a cache hit or reaches a limit that way: keep the state outside, as in the [HTTP server above](#a-complete-server). The built-in Redis / Valkey stores fix it for the cache and the rate limit; there is no store for anything else.
- **The cache `strategy` field does not change eviction.** `"lru"` and `"ttl"` both use one LRU-with-TTL cache.

## Contributing

Contributions welcome - new middleware, bug fixes, or docs improvements.

1. Fork this repo
2. Create a feature branch (`git checkout -b feat/my-middleware`)
3. Add your code with tests
4. Submit a PR

See [CONTRIBUTING.md](CONTRIBUTING.md) for full guidelines.

## More AI Developer Tools

| Project | Description |
|---------|-------------|
| [claude-cost-optimizer](https://github.com/Sagargupta16/claude-cost-optimizer) | One command grades your Claude Code setup and prices your last 30 days of usage |
| [ai-git-hooks](https://github.com/Sagargupta16/ai-git-hooks) | AI-powered git hooks - auto-review diffs, generate commit messages, security scanning |
| [agent-recipes](https://github.com/Sagargupta16/agent-recipes) | Copy-paste recipes for AI coding agents (Claude Code, Codex, Grok Build, Copilot): task prompts as skills, subagents, hooks and MCP configs |

## License

[MIT](LICENSE)
