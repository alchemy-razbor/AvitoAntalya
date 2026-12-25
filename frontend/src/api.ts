import { DEMO_AREAS, DEMO_CATEGORIES, DEMO_LISTINGS } from './demoData';
import type { Category, FilterState, Listing, StatsResponse } from './types';

const STORAGE_API_KEY = 'baraholka_api_url';

let snapshotListingsCache: { items: Listing[]; ts: number } | null = null;
const SNAPSHOT_TTL_MS = 60_000;

export function getApiBaseUrl(): string {
  const params = new URLSearchParams(window.location.search);
  const queryApi = params.get('api');
  if (queryApi) {
    const cleaned = queryApi.replace(/\/+$/, '');
    localStorage.setItem(STORAGE_API_KEY, cleaned);
    return cleaned;
  }
  const saved = localStorage.getItem(STORAGE_API_KEY);
  if (saved) return saved.replace(/\/+$/, '');
  const envUrl = import.meta.env.VITE_API_URL as string | undefined;
  return envUrl ? envUrl.replace(/\/+$/, '') : '';
}

export function setApiBaseUrl(url: string): void {
  const cleaned = url.trim().replace(/\/+$/, '');
  if (!cleaned) {
    localStorage.removeItem(STORAGE_API_KEY);
  } else {
    localStorage.setItem(STORAGE_API_KEY, cleaned);
  }
}

export function resolvePhotoUrl(photo: string, apiBase: string): string {
  if (!photo) return '';
  if (photo.startsWith('http://') || photo.startsWith('https://')) return photo;
  if (photo.startsWith('./data/')) return photo;
  if (photo.startsWith('/api/') && apiBase) return `${apiBase}${photo}`;
  return photo;
}

async function fetchSnapshotJson<T>(path: string): Promise<T | null> {
  try {
    const res = await fetch(`${path}?v=${Math.floor(Date.now() / 60_000)}`, {
      cache: 'no-cache',
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

function applyClientFilters(source: Listing[], filters: FilterState): Listing[] {
  let items = [...source];
  const q = filters.q.trim().toLowerCase();
  if (q) {
    items = items.filter(
      (i) =>
        i.title.toLowerCase().includes(q) ||
        i.description.toLowerCase().includes(q) ||
        (i.subcategory || '').toLowerCase().includes(q) ||
        (i.city_area || '').toLowerCase().includes(q)
    );
  }
  if (filters.category !== 'all') items = items.filter((i) => i.category === filters.category);
  if (filters.city_area !== 'all') items = items.filter((i) => i.city_area === filters.city_area);
  if (filters.currency !== 'all') items = items.filter((i) => i.currency === filters.currency);
  if (filters.min_price) items = items.filter((i) => i.price !== null && i.price >= Number(filters.min_price));
  if (filters.max_price) items = items.filter((i) => i.price !== null && i.price <= Number(filters.max_price));
  if (filters.risk_level !== 'all') items = items.filter((i) => i.risk_level === filters.risk_level);
  if (filters.hide_high_risk) items = items.filter((i) => i.risk_level !== 'high');
  if (filters.only_with_photo) items = items.filter((i) => i.photos.length > 0);

  if (filters.sort === 'price_asc') {
    items.sort((a, b) => (a.price ?? 9e9) - (b.price ?? 9e9));
  } else if (filters.sort === 'price_desc') {
    items.sort((a, b) => (b.price ?? -1) - (a.price ?? -1));
  } else if (filters.sort === 'risk_desc') {
    items.sort((a, b) => b.risk_score - a.risk_score);
  } else if (filters.sort === 'risk_asc') {
    items.sort((a, b) => a.risk_score - b.risk_score);
  } else {
    items.sort((a, b) => new Date(b.posted_at).getTime() - new Date(a.posted_at).getTime());
  }
  return items;
}

export async function fetchCategories(apiBase: string): Promise<{
  categories: Category[];
  areas: string[];
  isDemo: boolean;
}> {
  if (apiBase) {
    try {
      const res = await fetch(`${apiBase}/api/categories`);
      if (res.ok) {
        const data = await res.json();
        return { categories: data.categories || [], areas: data.areas || DEMO_AREAS, isDemo: false };
      }
    } catch {
      // fall through
    }
  }

  const snap = await fetchSnapshotJson<{ categories: Category[]; areas: string[] }>('./data/categories.json');
  if (snap && Array.isArray(snap.categories)) {
    return { categories: snap.categories, areas: snap.areas || DEMO_AREAS, isDemo: false };
  }

  return { categories: DEMO_CATEGORIES, areas: DEMO_AREAS, isDemo: true };
}

export async function fetchStats(apiBase: string): Promise<StatsResponse | null> {
  if (apiBase) {
    try {
      const res = await fetch(`${apiBase}/api/stats`);
      if (res.ok) return await res.json();
    } catch {
      // fall through
    }
  }

  const snap = await fetchSnapshotJson<StatsResponse>('./data/stats.json');
  if (snap) return snap;

  return {
    channel: 'baraholka_antalya_avito',
    total_listings: DEMO_LISTINGS.length,
    high_risk_listings: DEMO_LISTINGS.filter((l) => l.risk_level === 'high').length,
    medium_risk_listings: DEMO_LISTINGS.filter((l) => l.risk_level === 'medium').length,
    sellers_total: 4,
    sellers_with_username_changes: 2,
    ai_provider: 'gemini (demo)',
    ai_model: 'gemma-4-31b-it',
    parser_mode: 'demo',
    sync: { last_sync_at: new Date().toISOString(), last_status: 'demo', total_synced: DEMO_LISTINGS.length },
  };
}

export async function fetchListings(
  apiBase: string,
  filters: FilterState
): Promise<{ items: Listing[]; total: number; isDemo: boolean }> {
  if (apiBase) {
    try {
      const qs = new URLSearchParams();
      if (filters.q.trim()) qs.set('q', filters.q.trim());
      if (filters.category !== 'all') qs.set('category', filters.category);
      if (filters.city_area !== 'all') qs.set('city_area', filters.city_area);
      if (filters.currency !== 'all') qs.set('currency', filters.currency);
      if (filters.min_price) qs.set('min_price', filters.min_price);
      if (filters.max_price) qs.set('max_price', filters.max_price);
      if (filters.risk_level !== 'all') qs.set('risk_level', filters.risk_level);
      if (filters.hide_high_risk) qs.set('hide_high_risk', 'true');
      if (filters.only_with_photo) qs.set('only_with_photo', 'true');
      qs.set('sort', filters.sort);
      qs.set('limit', '60');

      const res = await fetch(`${apiBase}/api/listings?${qs.toString()}`);
      if (res.ok) {
        const data = await res.json();
        return { items: data.items || [], total: data.total ?? 0, isDemo: false };
      }
    } catch {
      // fall through
    }
  }

  // Try static GitHub Pages snapshot
  const now = Date.now();
  if (!snapshotListingsCache || now - snapshotListingsCache.ts > SNAPSHOT_TTL_MS) {
    const snap = await fetchSnapshotJson<{ items: Listing[] }>('./data/listings.json');
    if (snap && Array.isArray(snap.items)) {
      snapshotListingsCache = { items: snap.items, ts: now };
    }
  }

  if (snapshotListingsCache) {
    const filtered = applyClientFilters(snapshotListingsCache.items, filters);
    return { items: filtered, total: filtered.length, isDemo: false };
  }

  const demoFiltered = applyClientFilters(DEMO_LISTINGS, filters);
  return { items: demoFiltered, total: demoFiltered.length, isDemo: true };
}

export async function fetchListingDetail(apiBase: string, id: number): Promise<Listing | null> {
  if (apiBase) {
    try {
      const res = await fetch(`${apiBase}/api/listings/${id}`);
      if (res.ok) return await res.json();
    } catch {
      // fall through
    }
  }
  if (snapshotListingsCache) {
    return snapshotListingsCache.items.find((l) => l.id === id) || null;
  }
  return DEMO_LISTINGS.find((l) => l.id === id) || null;
}
