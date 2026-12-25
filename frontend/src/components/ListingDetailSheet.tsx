import {
  AlertTriangle,
  ArrowLeft,
  ExternalLink,
  Heart,
  History,
  MapPin,
  MessageCircle,
  Phone,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { resolvePhotoUrl } from '../api';
import type { Listing } from '../types';
import { formatDateShort, formatPrice, formatRelativeTime, openTelegramLink } from '../utils';

interface Props {
  listing: Listing;
  apiBase: string;
  isFavorite: boolean;
  onToggleFavorite: (id: number) => void;
  onClose: () => void;
}

export function ListingDetailSheet({
  listing,
  apiBase,
  isFavorite,
  onToggleFavorite,
  onClose,
}: Props) {
  const [photoIdx, setPhotoIdx] = useState(0);
  const photos = listing.photos.map((p) => resolvePhotoUrl(p, apiBase)).filter(Boolean);
  const seller = listing.seller;
  const history = seller?.history || [];

  // Show native Telegram BackButton & support Escape key
  useEffect(() => {
    const bb = window.Telegram?.WebApp?.BackButton;
    bb?.show();
    bb?.onClick(onClose);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      bb?.offClick(onClose);
      bb?.hide();
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [onClose]);

  const riskBoxClass =
    listing.risk_level === 'high'
      ? 'border-red-200 bg-red-50 text-red-900'
      : listing.risk_level === 'medium'
        ? 'border-amber-200 bg-amber-50 text-amber-900'
        : 'border-emerald-200 bg-emerald-50 text-emerald-900';

  const contactUsername = listing.contact_username || seller?.username;

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 backdrop-blur-[2px] sm:items-center"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="relative flex max-h-[92vh] w-full max-w-lg flex-col overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl"
      >
        {/* Top Floating Controls */}
        <button
          type="button"
          onClick={onClose}
          className="absolute left-3 top-3 z-20 inline-flex h-9 items-center gap-1 rounded-full bg-white/95 px-3 text-sm font-semibold text-slate-800 shadow-md backdrop-blur transition active:scale-95"
        >
          <ArrowLeft className="h-4 w-4" />
          Назад
        </button>
        <div className="absolute right-3 top-3 z-20 flex gap-2">
          <button
            type="button"
            onClick={() => onToggleFavorite(listing.id)}
            className="flex h-9 w-9 items-center justify-center rounded-full bg-white/95 text-slate-700 shadow-md backdrop-blur"
          >
            <Heart className={`h-5 w-5 ${isFavorite ? 'fill-rose-500 text-rose-500' : ''}`} />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Закрыть"
            className="flex h-9 w-9 items-center justify-center rounded-full bg-white/95 text-slate-700 shadow-md backdrop-blur"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 overflow-y-auto pb-24">
          {/* Photo gallery */}
          <div className="relative aspect-[4/3] w-full shrink-0 bg-slate-100">
            {photos.length > 0 ? (
              <>
                <img
                  src={photos[photoIdx]}
                  alt={listing.title}
                  className="h-full w-full object-cover"
                />
                {photos.length > 1 && (
                  <div className="absolute bottom-3 left-1/2 flex -translate-x-1/2 gap-1.5 rounded-full bg-black/40 px-2.5 py-1 backdrop-blur">
                    {photos.map((_, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => setPhotoIdx(idx)}
                        className={`h-1.5 rounded-full transition-all ${
                          idx === photoIdx ? 'w-4 bg-white' : 'w-1.5 bg-white/50'
                        }`}
                      />
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="flex h-full w-full items-center justify-center text-sm text-slate-400">
                Фотографии не прикреплены
              </div>
            )}
          </div>

          <div className="space-y-4 p-4">
            {/* Price & Title */}
            <div>
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="text-2xl font-extrabold text-slate-900">
                  {formatPrice(listing.price, listing.currency, listing.is_free)}
                </span>
                {listing.is_negotiable && !listing.is_free && (
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                    Возможен торг
                  </span>
                )}
                {listing.condition === 'new' && (
                  <span className="rounded-md bg-sky-100 px-2 py-0.5 text-xs font-medium text-sky-700">
                    Новое
                  </span>
                )}
                {listing.condition === 'used' && (
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                    Б/у
                  </span>
                )}
              </div>
              <h2 className="mt-1 text-lg font-bold leading-snug text-slate-900">
                {listing.title}
              </h2>
              <div className="mt-1.5 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5" />
                  {listing.city_area || 'Анталья'}
                </span>
                <span>{formatRelativeTime(listing.posted_at)}</span>
                {listing.subcategory && (
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600">
                    {listing.subcategory}
                  </span>
                )}
              </div>
            </div>

            {/* Anti-Fraud Panel */}
            <div className={`rounded-2xl border p-3.5 ${riskBoxClass}`}>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm font-bold">
                  {listing.risk_level === 'high' ? (
                    <ShieldAlert className="h-5 w-5 text-red-600" />
                  ) : listing.risk_level === 'medium' ? (
                    <AlertTriangle className="h-5 w-5 text-amber-600" />
                  ) : (
                    <ShieldCheck className="h-5 w-5 text-emerald-600" />
                  )}
                  <span>
                    {listing.risk_level === 'high'
                      ? 'Высокий риск мошенничества'
                      : listing.risk_level === 'medium'
                        ? 'Есть сигналы — будьте внимательны'
                        : 'Признаков мошенничества не найдено'}
                  </span>
                </div>
                <span className="rounded-full bg-white/80 px-2 py-0.5 text-xs font-bold">
                  {listing.risk_score}/100
                </span>
              </div>

              {listing.risk_flags.length > 0 && (
                <ul className="mt-2.5 space-y-1.5 text-xs">
                  {listing.risk_flags.map((flag, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-current opacity-70" />
                      <span>{flag.label}</span>
                    </li>
                  ))}
                </ul>
              )}

              {listing.ai_model && (
                <div className="mt-2.5 flex items-center gap-1 text-[11px] opacity-75">
                  <Sparkles className="h-3 w-3" />
                  <span>Анализ: {listing.ai_model}</span>
                </div>
              )}
            </div>

            {/* Description */}
            <div>
              <h3 className="mb-1.5 text-sm font-bold text-slate-900">Описание</h3>
              <p className="whitespace-pre-line text-sm leading-relaxed text-slate-700">
                {listing.description}
              </p>
            </div>

            {/* Seller & 6-month Username Change History */}
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-3.5">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="text-sm font-bold text-slate-900">
                    {seller?.display_name || (contactUsername ? `@${contactUsername}` : 'Продавец')}
                  </div>
                  <div className="text-xs text-slate-500">
                    {contactUsername ? `@${contactUsername}` : 'Контакт в посте'}
                    {seller ? ` · ${seller.posts_count} объявл.` : ''}
                  </div>
                </div>
                {seller && (
                  <div
                    className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                      seller.username_changes_180d >= 2
                        ? 'bg-red-100 text-red-700'
                        : seller.username_changes_180d === 1
                          ? 'bg-amber-100 text-amber-700'
                          : 'bg-emerald-100 text-emerald-700'
                    }`}
                  >
                    Смен ника (6 мес.): {seller.username_changes_180d}
                  </div>
                )}
              </div>

              {listing.contact_phone && (
                <div className="mt-2 flex items-center gap-1.5 text-xs font-medium text-slate-700">
                  <Phone className="h-3.5 w-3.5 text-slate-400" />
                  <a href={`tel:${listing.contact_phone}`} className="hover:underline">
                    {listing.contact_phone}
                  </a>
                </div>
              )}

              {history.length > 0 && (
                <div className="mt-3 border-t border-slate-200 pt-3">
                  <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                    <History className="h-3.5 w-3.5 text-slate-500" />
                    История наблюдений ника и имени (180 дней)
                  </div>
                  <div className="space-y-1.5">
                    {history.map((entry, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between gap-2 rounded-lg bg-white px-2.5 py-1.5 text-xs ring-1 ring-slate-200/70"
                      >
                        <div className="min-w-0 truncate">
                          <span className="font-semibold text-slate-800">
                            {entry.username ? `@${entry.username}` : 'без @ника'}
                          </span>
                          {entry.display_name && (
                            <span className="ml-1.5 text-slate-500">({entry.display_name})</span>
                          )}
                        </div>
                        <span className="shrink-0 text-[11px] text-slate-400">
                          {formatDateShort(entry.observed_at)}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Sticky Footer CTAs */}
        <div className="absolute inset-x-0 bottom-0 flex gap-2 border-t border-slate-200 bg-white/95 p-3 backdrop-blur">
          {contactUsername && (
            <button
              type="button"
              onClick={() => openTelegramLink(`https://t.me/${contactUsername}`)}
              className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#0090e0] px-4 py-3 text-sm font-bold text-white shadow-sm transition active:scale-[0.98]"
            >
              <MessageCircle className="h-4 w-4" />
              Написать продавцу
            </button>
          )}
          {listing.telegram_url && (
            <button
              type="button"
              onClick={() => openTelegramLink(listing.telegram_url!)}
              className={`flex items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-semibold text-slate-800 transition active:scale-[0.98] ${
                contactUsername ? '' : 'flex-1'
              }`}
            >
              <ExternalLink className="h-4 w-4" />
              {contactUsername ? 'Пост' : 'Открыть в канале'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
