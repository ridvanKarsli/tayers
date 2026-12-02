/** İl haritası özelliğinin genel API'si. Diğer modüller yalnızca buradan içe aktarır. */
export { listProvinces, loadProvinceMap } from "./application/loadProvinceMap";
export type { ProvinceMapRepository } from "./application/ports";
export type {
  MapLoadFailure,
  ProvinceMap,
  ProvinceSummary,
  SettlementPoint,
} from "./domain/provinceMap";
export {
  createHttpProvinceMapRepository,
  mainRoadsPath,
} from "./infrastructure/httpProvinceMapRepository";
export { describeMapFailure } from "./ui/mapText";
export { ProvinceMapView } from "./ui/ProvinceMapView";
