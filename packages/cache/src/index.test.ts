/**
 * Tests for @mcp-toolkit/cache.
 *
 * The middleware tests run against a minimal fake server rather than the real
 * `McpServer`, so the suite needs neither the SDK nor zod at test time.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { getCache, LRUCache, redisCacheStore, withCache } from "./index.js";

type Handler = (...args: unknown[]) => unknown;

interface FakeServer {
  tool: (...args: any[]) => any;
  registerTool: (...args: any[]) => any;
  handlers: Map<string, Handler>;
}

/** The `RegisteredTool` shape the SDK returns: `update` assigns to `handler`. */
interface FakeRegisteredTool {
  name: string;
  handler: Handler;
  update: (updates: { callback?: Handler }) => void;
}

function fakeServer(): FakeServer {
  const handlers = new Map<string, Handler>();
  const record = (...args: unknown[]): FakeRegisteredTool => {
    const name = args[0] as string;
    const registered: FakeRegisteredTool = {
      name,
      handler: args[args.length - 1] as Handler,
      update: (updates) => {
        if (updates.callback) registered.handler = updates.callback;
      },
    };
    handlers.set(name, registered.handler);
    return registered;
  };
  return { handlers, tool: record, registerTool: record };
}

const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));

// ---------------------------------------------------------------------------
// LRUCache
// ---------------------------------------------------------------------------

test("LRUCache: hit and miss are counted", () => {
  const cache = new LRUCache<string>(10, 0);

  assert.equal(cache.get("a"), undefined);
  cache.set("a", "1");
  assert.equal(cache.get("a"), "1");

  const stats = cache.stats();
  assert.equal(stats.hits, 1);
  assert.equal(stats.misses, 1);
  assert.equal(stats.hitRate, 0.5);
});

test("LRUCache: entries go stale after the TTL", async () => {
  const cache = new LRUCache<string>(10, 0.02); // 20ms
  cache.set("a", "1");
  assert.equal(cache.has("a"), true);

  await sleep(40);
  assert.equal(cache.get("a"), undefined, "entry should be stale");
  assert.equal(cache.size, 0, "stale entry should be dropped on access");
});

test("LRUCache: ttl of 0 disables expiry", async () => {
  const cache = new LRUCache<string>(10, 0);
  cache.set("a", "1");
  await sleep(20);
  assert.equal(cache.get("a"), "1");
});

test("LRUCache: evicts the least recently used entry at capacity", () => {
  const cache = new LRUCache<string>(2, 0);
  cache.set("a", "1");
  cache.set("b", "2");

  // Touch "a" so "b" becomes the least recently used entry.
  assert.equal(cache.get("a"), "1");
  cache.set("c", "3");

  assert.equal(cache.size, 2);
  assert.equal(cache.get("b"), undefined, "b was least recently used");
  assert.equal(cache.get("a"), "1");
  assert.equal(cache.get("c"), "3");
});

test("LRUCache: prune removes every expired entry eagerly", async () => {
  const cache = new LRUCache<string>(10, 0.02);
  cache.set("a", "1");
  cache.set("b", "2");
  await sleep(40);

  assert.equal(cache.prune(), 2);
  assert.equal(cache.size, 0);
});

test("LRUCache: rejects a maxSize below 1", () => {
  assert.throws(() => new LRUCache(0), RangeError);
});

// ---------------------------------------------------------------------------
// withCache
// ---------------------------------------------------------------------------

test("withCache: a repeated call with the same args skips the handler", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  let calls = 0;
  server.tool("get", "d", {}, () => {
    calls += 1;
    return { calls };
  });

  const first = await server.handlers.get("get")!({ q: "x" }, {});
  const second = await server.handlers.get("get")!({ q: "x" }, {});

  assert.equal(calls, 1, "second call should be served from cache");
  assert.deepEqual(first, second);
});

test("withCache: an isError result is not cached", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  let calls = 0;
  server.tool("get", "d", {}, () => {
    calls += 1;
    return calls === 1 ? { isError: true, calls } : { calls };
  });

  const failed = await server.handlers.get("get")!({ q: "x" }, {});
  const retried = await server.handlers.get("get")!({ q: "x" }, {});

  assert.deepEqual(failed, { isError: true, calls: 1 });
  assert.deepEqual(retried, { calls: 2 }, "a failure must not be replayed from cache");
});

test("withCache: different args are cached separately", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  let calls = 0;
  server.tool("get", "d", {}, () => {
    calls += 1;
    return { calls };
  });

  await server.handlers.get("get")!({ q: "x" }, {});
  await server.handlers.get("get")!({ q: "y" }, {});

  assert.equal(calls, 2);
});

test("withCache: argument order does not change the cache key", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  let calls = 0;
  server.tool("get", "d", {}, () => {
    calls += 1;
    return { calls };
  });

  await server.handlers.get("get")!({ a: 1, b: 2 }, {});
  await server.handlers.get("get")!({ b: 2, a: 1 }, {});

  assert.equal(calls, 1);
});

test("withCache: entries are scoped to the authenticated caller", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  const seen: string[] = [];
  server.tool("whoami", "d", {}, (_params: unknown, extra: Record<string, unknown>) => {
    const auth = extra["auth"] as { payload: { sub: string } };
    seen.push(auth.payload.sub);
    return { sub: auth.payload.sub };
  });

  const call = (sub: string): unknown =>
    server.handlers.get("whoami")!({}, { auth: { payload: { sub } } });

  const alice = await call("alice");
  const bob = await call("bob");

  assert.deepEqual(seen, ["alice", "bob"], "bob must not be served alice's cached response");
  assert.deepEqual(alice, { sub: "alice" });
  assert.deepEqual(bob, { sub: "bob" });
});

test("withCache: entries are scoped to the token of the SDK's own bearer auth", async () => {
  const data = new Map<string, unknown>();
  const server = withCache(fakeServer(), {
    strategy: "lru",
    store: { get: (key) => data.get(key), set: (key, value) => void data.set(key, value) },
  });
  let calls = 0;
  server.tool("whoami", "d", {}, () => ({ calls: ++calls }));

  // One app, so one clientId for both users.
  const call = (token: string): unknown =>
    server.handlers.get("whoami")!({}, { authInfo: { token, clientId: "web", scopes: [] } });

  assert.deepEqual(await call("token-a"), { calls: 1 });
  assert.deepEqual(await call("token-b"), { calls: 2 }, "b must not be served a's response");
  assert.deepEqual(await call("token-a"), { calls: 1 }, "the same token still hits");
  assert.ok(![...data.keys()].some((key) => key.includes("token-a")), "no raw token in a key");
});

test("withCache: a shared sub does not hide the token of the SDK's bearer auth", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  let calls = 0;
  server.tool("whoami", "d", {}, () => ({ calls: ++calls }));

  // `requireBearerAuth` per user, then `withAuth` with one API key as a second gate.
  const call = (token: string): unknown =>
    server.handlers.get("whoami")!(
      {},
      { auth: { payload: { sub: "api-key-user" } }, authInfo: { token } },
    );

  assert.deepEqual(await call("token-a"), { calls: 1 });
  assert.deepEqual(await call("token-b"), { calls: 2 }, "b must not be served a's response");
  assert.deepEqual(await call("token-a"), { calls: 1 }, "the same token still hits");
});

test("withCache: tools registered via registerTool are cached too", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  let calls = 0;
  server.registerTool("get", { description: "d", inputSchema: {} }, () => {
    calls += 1;
    return { calls };
  });

  await server.handlers.get("get")!({ q: "x" }, {});
  await server.handlers.get("get")!({ q: "x" }, {});

  assert.equal(calls, 1);
});

test("withCache: a schema-less tool hits its own cache entry", async () => {
  // A tool registered without an inputSchema is invoked as handler(extra): one
  // argument, no params object. Keying off that object mixed per-request
  // internals such as requestId into the key, so no call ever hit.
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  let calls = 0;
  server.registerTool("now", { description: "d" }, () => {
    calls += 1;
    return { calls };
  });

  const first = await server.handlers.get("now")!({ requestId: 1, signal: {} });
  const second = await server.handlers.get("now")!({ requestId: 2, signal: {} });

  assert.equal(calls, 1, "the second call should be served from cache");
  assert.deepEqual(first, second);
});

test("withCache: a handler swapped in after registration is still cached", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  const registered = server.registerTool("get", {
    description: "d",
    inputSchema: {},
  }, () => ({ calls: 0 })) as FakeRegisteredTool;

  let calls = 0;
  registered.update({
    callback: () => {
      calls += 1;
      return { calls };
    },
  });

  await registered.handler({ q: "x" }, {});
  await registered.handler({ q: "x" }, {});

  assert.equal(calls, 1, "the replacement handler is wrapped, so the repeat call hits");
});

test("withCache: getCache exposes the live cache for invalidation", async () => {
  const server = withCache(fakeServer(), { strategy: "lru", ttl: 60, maxSize: 10 });
  let calls = 0;
  server.tool("get", "d", {}, () => {
    calls += 1;
    return { calls };
  });

  await server.handlers.get("get")!({ q: "x" }, {});
  const cache = getCache(server);
  assert.ok(cache, "cache should be attached to the server");
  cache!.clear();
  await server.handlers.get("get")!({ q: "x" }, {});

  assert.equal(calls, 2, "clearing the cache should force a re-run");
});

test("withCache: a custom keyGenerator is used", async () => {
  const server = withCache(fakeServer(), {
    strategy: "lru",
    ttl: 60,
    maxSize: 10,
    keyGenerator: (toolName) => toolName, // ignore args entirely
  });
  let calls = 0;
  server.tool("get", "d", {}, () => {
    calls += 1;
    return { calls };
  });

  await server.handlers.get("get")!({ q: "x" }, {});
  await server.handlers.get("get")!({ q: "different" }, {});

  assert.equal(calls, 1, "the custom key ignores args, so this is a cache hit");
});

// ---------------------------------------------------------------------------
// Pluggable store
// ---------------------------------------------------------------------------

test("withCache: a custom async store is read and written with the ttl", async () => {
  const data = new Map<string, unknown>();
  const ttls: number[] = [];
  const server = withCache(fakeServer(), {
    strategy: "ttl",
    ttl: 42,
    store: {
      get: async (key) => data.get(key),
      set: async (key, value, ttlSeconds) => {
        data.set(key, value);
        ttls.push(ttlSeconds);
      },
    },
  });
  let calls = 0;
  server.tool("get", "d", {}, () => {
    calls += 1;
    return { calls };
  });

  await server.handlers.get("get")!({ q: "x" }, { auth: { payload: { sub: "alice" } } });
  const second = await server.handlers.get("get")!({ q: "x" }, { auth: { payload: { sub: "alice" } } });

  assert.equal(calls, 1, "the second call is served from the custom store");
  assert.deepEqual(second, { calls: 1 });
  assert.deepEqual([...data.keys()], ['sub:alice|get:{"q":"x"}']);
  assert.deepEqual(ttls, [42]);
  assert.equal(getCache(server), undefined, "no in-memory cache is created with a store");
});

test("withCache: an isError result is not written to a custom store", async () => {
  let writes = 0;
  const server = withCache(fakeServer(), {
    strategy: "ttl",
    store: { get: () => undefined, set: () => void writes++ },
  });
  server.tool("get", "d", {}, () => ({ isError: true, content: [] }));

  await server.handlers.get("get")!({}, {});
  assert.equal(writes, 0);
});

test("redisCacheStore: GET and SET PX with a prefix, JSON round trip", async () => {
  const sent: string[][] = [];
  const db = new Map<string, string>();
  const store = redisCacheStore(
    async (args) => {
      sent.push(args);
      if (args[0] === "SET") db.set(args[1]!, args[2]!);
      return args[0] === "GET" ? (db.get(args[1]!) ?? null) : "OK";
    },
    { prefix: "p:" },
  );

  assert.equal(await store.get("k"), undefined, "a null reply is a miss");
  await store.set("k", { content: [{ type: "text", text: "hi" }] }, 1.5);
  assert.deepEqual(await store.get("k"), { content: [{ type: "text", text: "hi" }] });
  await store.set("forever", 1, 0);

  assert.deepEqual(sent[1], ["SET", "p:k", '{"content":[{"type":"text","text":"hi"}]}', "PX", "1500"]);
  assert.deepEqual(sent[3], ["SET", "p:forever", "1"], "ttl 0 sets no expiry");
});
