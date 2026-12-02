# Method / Yöntem

TAYERS is a **screening tool**. It ranks settlements by how hard a forest-fire evacuation could be, using open data. It does not predict fires and is not an official risk assessment.

## Score (0–100)

| Component | Max points | Meaning |
| --- | --- | --- |
| Independent exits | 55 | Fewer independent roads out means more points (0 exits: 55, 1: 45, 2: 28, 3: 15, 4: 7, 5+: 0) |
| Forest along exit corridors | 25 | Share of exit roads running through forest |
| Capacity deficit | 10 | Road capacity versus population (Cova method) |
| Surroundings | 5 | Forest within 1 km |
| Fire history | 5 | Satellite-detected fires within 5 km |

Classes: Düşük 0–19 · Orta 20–39 · Yüksek 40–64 · Çok yüksek 65+. All thresholds live in `analysis/config/config.yaml`; the reasons are in [DECISIONS.md](DECISIONS.md).

## Limits

- Roads come from OpenStreetMap; missing or mis-tagged roads change the result.
- Settlements with no forest contact are not scored.
- Scores have not yet passed independent validation. The planned acceptance rule is in D-109 of [DECISIONS.md](DECISIONS.md).
- Not for tactical or life-safety decisions.
