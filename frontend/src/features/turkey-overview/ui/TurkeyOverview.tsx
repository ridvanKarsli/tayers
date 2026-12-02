"use client";

import { useCallback, useMemo, useState } from "react";
import {
  METRIC_BREAKS,
  METRIC_LABELS,
  METRIC_SHORT_LABELS,
  metricValue,
  nationalTotals,
  OVERVIEW_METRICS,
  stepLabel,
  type OverviewMetric,
  type ProvinceOverview,
} from "../domain/overview";
import { OverviewMap } from "./OverviewMap";
import { NO_VALUE_COLOR, STEP_COLORS } from "./overviewLayers";
import styles from "./TurkeyOverview.module.css";

const count = new Intl.NumberFormat("tr-TR");
const percent = new Intl.NumberFormat("tr-TR", { style: "percent", maximumFractionDigits: 0 });

export interface TurkeyOverviewProps {
  readonly provinces: readonly ProvinceOverview[];
}

/**
 * Ana sayfanın girişi: Türkiye haritası sayfanın kendisidir. Soru, ölçü seçimi ve açıklama
 * haritanın üstündeki panelde; genel sayılar haritanın altındaki şeritte.
 */
export function TurkeyOverview({ provinces }: TurkeyOverviewProps) {
  const [metric, setMetric] = useState<OverviewMetric>("risk");
  const [hoveredSlug, setHoveredSlug] = useState<string | null>(null);
  const totals = useMemo(() => nationalTotals(provinces), [provinces]);
  const hovered = provinces.find((p) => p.slug === hoveredSlug) ?? null;
  const onHover = useCallback((slug: string | null) => setHoveredSlug(slug), []);
  const breaks = METRIC_BREAKS[metric];

  return (
    <>
      <section aria-labelledby="overview-title" className={styles.hero}>
        <div className={styles.map}>
          <OverviewMap provinces={provinces} metric={metric} onHover={onHover} />
        </div>

        <div className={styles.panel}>
          <h1 id="overview-title" className={styles.title}>
            Köyünüz bir yangında kaç yoldan çıkabilir?
          </h1>
          <p className={styles.lead}>
            Türkiye&apos;deki her köy ve mahallenin dış dünyaya kaç bağımsız yolla bağlı olduğunu ve
            orman yangınında oradan çıkmanın ne kadar zor olacağını gösterir. Bir ili açmak için
            haritada üzerine tıklayın.
          </p>

          <div className={styles.metrics} role="group" aria-label="Haritada gösterilen ölçü">
            {OVERVIEW_METRICS.map((option) => (
              <button
                key={option}
                type="button"
                className={styles.metric}
                aria-pressed={option === metric}
                onClick={() => setMetric(option)}
              >
                {METRIC_SHORT_LABELS[option]}
              </button>
            ))}
          </div>

          <figure className={styles.legend}>
            <figcaption>{METRIC_LABELS[metric]}</figcaption>
            <ol className={styles.ramp}>
              {STEP_COLORS.map((color, step) => (
                <li key={color}>
                  <span style={{ background: color }} aria-hidden="true" />
                  {stepLabel(step, breaks)}
                </li>
              ))}
            </ol>
            <p className={styles.none}>
              <span style={{ background: NO_VALUE_COLOR }} aria-hidden="true" />
              Veri yok
            </p>
          </figure>

          <p className={styles.note}>
            {metric === "risk"
              ? "Pay, ildeki bütün köy ve mahalleler içinde hesaplanır. Çevresinde yangına yatkın orman ya da maki olmayan yerleşimler riskli sayılmaz."
              : "Tek çıkışlı yerleşimde tek bir kavşak ya da yol kapanınca dışarıya başka yol kalmaz."}
          </p>
        </div>

        <p className={styles.readout} aria-live="polite">
          {hovered ? describe(hovered, metric) : null}
        </p>
      </section>

      <dl className={styles.totals} aria-label="Türkiye geneli">
        <Total label="il" value={totals.provinces} />
        <Total label="köy ve mahalle" value={totals.settlements} />
        <Total label="tek çıkışlı yerleşim" value={totals.singleExit} />
        <Total label="çok yüksek tahliye riski" value={totals.veryHigh} />
      </dl>
    </>
  );
}

function Total({ label, value }: { readonly label: string; readonly value: number }) {
  return (
    <div className={styles.total}>
      <dt>{label}</dt>
      <dd className="num">{count.format(value)}</dd>
    </div>
  );
}

/** Üzerine gelinen ilin satırı. Sayıya ek getirilmez (Türkçe ek, sayının okunuşuna göre değişir). */
export function describe(province: ProvinceOverview, metric: OverviewMetric): string {
  const value = metricValue(province, metric);
  if (metric === "risk") {
    const risky = province.risk.high + province.risk.veryHigh;
    return value === null
      ? `${province.name} · yerleşim yok`
      : `${province.name} · yerleşim: ${count.format(province.settlementCount)} · tahliye riski yüksek ya da çok yüksek: ${count.format(risky)} (${percent.format(value)})`;
  }
  return `${province.name} · yerleşim: ${count.format(province.settlementCount)} · tek çıkışlı: ${count.format(province.singleExit)} (${percent.format(value ?? 0)})`;
}
