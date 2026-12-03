/**
 * Base URL of the RegForge API for code that runs on the Next.js *server*
 * (server components, layouts, route handlers).
 *
 * NEXT_PUBLIC_API_URL is the address the *browser* uses
 * (e.g. http://localhost:8001). Inside the Podman network that address points
 * back at the web container itself, so server-side fetches failed with
 * ECONNREFUSED. API_INTERNAL_URL (e.g. http://backend:8001) is read at runtime
 * and never sent to the browser; without it (plain `npm run dev` on the host)
 * the public URL is used.
 */
export function serverApiUrl(): string {
  const url = process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL;
  if (!url) {
    throw new Error("Set API_INTERNAL_URL or NEXT_PUBLIC_API_URL.");
  }
  return url.replace(/\/$/, "");
}
