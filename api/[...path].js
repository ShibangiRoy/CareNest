module.exports = async function carenestApiProxy(req, res) {
  const configuredOrigin = process.env.CARENEST_API_URL;
  if (!configuredOrigin) {
    res.statusCode = 503;
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.end(JSON.stringify({ error: "CareNest API is not configured yet" }));
    return;
  }

  let target;
  try {
    const origin = new URL(configuredOrigin);
    if (origin.protocol !== "https:") throw new Error("API origin must use HTTPS");
    const incoming = new URL(req.url, "https://carenest.invalid");
    if (!incoming.pathname.startsWith("/api/")) throw new Error("Invalid API path");
    target = new URL(incoming.pathname + incoming.search, origin);
  } catch {
    res.statusCode = 500;
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.end(JSON.stringify({ error: "CareNest API configuration is invalid" }));
    return;
  }

  const headers = { Accept: req.headers.accept || "application/json" };
  if (req.headers["content-type"]) headers["Content-Type"] = req.headers["content-type"];
  if (req.headers.cookie) headers.Cookie = req.headers.cookie;

  let body;
  if (req.method !== "GET" && req.method !== "HEAD" && req.body !== undefined) {
    body = typeof req.body === "string" || Buffer.isBuffer(req.body)
      ? req.body
      : JSON.stringify(req.body);
  }

  try {
    const upstream = await fetch(target, {
      method: req.method,
      headers,
      body,
      redirect: "manual",
      signal: AbortSignal.timeout(15000)
    });
    res.statusCode = upstream.status;
    for (const key of ["content-type", "cache-control", "x-content-type-options", "referrer-policy", "allow"]) {
      const value = upstream.headers.get(key);
      if (value) res.setHeader(key, value);
    }
    const cookies = typeof upstream.headers.getSetCookie === "function"
      ? upstream.headers.getSetCookie()
      : (upstream.headers.get("set-cookie") ? [upstream.headers.get("set-cookie")] : []);
    if (cookies.length) res.setHeader("Set-Cookie", cookies);
    const responseBody = Buffer.from(await upstream.arrayBuffer());
    res.end(responseBody);
  } catch {
    res.statusCode = 502;
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.end(JSON.stringify({ error: "CareNest API is temporarily unavailable" }));
  }
};
