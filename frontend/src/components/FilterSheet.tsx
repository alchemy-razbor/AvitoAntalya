import { RotateCcw, X } from 'lucide-react';
import type { FilterState } from '../types';

interface Props {
  filters: FilterState;
  areas: string[];
  onChange: (next: FilterState) => void;
  onReset: () => void;
  onClose: () => void;
}

export function FilterSheet({ filters, areas, onChange, onReset, onClose }: Props) {
  const update = <K extends keyof FilterState>(key: K, value: FilterState[K]) => {
    onChange({ ...filters, [key]: value });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 backdrop-blur-[2px] sm:items-center">
      <div className="flex max-h-[88vh] w-full max-w-lg flex-col rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl">
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3.5">
          <h3 className="text-base font-bold text-slate-900">Фильтры</h3>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onReset}
              className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-slate-500 hover:bg-slate-100"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Сбросить
            </button>
            <button
              type="button"
              onClick={onClose}
              className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-100 text-slate-600"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="space-y-4 overflow-y-auto p-4 text-sm">
          {/* Sort */}
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-500">
              Сортировка
            </label>
            <select
              value={filters.sort}
              onChange={(e) => update('sort', e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm font-medium outline-none focus:border-sky-500"
            >
              <option value="newest">Сначала новые</option>
              <option value="price_asc">Сначала дешевле</option>
              <option value="price_desc">Сначала дороже</option>
              <option value="risk_asc">Сначала безопасные</option>
              <option value="risk_desc">По уровню риска</option>
            </select>
          </div>

          {/* Area */}
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-500">
              Район Антальи
            </label>
            <select
              value={filters.city_area}
              onChange={(e) => update('city_area', e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm font-medium outline-none focus:border-sky-500"
            >
              <option value="all">Любой район</option>
              {areas.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </div>

          {/* Price range */}
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-500">
              Цена и валюта
            </label>
            <div className="grid grid-cols-3 gap-2">
              <input
                type="number"
                inputMode="numeric"
                placeholder="От"
                value={filters.min_price}
                onChange={(e) => update('min_price', e.target.value)}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 outline-none focus:border-sky-500"
              />
              <input
                type="number"
                inputMode="numeric"
                placeholder="До"
                value={filters.max_price}
                onChange={(e) => update('max_price', e.target.value)}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 outline-none focus:border-sky-500"
              />
              <select
                value={filters.currency}
                onChange={(e) => update('currency', e.target.value)}
                className="rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-2.5 font-medium outline-none focus:border-sky-500"
              >
                <option value="all">Все</option>
                <option value="TRY">₺ TRY</option>
                <option value="USD">$ USD</option>
                <option value="EUR">€ EUR</option>
                <option value="RUB">₽ RUB</option>
              </select>
            </div>
          </div>

          {/* Risk level filter */}
          <div>
            <label className="mb-1.5 block text-xs font-bold uppercase tracking-wide text-slate-500">
              Антифрод-фильтр
            </label>
            <select
              value={filters.risk_level}
              onChange={(e) => update('risk_level', e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm font-medium outline-none focus:border-sky-500"
            >
              <option value="all">Показывать все</option>
              <option value="low">Только безопасные (ОК)</option>
              <option value="medium">Только с предупреждением</option>
              <option value="high">Только высокий риск</option>
            </select>
          </div>

          {/* Toggles */}
          <div className="space-y-2.5 pt-1">
            <label className="flex cursor-pointer items-center justify-between rounded-xl bg-slate-50 px-3 py-2.5">
              <span className="font-medium text-slate-800">Скрыть высокий риск мошенничества</span>
              <input
                type="checkbox"
                checked={filters.hide_high_risk}
                onChange={(e) => update('hide_high_risk', e.target.checked)}
                className="h-4 w-4 accent-[#0090e0]"
              />
            </label>
            <label className="flex cursor-pointer items-center justify-between rounded-xl bg-slate-50 px-3 py-2.5">
              <span className="font-medium text-slate-800">Только с фото</span>
              <input
                type="checkbox"
                checked={filters.only_with_photo}
                onChange={(e) => update('only_with_photo', e.target.checked)}
                className="h-4 w-4 accent-[#0090e0]"
              />
            </label>
          </div>
        </div>

        <div className="border-t border-slate-100 p-4">
          <button
            type="button"
            onClick={onClose}
            className="w-full rounded-xl bg-[#0090e0] py-3 text-sm font-bold text-white shadow-sm transition active:scale-[0.98]"
          >
            Показать объявления
          </button>
        </div>
      </div>
    </div>
  );
}
