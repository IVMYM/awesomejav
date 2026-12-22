const { runVercelHandler } = require('./api/cf-bridge');

const API_ROUTES = {
  '/api/login': () => require('./api/login.js'),
  '/api/logout': () => require('./api/logout.js'),
  '/api/register': () => require('./api/register.js'),
  '/api/me': () => require('./api/me.js'),
  '/api/upload': () => require('./api/upload.js'),
  '/api/feed-prefs': () => require('./api/feed-prefs.js'),
  '/api/torlnk': () => require('./api/torlnk.js'),
};

const R2_PROXY_PATHS = new Set(['/data.json', '/fav.json', '/samples.json']);

function r2PublicBase(env) {
  const fromEnv = (env && env.R2_PUBLIC_BASE) || (typeof process !== 'undefined' && process.env.R2_PUBLIC_BASE);
  return String(fromEnv || '').replace(/\/$/, '');
}

function applyProcessEnv(env) {
  if (!env || typeof process === 'undefined') return;
  for (const [k, v] of Object.entries(env)) {
    if (v != null && process.env[k] == null) process.env[k] = String(v);
  }
}

async function proxyR2Json(pathname, env) {
  const base = r2PublicBase(env);
  if (!base) return new Response(JSON.stringify({ error: 'R2_PUBLIC_BASE not configured' }), { status: 503, headers: { 'Content-Type': 'application/json' } });
  const upstream = `${base}${pathname}`;
  const res = await fetch(upstream, { cf: { cacheTtl: pathname === '/data.json' ? 300 : 300 } });
  const headers = new Headers(res.headers);
  headers.set('Cache-Control', 'public, max-age=300');
  return new Response(res.body, { status: res.status, headers });
}

export default {
  async fetch(request, env, ctx) {
    applyProcessEnv(env);
    const url = new URL(request.url);
    let path = url.pathname;
    if (path.endsWith('/') && path.length > 1) path = path.slice(0, -1);

    if (R2_PROXY_PATHS.has(path)) {
      return proxyR2Json(path, env);
    }

    if (path.startsWith('/api/')) {
      const loader = API_ROUTES[path];
      if (!loader) return new Response(JSON.stringify({ error: 'not found' }), { status: 404, headers: { 'Content-Type': 'application/json' } });
      try {
        const mod = loader();
        const handler = mod.default || mod;
        return await runVercelHandler(handler, request);
      } catch (e) {
        return new Response(JSON.stringify({ error: e.message || 'handler failed' }), { status: 500, headers: { 'Content-Type': 'application/json' } });
      }
    }

    return env.ASSETS.fetch(request);
  },
};