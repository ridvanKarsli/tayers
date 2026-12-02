/**
 * Sistem durumu: veritabanı şema sürümü ve yerel veri arşivindeki kaynaklar.
 * Saf TypeScript; React, Next ve ağ katmanından bağımsızdır. Kullanıcıya gösterilen metinler
 * burada değil, sunum katmanındadır (`ui/systemStatusText.ts`).
 */

export interface DataSourceSnapshot {
  readonly source: string;
  readonly downloadedAt: Date;
  readonly license: string;
}

export interface SystemStatus {
  readonly schemaVersion: string;
  readonly dataLoaded: boolean;
  readonly dataSources: readonly DataSourceSnapshot[];
  readonly checkedAt: Date;
}

/** Durumun alınamamasının beklenen nedenleri. */
export type SystemStatusFailure = "unreachable" | "invalid-response";
