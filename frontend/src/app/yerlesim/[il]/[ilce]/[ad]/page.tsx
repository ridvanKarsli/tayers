import { loadMapTiles } from "@/shared/map/tileArchive";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import {
  createHttpSettlementDetailRepository,
  describeDetailFailure,
  loadSettlementDetail,
  SettlementDetailView,
} from "@/features/settlement-detail";
import { readApiBaseUrl } from "@/shared/config/serverEnv";
import styles from "@/app/page.module.css";

export const dynamic = "force-dynamic";

interface Params {
  readonly params: Promise<{ readonly il: string; readonly ilce: string; readonly ad: string }>;
}

async function load(params: Params["params"]) {
  const { il, ilce, ad } = await params;
  const repository = createHttpSettlementDetailRepository({ baseUrl: readApiBaseUrl() });
  return loadSettlementDetail(repository, { province: il, district: ilce, settlement: ad });
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const result = await load(params);
  if (!result.ok) {
    return { title: "Yerleşim – TAYERS" };
  }
  const { settlement } = result.value;
  return {
    title: `${settlement.name}, ${settlement.districtName} / ${settlement.provinceName} – TAYERS`,
  };
}

/** Yerleşim sayfası: `/yerlesim/{il}/{ilce}/{ad}` (Şartname Bölüm 9). */
export default async function SettlementPage({ params }: Params) {
  const result = await load(params);
  if (!result.ok) {
    if (result.error === "not-found") {
      notFound();
    }
    return (
      <main className={styles.main}>
        <p role="alert" className={styles.error}>
          {describeDetailFailure(result.error)}
        </p>
      </main>
    );
  }
  return (
    <main>
      <SettlementDetailView detail={result.value} tiles={await loadMapTiles()} />
    </main>
  );
}
