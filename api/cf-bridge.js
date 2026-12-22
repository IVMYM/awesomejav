/* Adapt Vercel-style (req, res) handlers for Cloudflare Workers fetch(). */
function mockRes() {
  let statusCode = 200;
  const headers = new Map();
  let resolveDone;
  const done = new Promise((resolve) => {
    resolveDone = resolve;
  });
  const res = {
    get statusCode() {
      return statusCode;
    },
    set statusCode(c) {
      statusCode = c;
    },
    setHeader(name, value) {
      headers.set(String(name).toLowerCase(), String(value));
    },
    end(body) {
      const init = { status: statusCode, headers: Object.fromEntries(headers) };
      if (body == null) resolveDone(new Response(null, init));
      else if (Buffer.isBuffer(body)) resolveDone(new Response(body, init));
      else resolveDone(new Response(String(body), init));
    },
  };
  return { res, done };
}

function mockReq(request, bodyBuf) {
  const headers = {};
  request.headers.forEach((v, k) => {
    headers[k] = v;
  });
  const chunks = bodyBuf && bodyBuf.length ? [bodyBuf] : [];
  return {
    method: request.method,
    url: request.url,
    headers,
    on(ev, fn) {
      if (ev === 'data') {
        for (const c of chunks) fn(c);
      } else if (ev === 'end') fn();
      else if (ev === 'error') fn(new Error('request error'));
    },
  };
}

async function readRequestBody(request) {
  if (request.method === 'GET' || request.method === 'HEAD') return Buffer.alloc(0);
  return Buffer.from(await request.arrayBuffer());
}

async function runVercelHandler(handler, request) {
  const bodyBuf = await readRequestBody(request);
  const { res, done } = mockRes();
  const req = mockReq(request, bodyBuf);
  await handler(req, res);
  return done;
}

module.exports = { runVercelHandler };