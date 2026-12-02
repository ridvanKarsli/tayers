import Link from "next/link";
import { NO_TILES, type MapTiles } from "@/shared/map/layers";
import { RISK_CLASS_RANGES, RISK_CLASSES, RISK_COLORS } from "@/shared/assessment/assessment";
import {
  type FireResult,
  firesByYear,
  hasSingleExit,
  isMostlyTrack,
  type RiskBreakdown,
  type SettlementDetail,
} from "../domain/settlementDetail";
import { DetailMap } from "./DetailMap";
import {
  closureText,
  covaText,
  exitColor,
  exitsVerdict,
  FIRE_COLOR,
  externalMapLinks,
  forestContactText,
  formatCount,
  formatDate,
  formatKm,
  formatPercent,
  formatPoints,
  RISK_BLOCKS,
  statusLine,
} from "./detailText";
import styles from "./SettlementDetailView.module.css";

export interface SettlementDetailViewProps {
  readonly detail: SettlementDetail;
  /** Türkiye geneli karo kümeleri (orman, kabartma); üretilmemişse haritada gösterilmez. */
  readonly tiles?: MapTiles;
}

/** Yerleşim sayfası (Şartname Bölüm 9). Saf sunum bileşenidir: veriyi props ile alır. */
export function SettlementDetailView({ detail, tiles = NO_TILES }: SettlementDetailViewProps) {
  const { settlement, access, fire } = detail;
  const riskColor = fire?.riskClass ? RISK_COLORS[fire.riskClass] : RISK_COLORS.none;

  return (
    <article className={styles.page}>
      <header className={styles.hero}>
        <div className={styles.heading}>
          <nav aria-label="Konum" className={styles.breadcrumb}>
            <Link href={`/harita/${settlement.provinceSlug}`}>{settlement.provinceName}</Link>
            <span aria-hidden="true">/</span>
            <span>{settlement.districtName}</span>
          </nav>
          <h1 className={styles.title}>{settlement.name}</h1>
          <p className={styles.status}>
            <span aria-hidden="true" className={styles.badge} style={{ background: riskColor }} />
            {statusLine(detail)}
          </p>
          <p className={styles.estimate}>
            Bu bir tahmindir; gerçek durum farklı olabilir. Afet anında AFAD ve 112&apos;nin tahliye
            talimatları her zaman önceliklidir.
          </p>
        </div>
        {fire && fire.riskScore !== null ? <ScoreCard fire={fire} /> : null}
      </header>

      {access?.locationDoubt ? (
        <p role="note" className={styles.locationNotice}>
          Bu yerleşimin haritadaki yeri doğrulanamadı: işaretli noktanın çevresinde yol ya da yapı
          görünmüyor. Çıkış yolları ve risk bu noktaya göre hesaplandı; yerleşimin gerçek yeri
          farklıysa sonuçlar da farklı olabilir.
        </p>
      ) : access?.roadsUnmapped ? (
        <p role="note" className={styles.locationNotice}>
          Bu yerleşimin içinden geçen yollar haritada çizili değil. Çıkışlar yerleşime en yakın
          yoldan sayıldı; gerçekte daha fazla çıkış olabilir.
        </p>
      ) : null}

      <dl className={styles.facts}>
        <Fact label="Kayıtlı nüfus" value={formatCount(settlement.population, " kişi")} />
        <Fact label="Tahmini hane" value={formatCount(settlement.households)} />
        <Fact
          label="Bağımsız çıkış yolu"
          value={access ? formatCount(access.nodeDisjointExits) : "—"}
          emphasis={hasSingleExit(access)}
        />
        <Fact label="Tek kavşak ya da yol kapanırsa" value={access ? closureText(access) : "—"} />
      </dl>

      {access ? (
        <>
          <DetailMap detail={detail} tiles={tiles} />
          <MapLegend detail={detail} tiles={tiles} />
        </>
      ) : null}

      {access ? (
        <section className={styles.section} aria-labelledby="exits-title">
          <h2 id="exits-title">Çıkış yolları</h2>
          <p>{exitsVerdict(access)}</p>
          {access.exits.some(isMostlyTrack) ? (
            <p className={styles.critical}>
              İşaretli çıkışların önemli bölümü stabilize ya da toprak yoldur; yangın ve dumanda bu
              yollar daha yavaş ve güvensizdir.
            </p>
          ) : null}
          {hasSingleExit(access) ? (
            <p className={styles.critical}>
              Kırmızı ile gösterilen kavşak ve yol parçaları kritik kesittir: biri kapanırsa
              yerleşimin güvenli bölgeye yolu kalmaz.
            </p>
          ) : null}
          {access.exits.length > 0 ? (
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">Yol</th>
                  <th scope="col">Güvenli bölgeye en kısa yol</th>
                  <th scope="col">İlk 5 km&apos;de orman</th>
                  <th scope="col">Stabilize yol</th>
                </tr>
              </thead>
              <tbody>
                {access.exits.map((exit) => (
                  <tr key={exit.number}>
                    <td>
                      <span
                        aria-hidden="true"
                        className={styles.line}
                        style={{ background: exitColor(exit.number) }}
                      />
                      {exit.number}. çıkış
                    </td>
                    <td>{formatKm(exit.lengthM)}</td>
                    <td>{formatPercent(exit.forestRatio)}</td>
                    <td className={isMostlyTrack(exit) ? styles.warnCell : undefined}>
                      {formatPercent(exit.trackRatio)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
          <dl className={styles.pairs}>
            <Fact label="Hane sayısına göre çıkış yeterliliği" value={covaText(access)} />
            <Fact
              label="En dar noktanın kapasitesi"
              value={formatCount(access.bottleneckCapacityVph, " araç/saat")}
            />
          </dl>
        </section>
      ) : null}

      {fire?.riskBreakdown ? (
        <section className={styles.section} aria-labelledby="score-title">
          <h2 id="score-title">Puan nereden geliyor?</h2>
          <p>
            Puan, yangın çıkma olasılığını değil, yangın anında bu yerleşimden kaçmanın ne kadar zor
            olacağını ölçer. Beş bloğun toplamıdır; en ağır blok bağımsız çıkış sayısıdır.
          </p>
          <ScoreBreakdown breakdown={fire.riskBreakdown} />
        </section>
      ) : null}

      {fire ? (
        <section className={styles.section} aria-labelledby="fire-title">
          <h2 id="fire-title">Orman ve geçmiş yangınlar</h2>
          <dl className={styles.pairs}>
            <Fact label="Ormanla temas" value={forestContactText(fire)} />
            <Fact label="1 km çevrede orman oranı" value={formatPercent(fire.forestRatio1km)} />
            <Fact
              label="En az ormanlı çıkışın orman oranı"
              value={formatPercent(fire.exitForestRatio)}
            />
            <Fact
              label={`5 km çevrede yangın tespiti (${formatDate(fire.historyStart)} – ${formatDate(fire.historyCutoff)})`}
              value={formatCount(fire.fires10yCount)}
            />
            {fire.burnedHa10y === null ? null : (
              <Fact label="Yanmış alan" value={formatCount(Math.round(fire.burnedHa10y), " ha")} />
            )}
          </dl>
          <FireYears detail={detail} />
        </section>
      ) : null}

      <section className={styles.section} aria-labelledby="check-title">
        <h2 id="check-title">Yerinde görmek için</h2>
        <ul className={styles.links}>
          {externalMapLinks(settlement.lat, settlement.lon).map(([label, href]) => (
            <li key={href}>
              <a href={href} target="_blank" rel="noopener noreferrer">
                {label} ↗
              </a>
            </li>
          ))}
        </ul>
        <UpdatedAt detail={detail} />
      </section>
    </article>
  );
}

/** Puan ve sınıf ölçeği: puanın dört sınıf arasındaki yeri. */
function ScoreCard({ fire }: { readonly fire: FireResult }) {
  const score = Math.round(fire.riskScore ?? 0);
  const riskClass = fire.riskClass;
  return (
    <section className={styles.score} aria-labelledby="score-card-title">
      <h2 id="score-card-title" className={styles.scoreTitle}>
        Tahliye riski puanı
      </h2>
      <p className={styles.scoreValue}>
        <span className="num">{score}</span>
        <span className={styles.scoreMax}>/100</span>
      </p>
      <div className={styles.scale} aria-hidden="true">
        {RISK_CLASSES.map((name) => {
          const [min, max] = RISK_CLASS_RANGES[name];
          return (
            <span
              key={name}
              className={name === riskClass ? styles.scaleActive : undefined}
              style={{ flexGrow: max - min, background: RISK_COLORS[name] }}
            />
          );
        })}
        <i style={{ left: `${Math.min(100, Math.max(0, score))}%` }} />
      </div>
      <ol className={styles.scaleLabels} aria-hidden="true">
        {RISK_CLASSES.map((name) => {
          const [min, max] = RISK_CLASS_RANGES[name];
          return (
            <li
              key={name}
              style={{ flexGrow: max - min }}
              className={name === riskClass ? styles.scaleLabelActive : undefined}
            >
              {name}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function ScoreBreakdown({ breakdown }: { readonly breakdown: RiskBreakdown }) {
  return (
    <table className={styles.table}>
      <thead>
        <tr>
          <th scope="col">Blok</th>
          <th scope="col">Puan</th>
          <th scope="col">Azami</th>
        </tr>
      </thead>
      <tbody>
        {RISK_BLOCKS.map((block) => {
          const value = breakdown[block.key];
          return (
            <tr key={block.key}>
              <td>
                {block.label}
                <span className={styles.hint}>{block.hint}</span>
              </td>
              <td>
                <span className={styles.points}>
                  <span className={styles.meter} aria-hidden="true">
                    <span style={{ width: `${Math.min(1, (value ?? 0) / block.max) * 100}%` }} />
                  </span>
                  <span className={styles.pointsValue}>{formatPoints(value)}</span>
                </span>
              </td>
              <td>{block.max}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function UpdatedAt({ detail }: { readonly detail: SettlementDetail }) {
  const dates = [detail.access?.computedAt, detail.fire?.computedAt].filter(
    (date): date is Date => date !== undefined,
  );
  if (dates.length === 0) {
    return null;
  }
  const latest = new Date(Math.max(...dates.map((date) => date.getTime())));
  return <p className={styles.meta}>Son hesaplama: {formatDate(latest)}</p>;
}

function MapLegend({
  detail,
  tiles,
}: {
  readonly detail: SettlementDetail;
  readonly tiles: MapTiles;
}) {
  const fires = detail.nearbyFires?.features.length ?? 0;
  return (
    <ul className={styles.legend} aria-label="Harita açıklaması">
      <li>
        <span aria-hidden="true" className={styles.keyArea} />
        Yerleşim alanı
      </li>
      <li>
        <span aria-hidden="true" className={styles.line} style={{ background: exitColor(1) }} />
        Çıkış yolları (tablodaki renklerle)
      </li>
      {hasSingleExit(detail.access) ? (
        <li>
          <span aria-hidden="true" className={styles.keyCritical} />
          Kritik kavşak ve yol parçası
        </li>
      ) : null}
      {fires > 0 ? (
        <li>
          <span aria-hidden="true" className={styles.keyFire} style={{ background: FIRE_COLOR }} />
          Son 10 yılda uydunun gördüğü yangın ({formatCount(fires)} nokta; ayrıntı için tıklayın)
        </li>
      ) : null}
      {tiles.vegetation ? (
        <li>
          <span aria-hidden="true" className={styles.keyForest} />
          Orman ve maki
        </li>
      ) : null}
      {tiles.relief ? (
        <li>
          <span aria-hidden="true" className={styles.keyRelief} />
          Gölgeli yerler dağ ve vadi, düz yerler ova
        </li>
      ) : null}
    </ul>
  );
}

function Fact({
  label,
  value,
  emphasis = false,
}: {
  readonly label: string;
  readonly value: string;
  readonly emphasis?: boolean;
}) {
  return (
    <div className={emphasis ? styles.factWarn : styles.fact}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function FireYears({ detail }: { readonly detail: SettlementDetail }) {
  const years = firesByYear(detail);
  if (years.length === 0) {
    return <p className={styles.meta}>Bu dönemde yangın tespiti yok.</p>;
  }
  const max = Math.max(...years.map(([, count]) => count));
  return (
    <figure className={styles.years}>
      <figcaption>Yıllara göre yangın tespiti</figcaption>
      <ul>
        {years.map(([year, count]) => (
          <li key={year}>
            <span className={styles.year}>{year}</span>
            <span
              className={styles.bar}
              style={{ width: `${(count / max) * 100}%`, background: FIRE_COLOR }}
            />
            <span className={styles.barValue}>{count}</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}
