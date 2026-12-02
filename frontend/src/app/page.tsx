import Link from "next/link";
import {
  createHttpProvinceMapRepository,
  describeMapFailure,
  listProvinces,
} from "@/features/settlement-map";
import {
  createHttpOverviewRepository,
  loadOverview,
  ProvinceIndex,
  TurkeyOverview,
} from "@/features/turkey-overview";
import { readApiBaseUrl } from "@/shared/config/serverEnv";
import styles from "./page.module.css";

export const dynamic = "force-dynamic";

const count = new Intl.NumberFormat("tr-TR");

/** Özet 81 ilin bütün yerleşimlerini sayar; il listesinden yavaş olabilir. */
const OVERVIEW_TIMEOUT_MS = 20_000;

/**
 * Ana sayfa: Türkiye haritası ve il dizini. Özet gelmezse sayfa yalın il listesiyle açılır.
 * Composition root: somut depolar burada kurulur.
 */
export default async function HomePage() {
  const baseUrl = readApiBaseUrl();
  const overview = await loadOverview(
    createHttpOverviewRepository({ baseUrl, timeoutMs: OVERVIEW_TIMEOUT_MS }),
  );
  if (overview.ok && overview.value.length > 0) {
    return (
      <main>
        <TurkeyOverview provinces={overview.value} />
        <ProvinceIndex provinces={overview.value} />
      </main>
    );
  }

  const provinces = await listProvinces(createHttpProvinceMapRepository({ baseUrl }));
  return (
    <main className={styles.main}>
      <h1 className={styles.title}>Köyünüz bir yangında kaç yoldan çıkabilir?</h1>
      <p className={styles.lead}>
        Türkiye&apos;deki her köy ve mahallenin dış dünyaya kaç bağımsız yolla bağlı olduğunu ve
        orman yangınında oradan çıkmanın ne kadar zor olacağını gösterir.
      </p>
      <section aria-labelledby="iller">
        <h2 id="iller" className={styles.heading}>
          İller
        </h2>
        {!provinces.ok ? (
          <p role="alert" className={styles.error}>
            {describeMapFailure(provinces.error)}
          </p>
        ) : provinces.value.length === 0 ? (
          <p>Henüz sonucu hesaplanmış il yok.</p>
        ) : (
          <ul className={styles.list}>
            {provinces.value.map((province) => (
              <li key={province.slug}>
                <Link href={`/harita/${province.slug}`} className={styles.card}>
                  <span className={styles.name}>{province.name}</span>
                  <span className={`${styles.count} num`}>
                    {count.format(province.settlementCount)} yerleşim
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
