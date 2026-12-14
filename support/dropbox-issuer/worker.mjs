// SPDX-License-Identifier: MIT
import { DurableObject } from "cloudflare:workers";

export class UploadQuotas extends DurableObject {
  reserve(issue, limit, dailyLimit, day) {
    const sql = this.ctx.storage.sql;
    return this.ctx.storage.transactionSync(() => {
      sql.exec("CREATE TABLE IF NOT EXISTS counts (name TEXT PRIMARY KEY, used INTEGER NOT NULL)");
      sql.exec("DELETE FROM counts WHERE name LIKE 'day:%' AND name <> ?", day);
      const keys = [[issue, limit], [day, dailyLimit]];
      for (const [key, max] of keys) {
        const row = sql.exec("SELECT used FROM counts WHERE name = ?", key).toArray()[0];
        if ((row?.used ?? 0) >= max) return false;
      }
      for (const [key] of keys) {
        sql.exec("INSERT INTO counts VALUES (?, 1) ON CONFLICT(name) DO UPDATE SET used = used + 1", key);
      }
      return true;
    });
  }
}

async function dropboxJson(url, options) {
  const response = await fetch(url, { ...options, redirect: "manual", signal: AbortSignal.timeout(12000) });
  if (!response.ok) throw new Error("Dropbox request failed");
  return response.json();
}

async function uploadLink(token, path) {
  const data = await dropboxJson("https://api.dropboxapi.com/2/files/get_temporary_upload_link", {
    method: "POST",
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    body: JSON.stringify({
      duration: 1800,
      commit_info: { path, mode: "add", autorename: false, strict_conflict: true },
    }),
  });
  if (typeof data.link !== "string" || !data.link.startsWith("https://content.dropboxapi.com/apitul/")) {
    throw new Error("Unexpected upload destination");
  }
  return data.link;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const match = /^\/v1\/issues\/([1-9][0-9]{0,9})\/uploads$/.exec(url.pathname);
    if (!match || url.search) return new Response("Unknown route", { status: 404 });
    if (request.method !== "POST") return new Response("POST required", { status: 405 });
    // The request needs no body, identifying data, or client-selected Dropbox path.
    if (request.body !== null && request.headers.get("Content-Length") !== "0") {
      return new Response("Empty request required", { status: 400 });
    }
    try {
      const issue = match[1];
      const policy = env.OPEN_ISSUES[issue];
      const expires = Date.parse(policy?.expires);
      if (!Number.isFinite(expires) || expires <= Date.now()) return new Response("Issue closed", { status: 403 });
      const daily = Number(env.DAILY_LIMIT);
      if (![daily, policy.limit].every(n => Number.isSafeInteger(n) && n > 0 && n <= 1000)) {
        throw new Error("Invalid quota");
      }
      const appFolder = policy.destination === "app-folder";
      if (policy.destination !== undefined && !appFolder) throw new Error("Invalid destination");
      const folder = appFolder ? "/Incoming/" : "/Support Bundle Intake/WsprryPi/Incoming/";
      const credentials = appFolder
        ? { client_id: env.DROPBOX_APP_KEY, client_secret: env.DROPBOX_APP_SECRET, refresh_token: env.DROPBOX_REFRESH_TOKEN }
        : { client_id: env.INTAKE_DROPBOX_APP_KEY, client_secret: env.INTAKE_DROPBOX_APP_SECRET, refresh_token: env.INTAKE_DROPBOX_REFRESH_TOKEN };
      if (Object.values(credentials).some(value => !value)) throw new Error("Missing credentials");
      const quotas = env.QUOTAS.get(env.QUOTAS.idFromName("issuer"));
      const day = "day:" + new Date().toISOString().slice(0, 10);
      if (!await quotas.reserve("issue:" + issue, policy.limit, daily, day)) {
        return new Response("Upload allowance exhausted", { status: 429 });
      }
      const auth = await dropboxJson("https://api.dropboxapi.com/oauth2/token", {
        method: "POST",
        body: new URLSearchParams({
          grant_type: "refresh_token", ...credentials,
        }),
      });
      if (!auth.access_token) throw new Error("Missing access token");
      const prefix = folder + issue + "-" + crypto.randomUUID();
      const [bundle, receipt] = await Promise.all([
        uploadLink(auth.access_token, prefix + ".tar.gz.age"),
        uploadLink(auth.access_token, prefix + ".receipt.json"),
      ]);
      return Response.json({ bundle, receipt }, { headers: { "Cache-Control": "no-store" } });
    } catch {
      return new Response("Issuer unavailable. Contact the maintainer.", { status: 503 });
    }
  },
};
