// test/serve-static.ts — serve a built single-page app or static site, for `ctl build start`.
//
//   bun scripts/test/serve-static.ts <port>      run from the snapshot folder
//
// A path that names a file is served; a folder with an index.html serves that; anything else gets
// the root index.html, so the app's own router handles it (the SPA fallback). It listens on
// 127.0.0.1 only, because a frozen test build is for this machine. It uses Bun alone, so serving a
// build downloads nothing: `bunx serve` would fetch whatever version npm has that day.
import { statSync } from "node:fs";
import { join, resolve, sep } from "node:path";

const port = Number(process.argv[2]);
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  console.error("usage: serve-static.ts <port>");
  process.exit(2);
}
const root = process.cwd();
const fallback = join(root, "index.html");

function isFile(path: string): boolean {
  try {
    return statSync(path).isFile();
  } catch {
    return false;
  }
}

// file — the file a request path names inside root, or null for one outside it or not there.
function file(pathname: string): string | null {
  let decoded: string;
  try {
    decoded = decodeURIComponent(pathname);
  } catch {
    return null;
  }
  if (decoded.includes("\0")) return null;
  const path = resolve(root, `.${decoded}`);
  if (path !== root && !path.startsWith(root + sep)) return null;
  if (isFile(path)) return path;
  const index = join(path, "index.html");
  return isFile(index) ? index : null;
}

Bun.serve({
  hostname: "127.0.0.1",
  port,
  fetch(request: Request) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("method not allowed", { status: 405, headers: { allow: "GET, HEAD" } });
    }
    const path = file(new URL(request.url).pathname) ?? (isFile(fallback) ? fallback : null);
    return path ? new Response(Bun.file(path)) : new Response("not found", { status: 404 });
  },
});
console.log(`serving ${root} at http://localhost:${port}`);
