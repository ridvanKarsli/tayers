import type { Metadata } from "next";
import styles from "@/app/page.module.css";

export const metadata: Metadata = { title: "Lisanslar – TAYERS" };

/**
 * Lisansların zorunlu kıldığı atıflar (ODbL, CC BY 4.0). Arayüzün başka hiçbir yerinde veri
 * kaynağı adı geçmez (DECISIONS D-064); bu sayfa yalnızca sayfa altındaki bağlantıdan açılır.
 */
const CREDITS: ReadonlyArray<readonly [string, string, string]> = [
  [
    "© OpenStreetMap katkıda bulunanlar",
    "Open Database License (ODbL)",
    "https://www.openstreetmap.org/copyright",
  ],
  ["Türkiye İstatistik Kurumu (TÜİK)", "Kaynak gösterilerek", "https://www.tuik.gov.tr"],
  [
    "ESA WorldCover © ESA WorldCover project / Contains modified Copernicus Sentinel data",
    "CC BY 4.0",
    "https://esa-worldcover.org",
  ],
  [
    "CORINE Land Cover 2018 © Avrupa Birliği, Copernicus Arazi İzleme Hizmeti, Avrupa Çevre Ajansı (EEA)",
    "Copernicus veri politikası (kaynak gösterilerek, ücretsiz)",
    "https://land.copernicus.eu/en/products/corine-land-cover",
  ],
  [
    "Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved",
    "Copernicus DEM lisansı (arazi kabartması)",
    "https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf",
  ],
  ["NASA FIRMS (LANCE)", "NASA açık veri politikası", "https://firms.modaps.eosdis.nasa.gov"],
  ["geoBoundaries", "CC BY 4.0", "https://www.geoboundaries.org"],
];

export default function LicensesPage() {
  return (
    <main className={styles.main}>
      <h1 className={styles.title}>Veri lisansları</h1>
      <p className={styles.lead}>
        Bu sitedeki hesaplar aşağıdaki açık verilerden üretilir. Lisanslarının istediği atıflar
        burada toplanır.
      </p>
      <dl className={styles.credits}>
        {CREDITS.map(([credit, license, href]) => (
          <div key={href}>
            <dt>
              <a href={href} target="_blank" rel="noopener noreferrer">
                {credit}
              </a>
            </dt>
            <dd>{license}</dd>
          </div>
        ))}
      </dl>
    </main>
  );
}
