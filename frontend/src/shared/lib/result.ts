/**
 * Başarı ya da beklenen bir başarısızlık. Beklenen hatalar (backend kapalı, geçersiz yanıt)
 * istisna olarak fırlatılmaz; tür sistemi çağıranı her iki durumu da ele almaya zorlar.
 */
export type Result<T, E> =
  { readonly ok: true; readonly value: T } | { readonly ok: false; readonly error: E };

export const ok = <T>(value: T): Result<T, never> => ({ ok: true, value });

export const err = <E>(error: E): Result<never, E> => ({ ok: false, error });
