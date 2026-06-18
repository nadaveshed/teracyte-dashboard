/** Build a PNG data URL only if base64 looks valid (avoids browser ERR_INVALID_URL). */
export function toPngDataUrl(base64: string | null | undefined): string | null {
  if (!base64 || base64.length < 16) return null
  // TeraCyte may inject invalid chars — reject before handing to <img src>.
  if (!/^[A-Za-z0-9+/=]+$/.test(base64)) return null
  return `data:image/png;base64,${base64}`
}
