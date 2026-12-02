# TAYERS

**Tahliye Yolu Erişilebilirlik ve Risk Sistemi** · *Evacuation Road Accessibility and Risk System*

[Türkçe](#türkçe) · [English](#english)

---

## English

TAYERS estimates, for every village and neighbourhood in Turkey, how many **independent roads** lead out of it, how exposed those roads are to forest fire, and how that adds up to an **evacuation risk score (0–100)**. Results are shown on a map. The first module is forest fire; the core engine is hazard-independent, so other disasters can be added as modules.

> **This is a screening tool, not an official assessment.** Scores are model outputs from open data and must not be used for tactical or life-safety decisions. See [docs/METHOD.md](docs/METHOD.md) for what the score does and does not mean.

### How it works

| Part | Stack | Job |
| --- | --- | --- |
| [`analysis/`](analysis) | Python 3.12, scipy, shapely, osmium | Downloads and archives open data, computes exits, forest exposure and scores, writes results to PostgreSQL/PostGIS |
| [`backend/`](backend) | Java 21, Spring Boot, Flyway | Owns the database schema; serves results as a REST API |
| [`frontend/`](frontend) | Next.js, React, MapLibre, PMTiles | Map and settlement pages; talks only to the REST API |

Data flows one way: `analysis → PostgreSQL ← backend → frontend`. Visitors never hit the analysis engine or any third-party service. Details: [docs/architecture.md](docs/architecture.md).

### Quick start

Requires Docker (Docker Desktop or Colima).

```bash
cp .env.example .env
docker compose up --build
```

- Site: http://localhost:13000
- API: http://localhost:18080/api/v1/system/status

The default database password in `.env.example` is for local development only. Change it before any deployment.

Per-project commands (tests, linting, running the analysis CLI) are in [docs/gelistirme-gunlugu.md](docs/gelistirme-gunlugu.md) (Turkish) and each project's own README.

### Data and licences

Code is [MIT](LICENSE). The data it processes is **not** covered by that licence: OpenStreetMap (ODbL), ESA WorldCover (CC BY 4.0), Copernicus DEM, CORINE, NASA FIRMS and TÜİK each have their own terms. Raw data is not stored in this repository. See [docs/LICENSES.md](docs/LICENSES.md).

### Project docs

- [docs/METHOD.md](docs/METHOD.md): scoring method and limits
- [docs/architecture.md](docs/architecture.md): architecture
- [docs/DECISIONS.md](docs/DECISIONS.md): every design decision with its reason (Turkish)
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md)

---

## Türkçe

TAYERS, Türkiye'deki her köy ve mahalle için dış dünyaya kaç **bağımsız yolla** bağlı olduğunu, bu yolların orman yangınına ne kadar açık olduğunu ve bunların toplamında **tahliye risk puanını (0–100)** hesaplar, sonucu haritada gösterir. İlk modül orman yangınıdır; çekirdek motor afetten bağımsızdır.

> **Bu bir ön tarama aracıdır, resmî değerlendirme değildir.** Puanlar açık veriyle üretilen model çıktısıdır; anlık müdahale ya da can güvenliği kararlarında kullanılmamalıdır. Puanın ne anlama geldiği ve ne anlama gelmediği için [docs/METHOD.md](docs/METHOD.md).

### Çalıştırma

Docker gerekir.

```bash
cp .env.example .env
docker compose up --build
```

Site: http://localhost:13000 · API: http://localhost:18080/api/v1/system/status

Ayrıntılı kullanım, analiz komutları ve geliştirme notları: [docs/gelistirme-gunlugu.md](docs/gelistirme-gunlugu.md).

### Veri ve lisans

Kod MIT lisanslıdır. İşlediği veri bu lisansın kapsamında **değildir**; OpenStreetMap (ODbL), ESA WorldCover, Copernicus DEM, CORINE, NASA FIRMS ve TÜİK'in kendi koşulları vardır. Ham veri depoda tutulmaz. Bkz. [docs/LICENSES.md](docs/LICENSES.md).
