"use client";

import { useId, useState, type KeyboardEvent } from "react";
import { searchSettlements, type SettlementPoint } from "../domain/provinceMap";
import { describeRisk } from "./mapText";
import styles from "./ProvinceMapView.module.css";

export interface SearchBoxProps {
  readonly settlements: readonly SettlementPoint[];
  /** Haritada seçili yerleşim; kutu, kullanıcı yazmıyorsa onun adını gösterir. */
  readonly selected: SettlementPoint | null;
  readonly onPick: (point: SettlementPoint | null) => void;
}

/**
 * Yerleşim seçici (WAI-ARIA combobox). İlk harften itibaren öneri verir; ok tuşları ve Enter ile
 * ya da tıklayarak seçilir. Seçim bir süzgeç değildir: haritada o yerleşimi açar ve kutuda adını
 * gösterir. Türkçe harf ve büyük-küçük harf farkı gözetilmez.
 */
export function SearchBox({ settlements, selected, onPick }: SearchBoxProps) {
  // `null`: kullanıcı yazmıyor, kutu seçili yerleşimin adını gösterir.
  const [draft, setDraft] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const listId = useId();
  const optionId = (index: number) => `${listId}-${index}`;

  const results = draft === null ? [] : searchSettlements(settlements, draft);
  const open = results.length > 0 || (draft !== null && draft.trim().length > 0);
  const value = draft ?? selected?.name ?? "";

  function pick(point: SettlementPoint) {
    onPick(point);
    setDraft(null);
    setActive(0);
  }

  function clear() {
    onPick(null);
    setDraft(null);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" && results.length > 0) {
      event.preventDefault();
      setActive((index) => (index + 1) % results.length);
    } else if (event.key === "ArrowUp" && results.length > 0) {
      event.preventDefault();
      setActive((index) => (index - 1 + results.length) % results.length);
    } else if (event.key === "Enter" && results[active]) {
      event.preventDefault();
      pick(results[active]);
    } else if (event.key === "Escape") {
      setDraft(null);
    }
  }

  return (
    <div className={styles.search}>
      <label className={styles.field} htmlFor={`${listId}-input`}>
        <span>Yerleşim ara</span>
      </label>
      <div className={styles.searchInput}>
        <input
          id={`${listId}-input`}
          type="text"
          role="combobox"
          autoComplete="off"
          spellCheck={false}
          value={value}
          placeholder="Köy ya da mahalle adı"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={open && results[active] ? optionId(active) : undefined}
          onChange={(event) => {
            setDraft(event.target.value);
            setActive(0);
          }}
          onFocus={(event) => event.target.select()}
          onBlur={() => setDraft(null)}
          onKeyDown={onKeyDown}
        />
        {value ? (
          <button
            type="button"
            className={styles.clear}
            aria-label="Aramayı temizle"
            onClick={clear}
          >
            ×
          </button>
        ) : null}
      </div>
      {open ? (
        <ul id={listId} role="listbox" aria-label="Öneriler" className={styles.results}>
          {results.length === 0 ? (
            <li className={styles.empty} role="presentation">
              Bu adla yerleşim yok
            </li>
          ) : null}
          {results.map((point, index) => (
            <li
              key={point.id}
              id={optionId(index)}
              role="option"
              aria-selected={index === active}
              className={index === active ? styles.activeOption : undefined}
              // Tıklama, kutunun odağı kaybetmesinden (blur) önce işlenmeli.
              onMouseDown={(event) => event.preventDefault()}
              onMouseEnter={() => setActive(index)}
              onClick={() => pick(point)}
            >
              <strong>{point.name}</strong>
              <span>
                {point.districtName} · {describeRisk(point)}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
