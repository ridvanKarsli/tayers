import { loadMapTiles } from "@/shared/map/tileArchive";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import {
  createHttpProvinceMapRepository,
  describeMapFailure,
  loadProvinceMap,
  ProvinceMapView,
} from "@/features/settlement-map";
import { readApiBaseUrl } from "@/shared/config/serverEnv";
import styles from "@/app/page.module.css";

export const dynamic = "force-dynamic";

interface Params {
  readonly params: Promise<{ readonly il: string }>;
}

async function load(params: Params["params"]) {
  const { il } = await params;
  const repository = createHttpProvinceMapRepository({ baseUrl: readApiBaseUrl() });
  return loadProvinceMap(repository, il);
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const result = await load(params);
  // Başlıkta adresteki kısa ad (rize) değil, ilin adı (Rize) görünür.
  return {
    title: result.ok ? `${result.value.province.name} haritası – TAYERS` : "Harita – TAYERS",
  };
}

/**
 * İl haritası. Ana yollar ve Türkiye geneli karolar (orman, arazi kabartması; D-104) tarayıcıya
 * bu uygulamanın kendi adresinden verilir; karo adresleri kümenin sürümünü taşır.
 */
export default async function ProvinceMapPage({ params }: Params) {
  const result = await load(params);

  if (!result.ok) {
    if (result.error === "not-found") {
      notFound();
    }
    return (
      <main className={styles.main}>
        <p role="alert" className={styles.error}>
          {describeMapFailure(result.error)}
        </p>
      </main>
    );
  }
  const slug = encodeURIComponent(result.value.province.slug);
  return (
    <ProvinceMapView
      map={result.value}
      roadsUrl={`/harita-veri/${slug}/yollar`}
      tiles={await loadMapTiles()}
    />
  );
}
