/** Yerleşim sayfası özelliğinin genel API'si. Diğer modüller yalnızca buradan içe aktarır. */
export { loadSettlementDetail } from "./application/loadSettlementDetail";
export type { SettlementDetailRepository } from "./application/ports";
export type { DetailLoadFailure, SettlementDetail } from "./domain/settlementDetail";
export { createHttpSettlementDetailRepository } from "./infrastructure/httpSettlementDetailRepository";
export { describeDetailFailure } from "./ui/detailText";
export { SettlementDetailView } from "./ui/SettlementDetailView";
