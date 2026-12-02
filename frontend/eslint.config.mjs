import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

/**
 * Katman kuralları (Clean Architecture): bağımlılık yalnızca içeri doğru akar.
 *
 *   app (rotalar) -> features/<özellik>/{ui, infrastructure} -> application -> domain
 *
 * - domain: saf TypeScript; React, Next, zod, HTTP ve dış katmanları bilmez.
 * - application: yalnızca domain'i ve kendi portlarını bilir.
 * - ui: yalnızca domain türlerini ve kendi bileşenlerini bilir; veri çekmez.
 * - Özellikler birbirine yalnızca genel API'leri (index.ts) üzerinden erişir.
 *
 * ESLint'te aynı kural sonraki blokta yeniden tanımlanınca öncekini EZER (birleştirmez).
 * Bu yüzden her katman bloğu, ortak kuralı `restrictImports` ile yeniden içerir.
 */

/** Özellikler arası erişim yalnızca genel API (index.ts) üzerinden. */
const crossFeaturePattern = {
  group: ["@/features/*/*", "!@/features/*/index"],
  message: "Başka bir özelliğe yalnızca genel API'si (index.ts) üzerinden erişin.",
};

/**
 * Göreli yolla özellik dışına çıkmak yasaktır: `../../başka-özellik/...` yukarıdaki kuralı
 * atlatmanın yoludur. Özellik içi göreli importlar en fazla bir üst klasöre çıkar.
 */
const relativeEscapePattern = {
  group: ["../../*", "../../**"],
  message: "Göreli yolla özellik dışına çıkmayın; `@/` takma adını kullanın.",
};

/** Ortak kuralları her zaman içeren `no-restricted-imports` yapılandırması üretir. */
function restrictImports({ paths = [], patterns = [] } = {}) {
  return ["error", { paths, patterns: [crossFeaturePattern, relativeEscapePattern, ...patterns] }];
}

const frameworkPaths = (message) => ["react", "next", "zod"].map((name) => ({ name, message }));
const ioPattern = (message) => ({
  group: ["next/*", "@/shared/http/*", "@/shared/config/*"],
  message,
});

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  globalIgnores([".next/**", "out/**", "coverage/**", "next-env.d.ts", "public/vendor/**"]),
  {
    rules: {
      "no-console": ["error", { allow: ["warn", "error"] }],
      eqeqeq: ["error", "always"],
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/no-explicit-any": "error",
      "no-restricted-imports": restrictImports(),
    },
  },
  {
    files: ["src/features/*/domain/**"],
    ignores: ["**/*.test.ts"],
    rules: {
      "no-restricted-imports": restrictImports({
        paths: frameworkPaths("Domain katmanı çerçeve ve kütüphanelerden bağımsızdır."),
        patterns: [
          ioPattern("Domain G/Ç bilmez."),
          {
            group: ["../application/*", "../infrastructure/*", "../ui/*"],
            message: "Domain dış katmanlara bağımlı olamaz.",
          },
        ],
      }),
    },
  },
  {
    files: ["src/features/*/application/**"],
    ignores: ["**/*.test.ts"],
    rules: {
      "no-restricted-imports": restrictImports({
        paths: frameworkPaths("Application katmanı çerçeve ve G/Ç kütüphanelerinden bağımsızdır."),
        patterns: [
          ioPattern("Application G/Ç bilmez."),
          {
            group: ["../infrastructure/*", "../ui/*"],
            message: "Application dış katmanlara bağımlı olamaz.",
          },
        ],
      }),
    },
  },
  {
    files: ["src/features/*/ui/**"],
    ignores: ["**/*.test.tsx"],
    rules: {
      "no-restricted-imports": restrictImports({
        patterns: [
          {
            group: ["../infrastructure/*", "@/shared/http/*"],
            message: "UI veri çekmez; veriyi props ile alır.",
          },
        ],
      }),
    },
  },
]);
