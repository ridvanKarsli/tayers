"use client";

import {
  EXIT_BUCKET_LABELS,
  EXIT_BUCKETS,
  exitBucket,
  RISK_COLORS,
  RISK_GROUP_LABELS,
  RISK_GROUPS,
  type ExitBucket,
  type RiskGroup,
} from "@/shared/assessment/assessment";
import {
  countBy,
  riskGroupOf,
  type DistrictArea,
  type MapFilter,
  type SettlementPoint,
} from "../domain/provinceMap";
import styles from "./ProvinceMapView.module.css";

export interface FilterPanelProps {
  readonly districts: readonly DistrictArea[];
  readonly settlements: readonly SettlementPoint[];
  readonly filter: MapFilter;
  readonly onChange: (filter: MapFilter) => void;
}

/** İlçe, risk sınıfı ve çıkış sayısı süzgeçleri; her seçeneğin yanında yerleşim sayısı. */
export function FilterPanel({ districts, settlements, filter, onChange }: FilterPanelProps) {
  const inDistrict = settlements.filter(
    (s) => filter.districtSlug === null || s.districtSlug === filter.districtSlug,
  );
  const riskCounts = countBy(inDistrict, riskGroupOf);
  const exitCounts = countBy(inDistrict, (s) => exitBucket(s.nodeDisjointExits));

  return (
    <div className={styles.filters}>
      <label className={styles.field}>
        <span>İlçe</span>
        <select
          value={filter.districtSlug ?? ""}
          onChange={(event) => onChange({ ...filter, districtSlug: event.target.value || null })}
        >
          <option value="">Bütün ilçeler</option>
          {districts.map((district) => (
            <option key={district.slug} value={district.slug}>
              {district.name}
            </option>
          ))}
        </select>
      </label>

      <fieldset className={styles.group}>
        <legend>Tahliye riski</legend>
        {RISK_GROUPS.map((group) => (
          <Toggle
            key={group}
            label={RISK_GROUP_LABELS[group]}
            count={riskCounts.get(group) ?? 0}
            checked={filter.riskGroups.has(group)}
            swatch={RISK_COLORS[group]}
            onToggle={() => onChange({ ...filter, riskGroups: toggle(filter.riskGroups, group) })}
          />
        ))}
      </fieldset>

      <fieldset className={styles.group}>
        <legend>Bağımsız çıkış yolu</legend>
        {EXIT_BUCKETS.map((bucket) => (
          <Toggle
            key={bucket}
            label={EXIT_BUCKET_LABELS[bucket]}
            count={exitCounts.get(bucket) ?? 0}
            checked={filter.exitBuckets.has(bucket)}
            onToggle={() =>
              onChange({ ...filter, exitBuckets: toggle<ExitBucket>(filter.exitBuckets, bucket) })
            }
          />
        ))}
      </fieldset>
    </div>
  );
}

interface ToggleProps {
  readonly label: string;
  readonly count: number;
  readonly checked: boolean;
  readonly swatch?: string;
  readonly onToggle: () => void;
}

function Toggle({ label, count, checked, swatch, onToggle }: ToggleProps) {
  return (
    <label className={styles.toggle}>
      <input type="checkbox" checked={checked} onChange={onToggle} />
      {swatch ? (
        <span aria-hidden="true" className={styles.swatch} style={{ background: swatch }} />
      ) : null}
      <span className={styles.toggleLabel}>{label}</span>
      <span className={`${styles.count} num`}>{count.toLocaleString("tr-TR")}</span>
    </label>
  );
}

function toggle<T extends RiskGroup | ExitBucket>(set: ReadonlySet<T>, value: T): ReadonlySet<T> {
  const next = new Set(set);
  if (next.has(value)) {
    next.delete(value);
  } else {
    next.add(value);
  }
  return next;
}
