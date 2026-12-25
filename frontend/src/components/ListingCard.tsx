import { AlertTriangle, Heart, MapPin, ShieldAlert, ShieldCheck } from 'lucide-react';
import { resolvePhotoUrl } from '../api';
import type { Listing } from '../types';
import { formatPrice, formatRelativeTime } from '../utils';

interface Props {
  listing: Listing;
  apiBase: string;
  isFavorite: boolean;
  onToggleFavorite: (id: number) => void;
  onSelect: (listing: Listing) => void;
}

export function ListingCard({ listing, apiBase, isFavorite, onToggleFavorite, onSelect }: Props) {
  const photo = listing.photos[0] ? resolvePhotoUrl(listing.photos[0], apiBase) : '';

  const riskBadge =
    listing.risk_level === 'high' ? (
      <span className="inline-flex items-center gap-1 rounded-full bg-red-600/95 px-2 py-0.5 text-[10px] font-semibold text-white shadow-sm">
        <ShieldAlert className="h-3 w-3" />
        Риск {listing.risk_score}
      </span>
    ) : listing.risk_level === 'medium' ? (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/95 px-2 py-0.5 text-[10px] font-semibold text-white shadow-sm">
        <AlertTriangle className="h-3 w-3" />
        Проверить
      </span>
    ) : (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-600/90 px-2 py-0.5 text-[10px] font-semibold text-white shadow-sm">
        <ShieldCheck className="h-3 w-3" />
        ОК
      </span>
    );

  return (
    <div
      onClick={() => onSelect(listing)}
      className="group flex cursor-pointer flex-col overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-black/5 transition active:scale-[0.985]"
    >
      <div className="relative aspect-[4/3] w-full overflow-hidden bg-slate-100">
        {photo ? (
          <img
            src={photo}
            alt={listing.title}
            loading="lazy"
            className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center text-xs font-medium text-slate-400">
            Без фото
          </div>
        )}
        <div className="absolute left-2 top-2">{riskBadge}</div>
        <button
          type="button"
          aria-label="В избранное"
          onClick={(e) => {
            e.stopPropagation();
            onToggleFavorite(listing.id);
          }}
          className="absolute right-2 top-2 flex h-7 w-7 items-center justify-center rounded-full bg-white/90 text-slate-600 shadow-sm backdrop-blur transition active:scale-90"
        >
          <Heart
            className={`h-4 w-4 ${isFavorite ? 'fill-rose-500 text-rose-500' : 'text-slate-600'}`}
          />
        </button>
      </div>

      <div className="flex flex-1 flex-col gap-1 p-2.5">
        <div className="text-[15px] font-bold leading-tight text-slate-900">
          {formatPrice(listing.price, listing.currency, listing.is_free)}
          {listing.is_negotiable && !listing.is_free && (
            <span className="ml-1 text-[10px] font-medium text-slate-400">торг</span>
          )}
        </div>
        <div className="line-clamp-2 text-[13px] font-medium leading-snug text-slate-800">
          {listing.title}
        </div>
        <div className="mt-auto flex items-center justify-between gap-1 pt-1 text-[11px] text-slate-400">
          <span className="flex min-w-0 items-center gap-0.5 truncate">
            <MapPin className="h-3 w-3 shrink-0" />
            <span className="truncate">{listing.city_area || 'Анталья'}</span>
          </span>
          <span className="shrink-0">{formatRelativeTime(listing.posted_at)}</span>
        </div>
      </div>
    </div>
  );
}
