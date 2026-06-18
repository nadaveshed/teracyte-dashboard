/** TypeScript mirrors of the backend Pydantic schemas. */

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number // seconds — used to schedule proactive refresh
}

export interface UserResponse {
  username: string
  email?: string | null
}

export interface ImageResponse {
  image_id: string
  timestamp: string
  image_data_base64: string // base64 PNG
}

export interface ResultsResponse {
  image_id: string
  intensity_average: number
  focus_score: number
  classification_label: string
  histogram: number[] // 256 elements, one per grey level
}

export interface SnapshotResponse {
  is_new: boolean // true when persisted for the first time
  image: ImageResponse
  results: ResultsResponse
}

export interface HistoryEntry {
  id: number
  image_id: string
  timestamp: string
  intensity_average: number
  focus_score: number
  classification_label: string
  histogram: number[] // empty in list view, populated on demand
}

export interface StatsResponse {
  total_images: number
  average_intensity: number
  average_focus_score: number
  classification_counts: Record<string, number> // label → count
}

export interface ProcessedImageResponse {
  image_id: string
  processed_image_base64: string
  processing_method: string // e.g. "clahe" or "clahe (cached)"
}

export interface HistoryPage {
  items: HistoryEntry[]
  total: number // total rows in DB, not just this page
  limit: number
  offset: number
}

export interface HistoryImageResponse {
  image_id: string
  timestamp: string
  image_data_base64: string
}

export interface ApiError {
  detail: string
}
