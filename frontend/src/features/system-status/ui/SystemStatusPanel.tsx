import type { Result } from "@/shared/lib/result";
import type { SystemStatus, SystemStatusFailure } from "../domain/systemStatus";
import { describeFailure, describeSource, summarize } from "./systemStatusText";
import styles from "./SystemStatusPanel.module.css";

// Sunucu ve tarayıcıda aynı çıktıyı vermesi için saat dilimi sabittir.
const dateTimeFormat = new Intl.DateTimeFormat("tr-TR", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "Europe/Istanbul",
});

interface SystemStatusPanelProps {
  readonly result: Result<SystemStatus, SystemStatusFailure>;
}

/** Sistem durumunu gösterir. Saf sunum bileşenidir: veriyi props ile alır, kendisi çekmez. */
export function SystemStatusPanel({ result }: SystemStatusPanelProps) {
  return (
    <section className={styles.panel} aria-labelledby="system-status-title">
      <header className={styles.header}>
        <h2 id="system-status-title" className={styles.title}>
          Sistem durumu
        </h2>
        <ConnectionBadge connected={result.ok} />
      </header>
      {result.ok ? (
        <StatusDetails status={result.value} />
      ) : (
        <p role="alert" className={styles.failure}>
          {describeFailure(result.error)}
        </p>
      )}
    </section>
  );
}

function ConnectionBadge({ connected }: { readonly connected: boolean }) {
  // Renk tek başına anlam taşımaz; durum metinle de yazılır.
  return (
    <span className={connected ? styles.badgeOk : styles.badgeDown}>
      <span aria-hidden="true" className={styles.dot} />
      {connected ? "Bağlı" : "Bağlantı yok"}
    </span>
  );
}

function StatusDetails({ status }: { readonly status: SystemStatus }) {
  return (
    <>
      <dl className={styles.facts}>
        <div>
          <dt>Şema sürümü</dt>
          <dd>{status.schemaVersion}</dd>
        </div>
        <div>
          <dt>Kontrol zamanı</dt>
          <dd>
            <time dateTime={status.checkedAt.toISOString()}>
              {dateTimeFormat.format(status.checkedAt)}
            </time>
          </dd>
        </div>
      </dl>
      <p className={styles.summary}>{summarize(status)}</p>
      {status.dataLoaded && (
        <table className={styles.sources}>
          <caption className={styles.visuallyHidden}>Yerel arşivdeki veri kaynakları</caption>
          <thead>
            <tr>
              <th scope="col">Kaynak</th>
              <th scope="col">İndirilme</th>
              <th scope="col">Lisans</th>
            </tr>
          </thead>
          <tbody>
            {status.dataSources.map((snapshot) => (
              <tr key={snapshot.source}>
                <th scope="row">{describeSource(snapshot.source)}</th>
                <td>
                  <time dateTime={snapshot.downloadedAt.toISOString()}>
                    {dateTimeFormat.format(snapshot.downloadedAt)}
                  </time>
                </td>
                <td>{snapshot.license}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
