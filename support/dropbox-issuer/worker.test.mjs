import assert from "node:assert/strict";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { Miniflare, convertV4MiniflareOptions } from "miniflare";

test("issue windows, concurrent allowances, Dropbox requests, and global limits", async () => {
  const files = [];
  const credentials = { INTAKE_DROPBOX_APP_KEY: "key", INTAKE_DROPBOX_APP_SECRET: "secret", INTAKE_DROPBOX_REFRESH_TOKEN: "refresh" };
  const open = { limit: 2, expires: "2099-01-01T00:00:00Z" };
  const runtime = new Miniflare(convertV4MiniflareOptions({
    scriptPath: fileURLToPath(new URL("./worker.mjs", import.meta.url)),
    modules: true, compatibilityDate: "2026-01-01",
    durableObjects: { QUOTAS: { className: "UploadQuotas", useSQLite: true } },
    bindings: { ...credentials, DROPBOX_APP_KEY: "old-key", DROPBOX_APP_SECRET: "old-secret", DROPBOX_REFRESH_TOKEN: "old-refresh", DAILY_LIMIT: "3", OPEN_ISSUES: {
      490: { ...open, destination: "app-folder" }, 491: open, 492: { ...open, expires: "2000-01-01T00:00:00Z" },
    } },
    outboundService: async request => {
      if (request.url === "https://api.dropboxapi.com/oauth2/token") {
        const form = new URLSearchParams(await request.text());
        assert.ok(["old-refresh", "refresh"].includes(form.get("refresh_token")));
        return Response.json({ access_token: form.get("refresh_token") });
      }
      assert.equal(request.url, "https://api.dropboxapi.com/2/files/get_temporary_upload_link");
      const options = await request.json();
      assert.equal(request.headers.get("Authorization"), options.commit_info.path.startsWith("/Incoming/490-") ? "Bearer old-refresh" : "Bearer refresh");
      assert.equal(options.commit_info.mode, "add");
      assert.equal(options.commit_info.autorename, false);
      assert.ok(options.duration > 0 && options.duration <= 14400);
      files.push(options.commit_info.path);
      return Response.json({ link: "https://content.dropboxapi.com/apitul/1/" + files.length });
    },
  }));
  const call = (issue, options = { method: "POST" }) => runtime.dispatchFetch(
    "https://issuer.example/v1/issues/" + issue + "/uploads", options);
  try {
    assert.equal((await call(490, { method: "GET" })).status, 405);
    assert.equal((await call(490, { method: "POST", body: "x" })).status, 400);
    assert.equal((await call(492)).status, 403);
    assert.equal((await call(493)).status, 403);
    const batch = await Promise.all([call(490), call(490), call(490)]);
    assert.deepEqual(batch.map(r => r.status).sort(), [200, 200, 429]);
    const accepted = batch.find(r => r.status === 200);
    assert.equal(accepted.headers.get("Cache-Control"), "no-store");
    assert.deepEqual(Object.keys(await accepted.json()).sort(), ["bundle", "receipt"]);
    assert.equal((await call(491)).status, 200);
    assert.equal((await call(491)).status, 429);
    assert.equal(files.length, 6);
    for (const path of files.filter(p => p.endsWith(".tar.gz.age"))) {
      assert.match(path, /^(?:\/Support Bundle Intake\/WsprryPi\/Incoming\/491|\/Incoming\/490)-[a-f0-9-]{36}\.tar\.gz\.age$/);
      assert.ok(files.includes(path.replace(".tar.gz.age", ".receipt.json")));
    }
  } finally {
    await runtime.dispose();
  }
});
