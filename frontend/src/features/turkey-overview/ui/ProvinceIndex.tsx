import Link from "next/link";
import { RISK_COLORS } from "@/shared/assessment/assessment";
import { scoredCount, type ProvinceOverview } from "../domain/overview";
import styles from "./ProvinceIndex.module.css";

const count = new Intl.NumberFormat("tr-TR");
const collator = new Intl.Collator("tr");

/** İlk harfe göre gruplu il dizini. Her satırda ilin risk dağılımı tek bir ince şerittir. */
export function ProvinceIndex({ provinces }: { readonly provinces: readonly ProvinceOverview[] }) {
  const groups = groupByInitial(provinces);
  return (
    <section aria-labelledby="iller" className={styles.section}>
      <div className={styles.head}>
        <h2 id="iller" className={styles.heading}>
          İller
        </h2>
        <RiskKey />
      </div>
      <div className={styles.columns}>
        {groups.map(([letter, items]) => (
          <div key={letter} className={styles.group}>
            <p className={styles.letter} aria-hidden="true">
              {letter}
            </p>
            <ul className={styles.list}>
              {items.map((province) => (
                <li key={province.slug}>
                  <Link href={`/harita/${province.slug}`} className={styles.row}>
                    <span className={styles.name}>{province.name}</span>
                    <span className={`${styles.count} num`}>
                      {count.format(province.settlementCount)}
                    </span>
                    <RiskBar province={province} />
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}

/** Bütün yerleşimlerin dağılımı (D-106): ormanla teması olmayanlar soluk, sonra risk sınıfları. */
function RiskBar({ province }: { readonly province: ProvinceOverview }) {
  const total = province.settlementCount;
  if (total === 0) {
    return <span className={styles.bar} aria-hidden="true" />;
  }
  const parts = [
    [NO_CONTACT, Math.max(0, total - scoredCount(province.risk)), "var(--border-strong)"],
    ["Düşük", province.risk.low, RISK_COLORS["Düşük"]],
    ["Orta", province.risk.medium, RISK_COLORS.Orta],
    ["Yüksek", province.risk.high, RISK_COLORS.Yüksek],
    ["Çok yüksek", province.risk.veryHigh, RISK_COLORS["Çok yüksek"]],
  ] as const;
  const label = parts
    .map(([name, value]) => `${name} %${Math.round((value / total) * 100)}`)
    .join(", ");
  return (
    <span className={styles.bar} role="img" aria-label={`Yerleşimlerin dağılımı: ${label}`}>
      {parts.map(([name, value, color]) =>
        value > 0 ? <span key={name} style={{ flexGrow: value, background: color }} /> : null,
      )}
    </span>
  );
}

const NO_CONTACT = "Ormanla teması yok";

function RiskKey() {
  return (
    <p className={styles.key}>
      <span>Yerleşim sayısı ve tahliye riski:</span>
      <span className={styles.keyItem}>
        <span style={{ background: "var(--border-strong)" }} aria-hidden="true" />
        {NO_CONTACT}
      </span>
      {(["Düşük", "Orta", "Yüksek", "Çok yüksek"] as const).map((name) => (
        <span key={name} className={styles.keyItem}>
          <span style={{ background: RISK_COLORS[name] }} aria-hidden="true" />
          {name}
        </span>
      ))}
    </p>
  );
}

function groupByInitial(provinces: readonly ProvinceOverview[]): [string, ProvinceOverview[]][] {
  const sorted = [...provinces].sort((a, b) => collator.compare(a.name, b.name));
  const groups = new Map<string, ProvinceOverview[]>();
  for (const province of sorted) {
    const letter = province.name.charAt(0).toLocaleUpperCase("tr");
    groups.set(letter, [...(groups.get(letter) ?? []), province]);
  }
  return [...groups.entries()];
}
