export interface Category {
  id: string;
  name: string;
  emoji: string;
  count: number;
}

export interface RiskFlag {
  code: string;
  severity: 'low' | 'medium' | 'high' | string;
  label: string;
}

export interface SellerHistoryEntry {
  username: string | null;
  display_name: string | null;
  source: string;
  observed_at: string;
}

export interface Seller {
  seller_key: string;
  telegram_user_id: number | null;
  username: string | null;
  display_name: string | null;
  phone_hints: string[];
  first_seen_at: string;
  last_seen_at: string;
  posts_count: number;
  username_changes_180d: number;
  name_changes_180d: number;
  risk_score: number;
  risk_level: 'low' | 'medium' | 'high';
  risk_flags: RiskFlag[];
  history?: SellerHistoryEntry[];
}

export interface Listing {
  id: number;
  channel: string;
  message_id: number;
  telegram_url: string | null;
  seller_key: string | null;
  title: string;
  description: string;
  raw_text: string;
  category: string;
  subcategory: string | null;
  price: number | null;
  currency: string | null;
  is_negotiable: boolean;
  is_free: boolean;
  condition: string | null;
  city_area: string | null;
  contact_username: string | null;
  contact_phone: string | null;
  photos: string[];
  ai_confidence: number;
  ai_model: string | null;
  ai_summary: string | null;
  ai_scam_score: number;
  ai_scam_reasons: string[];
  risk_score: number;
  risk_level: 'low' | 'medium' | 'high';
  risk_flags: RiskFlag[];
  posted_at: string;
  seller?: Seller | null;
}

export interface StatsResponse {
  channel: string;
  total_listings: number;
  high_risk_listings: number;
  medium_risk_listings: number;
  sellers_total: number;
  sellers_with_username_changes: number;
  ai_provider: string;
  ai_model: string;
  parser_mode: string;
  sync: {
    last_sync_at: string | null;
    last_status: string | null;
    total_synced: number;
  } | null;
}

export interface FilterState {
  q: string;
  category: string;
  city_area: string;
  currency: string;
  min_price: string;
  max_price: string;
  risk_level: string;
  hide_high_risk: boolean;
  only_with_photo: boolean;
  sort: string;
}

declare global {
  interface Window {
    Telegram?: {
      WebApp?: {
        ready: () => void;
        expand: () => void;
        openTelegramLink?: (url: string) => void;
        openLink?: (url: string) => void;
        colorScheme?: 'light' | 'dark';
        BackButton?: {
          show: () => void;
          hide: () => void;
          onClick: (callback: () => void) => void;
          offClick: (callback: () => void) => void;
        };
        HapticFeedback?: {
          impactOccurred: (style: 'light' | 'medium' | 'heavy') => void;
        };
      };
    };
  }
}
