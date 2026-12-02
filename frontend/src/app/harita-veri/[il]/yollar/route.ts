import { mainRoadsPath } from "@/features/settlement-map";
import { readApiBaseUrl } from "@/shared/config/serverEnv";

/**
 * Ana yol katmanının vekili: tarayıcı backend adresini bilmez (TAYERS_API_BASE_URL yalnızca
 * sunucuda), bu yüzden GeoJSON bu uygulamanın kendi adresinden aktarılır.
 */
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ il: string }> },
): Promise<Response> {
  const { il } = await params;
  let upstream: Response;
  try {
    upstream = await fetch(`${readApiBaseUrl()}${mainRoadsPath(il)}`, {
      headers: { accept: "application/geo+json" },
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch {
    return Response.json({ title: "Sunucuya ulaşılamadı" }, { status: 502 });
  }
  if (!upstream.ok) {
    return new Response(null, { status: upstream.status === 404 ? 404 : 502 });
  }
  return new Response(upstream.body, {
    status: 200,
    headers: {
      "content-type": "application/geo+json",
      "cache-control": "public, max-age=300",
    },
  });
}
