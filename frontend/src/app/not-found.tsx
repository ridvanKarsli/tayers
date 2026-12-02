import Link from "next/link";
import styles from "./page.module.css";

export default function NotFound() {
  return (
    <main className={styles.main}>
      <h1 className={styles.title}>Sayfa bulunamadı</h1>
      <p className={styles.lead}>
        Aradığınız il ya da yerleşim bulunamadı; adres değişmiş olabilir.
      </p>
      <Link href="/#iller" className={styles.button}>
        İl listesine dön
      </Link>
    </main>
  );
}
