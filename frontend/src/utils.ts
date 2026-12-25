const CURRENCY_SYMBOL: Record<string, string> = {
  TRY: '₺',
  USD: '$',
  EUR: '€',
  RUB: '₽',
};

export function formatPrice(price: number | null, currency: string | null, isFree: boolean): string {
  if (isFree) return 'Бесплатно';
  if (price === null || Number.isNaN(price)) return 'Договорная';
  const formatted = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 }).format(price);
  const sym = currency ? CURRENCY_SYMBOL[currency] || currency : '';
  return `${formatted} ${sym}`.trim();
}

export function formatRelativeTime(isoDate: string): string {
  const date = new Date(isoDate);
  const diffMs = Date.now() - date.getTime();
  const mins = Math.floor(diffMs / 60_000);
  if (mins < 1) return 'только что';
  if (mins < 60) return `${mins} мин назад`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} ч назад`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days} дн назад`;
  return date.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' });
}

export function formatDateShort(isoDate: string): string {
  return new Date(isoDate).toLocaleDateString('ru-RU', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

export function openTelegramLink(url: string): void {
  const tg = window.Telegram?.WebApp;
  if (tg?.openTelegramLink && url.startsWith('https://t.me/')) {
    tg.openTelegramLink(url);
  } else if (tg?.openLink) {
    tg.openLink(url);
  } else {
    window.open(url, '_blank', 'noopener,noreferrer');
  }
}
