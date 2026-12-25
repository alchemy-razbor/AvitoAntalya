import {
  Heart,
  LayoutGrid,
  Search,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import {
  fetchCategories,
  fetchListingDetail,
  fetchListings,
  fetchStats,
  getApiBaseUrl,
  setApiBaseUrl,
} from './api';
import { FilterSheet } from './components/FilterSheet';
import { ListingCard } from './components/ListingCard';
import { ListingDetailSheet } from './components/ListingDetailSheet';
import type { Category, FilterState, Listing, StatsResponse } from './types';

const DEFAULT_FILTERS: FilterState = {
  q: '',
  category: 'all',
  city_area: 'all',
  currency: 'all',
  min_price: '',
  max_price: '',
  risk_level: 'all',
  hide_high_risk: false,
  only_with_photo: false,
  sort: 'newest',
};

const FAVORITES_KEY = 'baraholka_favorites';

type Tab = 'feed' | 'favorites' | 'safety';

export default function App() {
  const [apiBase, setApiBase] = useState<string>(() => getApiBaseUrl());
  const [apiInput, setApiInput] = useState<string>(() => getApiBaseUrl());
  const [showSettings, setShowSettings] = useState(false);

  const [tab, setTab] = useState<Tab>('feed');
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [debouncedQ, setDebouncedQ] = useState('');
  const [showFilters, setShowFilters] = useState(false);

  const [categories, setCategories] = useState<Category[]>([]);
  const [areas, setAreas] = useState<string[]>([]);
  const [listings, setListings] = useState<Listing[]>([]);
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [isDemo, setIsDemo] = useState(false);
  const [loading, setLoading] = useState(true);

  const [selectedListing, setSelectedListing] = useState<Listing | null>(null);
  const [favorites, setFavorites] = useState<number[]>(() => {
    try {
      return JSON.parse(localStorage.getItem(FAVORITES_KEY) || '[]');
    } catch {
      return [];
    }
  });

  // Init Telegram WebApp SDK
  useEffect(() => {
    const tg = window.Telegram?.WebApp;
    tg?.ready();
    tg?.expand();
  }, []);

  // Debounce search query
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(filters.q), 250);
    return () => clearTimeout(t);
  }, [filters.q]);

  // Load categories & stats when apiBase changes
  useEffect(() => {
    let active = true;
    fetchCategories(apiBase).then((res) => {
      if (!active) return;
      setCategories(res.categories);
      setAreas(res.areas);
      setIsDemo(res.isDemo);
    });
    fetchStats(apiBase).then((s) => {
      if (active) setStats(s);
    });
    return () => {
      active = false;
    };
  }, [apiBase]);

  // Load listings on filter change
  useEffect(() => {
    let active = true;
    setLoading(true);
    fetchListings(apiBase, { ...filters, q: debouncedQ }).then((res) => {
      if (!active) return;
      setListings(res.items);
      setIsDemo(res.isDemo);
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [
    apiBase,
    debouncedQ,
    filters.category,
    filters.city_area,
    filters.currency,
    filters.min_price,
    filters.max_price,
    filters.risk_level,
    filters.hide_high_risk,
    filters.only_with_photo,
    filters.sort,
  ]);

  const toggleFavorite = (id: number) => {
    window.Telegram?.WebApp?.HapticFeedback?.impactOccurred('light');
    setFavorites((prev) => {
      const next = prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id];
      localStorage.setItem(FAVORITES_KEY, JSON.stringify(next));
      return next;
    });
  };

  const handleOpenListing = async (listing: Listing) => {
    setSelectedListing(listing);
    const full = await fetchListingDetail(apiBase, listing.id);
    if (full) setSelectedListing(full);
  };

  const activeFiltersCount = useMemo(() => {
    let c = 0;
    if (filters.city_area !== 'all') c++;
    if (filters.currency !== 'all') c++;
    if (filters.min_price || filters.max_price) c++;
    if (filters.risk_level !== 'all') c++;
    if (filters.hide_high_risk) c++;
    if (filters.only_with_photo) c++;
    if (filters.sort !== 'newest') c++;
    return c;
  }, [filters]);

  const visibleListings = useMemo(() => {
    if (tab === 'favorites') {
      return listings.filter((l) => favorites.includes(l.id));
    }
    if (tab === 'safety') {
      return listings
        .filter((l) => l.risk_level === 'high' || l.risk_level === 'medium')
        .sort((a, b) => b.risk_score - a.risk_score);
    }
    return listings;
  }, [tab, listings, favorites]);

  const saveApiSettings = () => {
    setApiBaseUrl(apiInput);
    setApiBase(apiInput.trim().replace(/\/+$/, ''));
    setShowSettings(false);
  };

  return (
    <div className="min-h-screen bg-[#f4f6f8] pb-20 text-slate-900">
      {/* Sticky Header */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur">
        <div className="mx-auto max-w-2xl px-3 pb-2.5 pt-3">
          <div className="mb-2 flex items-center justify-between gap-2">
            <div>
              <h1 className="flex items-center gap-1.5 text-lg font-extrabold tracking-tight text-slate-900">
                Анталья Барахолка
                {isDemo && (
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-800">
                    Demo
                  </span>
                )}
              </h1>
              <p className="text-[11px] text-slate-500">
                @{stats?.channel || 'baraholka_antalya_avito'} ·{' '}
                <span className="inline-flex items-center gap-0.5 text-sky-600">
                  <Sparkles className="h-3 w-3" />
                  {stats?.ai_model || 'Gemma 4 31B'}
                </span>
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowSettings(true)}
              aria-label="Настройки API"
              className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-100 text-slate-600 transition active:scale-95"
            >
              <Settings className="h-4.5 w-4.5" />
            </button>
          </div>

          {/* Search bar + Filter button */}
          <div className="flex gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={filters.q}
                onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))}
                placeholder="Поиск вещей, районов..."
                className="w-full rounded-xl bg-slate-100 py-2.5 pl-9 pr-8 text-sm outline-none ring-1 ring-transparent transition focus:bg-white focus:ring-sky-400"
              />
              {filters.q && (
                <button
                  type="button"
                  onClick={() => setFilters((f) => ({ ...f, q: '' }))}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
            <button
              type="button"
              onClick={() => setShowFilters(true)}
              className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-700 transition active:scale-95"
              aria-label="Фильтры"
            >
              <SlidersHorizontal className="h-4.5 w-4.5" />
              {activeFiltersCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4.5 w-4.5 items-center justify-center rounded-full bg-[#0090e0] text-[10px] font-bold text-white">
                  {activeFiltersCount}
                </span>
              )}
            </button>
          </div>

          {/* Horizontal Category Chips */}
          {tab === 'feed' && (
            <div className="no-scrollbar mt-2.5 flex gap-1.5 overflow-x-auto pb-0.5">
              <button
                type="button"
                onClick={() => setFilters((f) => ({ ...f, category: 'all' }))}
                className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                  filters.category === 'all'
                    ? 'bg-slate-900 text-white shadow-sm'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                Все
              </button>
              {categories.map((cat) => (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => setFilters((f) => ({ ...f, category: cat.id }))}
                  className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                    filters.category === cat.id
                      ? 'bg-slate-900 text-white shadow-sm'
                      : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                  }`}
                >
                  <span className="mr-1">{cat.emoji}</span>
                  {cat.name}
                  {cat.count > 0 && <span className="ml-1 opacity-60">{cat.count}</span>}
                </button>
              ))}
            </div>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-2xl px-3 pt-3">
        {tab === 'safety' && (
          <div className="mb-3 rounded-2xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950">
            <div className="mb-1 flex items-center gap-1.5 text-sm font-bold">
              <ShieldAlert className="h-4.5 w-4.5 text-amber-600" />
              Антифрод-монитор (6 месяцев)
            </div>
            <p className="leading-relaxed opacity-90">
              Отслеживаем смену <b>@username</b> и имени за последние 180 дней, дубли постов с разных
              аккаунтов, повтор телефонов и AI-признаки мошенничества (предоплата, подозрительно
              низкие цены, фишинг).
            </p>
            {stats && (
              <div className="mt-2.5 grid grid-cols-3 gap-2 text-center">
                <div className="rounded-xl bg-white/80 py-2">
                  <div className="text-base font-extrabold text-red-600">
                    {stats.high_risk_listings}
                  </div>
                  <div className="text-[10px] text-slate-500">Высокий риск</div>
                </div>
                <div className="rounded-xl bg-white/80 py-2">
                  <div className="text-base font-extrabold text-amber-600">
                    {stats.medium_risk_listings}
                  </div>
                  <div className="text-[10px] text-slate-500">Внимание</div>
                </div>
                <div className="rounded-xl bg-white/80 py-2">
                  <div className="text-base font-extrabold text-slate-800">
                    {stats.sellers_with_username_changes}
                  </div>
                  <div className="text-[10px] text-slate-500">Меняли ник</div>
                </div>
              </div>
            )}
          </div>
        )}

        {loading ? (
          <div className="grid grid-cols-2 gap-2.5">
            {Array.from({ length: 6 }).map((_, i) => (
              <div
                key={i}
                className="aspect-[3/4] animate-pulse rounded-2xl bg-slate-200/80"
              />
            ))}
          </div>
        ) : visibleListings.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-2xl bg-white py-14 text-center shadow-sm">
            <div className="text-3xl">{tab === 'favorites' ? '💛' : '🔍'}</div>
            <div className="mt-2 text-sm font-bold text-slate-800">
              {tab === 'favorites'
                ? 'В избранном пока пусто'
                : tab === 'safety'
                  ? 'Подозрительных объявлений не найдено'
                  : 'Ничего не найдено'}
            </div>
            <div className="mt-1 text-xs text-slate-500">
              {tab === 'favorites'
                ? 'Нажмите на сердечко на любой карточке'
                : 'Попробуйте изменить запрос или сбросить фильтры'}
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-2.5">
            {visibleListings.map((item) => (
              <ListingCard
                key={item.id}
                listing={item}
                apiBase={apiBase}
                isFavorite={favorites.includes(item.id)}
                onToggleFavorite={toggleFavorite}
                onSelect={handleOpenListing}
              />
            ))}
          </div>
        )}
      </main>

      {/* Bottom Tab Bar */}
      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur">
        <div className="mx-auto grid max-w-2xl grid-cols-3">
          <button
            type="button"
            onClick={() => setTab('feed')}
            className={`flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-semibold transition ${
              tab === 'feed' ? 'text-[#0090e0]' : 'text-slate-500'
            }`}
          >
            <LayoutGrid className="h-5 w-5" />
            Лента
          </button>
          <button
            type="button"
            onClick={() => setTab('favorites')}
            className={`relative flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-semibold transition ${
              tab === 'favorites' ? 'text-[#0090e0]' : 'text-slate-500'
            }`}
          >
            <Heart className="h-5 w-5" />
            Избранное
            {favorites.length > 0 && (
              <span className="absolute right-[28%] top-1.5 rounded-full bg-rose-500 px-1.5 text-[9px] font-bold text-white">
                {favorites.length}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={() => setTab('safety')}
            className={`flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-semibold transition ${
              tab === 'safety' ? 'text-[#0090e0]' : 'text-slate-500'
            }`}
          >
            <ShieldAlert className="h-5 w-5" />
            Антифрод
          </button>
        </div>
      </nav>

      {/* Sheets */}
      {selectedListing && (
        <ListingDetailSheet
          listing={selectedListing}
          apiBase={apiBase}
          isFavorite={favorites.includes(selectedListing.id)}
          onToggleFavorite={toggleFavorite}
          onClose={() => setSelectedListing(null)}
        />
      )}

      {showFilters && (
        <FilterSheet
          filters={filters}
          areas={areas}
          onChange={setFilters}
          onReset={() => setFilters(DEFAULT_FILTERS)}
          onClose={() => setShowFilters(false)}
        />
      )}

      {showSettings && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 backdrop-blur-[2px] sm:items-center">
          <div className="w-full max-w-md rounded-t-3xl bg-white p-4 shadow-2xl sm:rounded-3xl">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Подключение к серверу</h3>
              <button
                type="button"
                onClick={() => setShowSettings(false)}
                className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-100 text-slate-600"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mb-3 text-xs leading-relaxed text-slate-500">
              Укажите HTTPS-адрес вашего Docker-бэкенда (например{' '}
              <code className="rounded bg-slate-100 px-1">https://api.example.com</code>). Если
              поле пустое, показывается локальный демо-каталог.
            </p>
            <input
              type="url"
              value={apiInput}
              onChange={(e) => setApiInput(e.target.value)}
              placeholder="https://api.your-domain.com"
              className="mb-3 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm outline-none focus:border-sky-500"
            />
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setApiInput('');
                  setApiBaseUrl('');
                  setApiBase('');
                  setShowSettings(false);
                }}
                className="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700"
              >
                Демо
              </button>
              <button
                type="button"
                onClick={saveApiSettings}
                className="flex-1 rounded-xl bg-[#0090e0] py-2.5 text-sm font-bold text-white"
              >
                Сохранить
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
