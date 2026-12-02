import type { Metadata } from "next";
import {
  createHttpSystemStatusRepository,
  loadSystemStatus,
  SystemStatusPanel,
} from "@/features/system-status";
import { readApiBaseUrl } from "@/shared/config/serverEnv";
import styles from "./page.module.css";

export const metadata: Metadata = { robots: { index: false, follow: false } };

// Durum her istekte güncel okunur; derleme anında sabitlenmez.
export const dynamic = "force-dynamic";

/**
 * Sistem durumu sayfası (yalnızca işletim için; menüde bağlantısı yoktur, D-064). Bu dosya composition root'tur: somut depo burada
 * oluşturulup kullanım senaryosuna verilir.
 */
export default async function StatusPage() {
  const repository = createHttpSystemStatusRepository({ baseUrl: readApiBaseUrl() });
  const status = await loadSystemStatus(repository);

  return (
    <main className={styles.main}>
      <header className={styles.intro}>
        <h1 className={styles.title}>Sistem durumu</h1>
        <p className={styles.lead}>
          Sunucunun, veritabanının ve verilerin güncelliği. Bu sayfa işletim içindir; menüde
          bağlantısı yoktur.
        </p>
      </header>

      <SystemStatusPanel result={status} />

      <p className={styles.notice}>
        Sonuçlar afet öncesi planlama içindir. Afet anında AFAD ve 112&apos;nin tahliye talimatları
        her zaman önceliklidir.
      </p>
    </main>
  );
}
