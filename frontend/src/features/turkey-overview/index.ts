/** Türkiye özeti özelliğinin genel API'si. Diğer modüller yalnızca buradan içe aktarır. */
export { loadOverview } from "./application/loadOverview";
export type { OverviewRepository } from "./application/ports";
export type { ProvinceOverview } from "./domain/overview";
export { createHttpOverviewRepository } from "./infrastructure/httpOverviewRepository";
export { ProvinceIndex } from "./ui/ProvinceIndex";
export { TurkeyOverview } from "./ui/TurkeyOverview";
