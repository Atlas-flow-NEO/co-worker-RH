import type { CSSProperties } from 'react';
import {
  Armchair, Car, Headphones, IdCard, Laptop, Monitor, Package, Printer, Smartphone, Tablet, type LucideIcon,
} from 'lucide-react';
import qrcode from 'qrcode-generator';
import type { AssetCondition, AssetStatus } from '@/services/api';
import type { TKey } from '@/lib/lang';

export const DISPLAY = "'Bricolage Grotesque',system-ui,sans-serif";
export const MONO = "'Geist Mono',monospace";

export const CATEGORIES: { key: string; label: TKey; icon: LucideIcon; color: string; bg: string }[] = [
  { key: 'laptop', label: 'inv_cat_laptop', icon: Laptop, color: '#0e6f84', bg: '#e4f2f4' },
  { key: 'screen', label: 'inv_cat_screen', icon: Monitor, color: '#2f6fd1', bg: '#e6effc' },
  { key: 'phone', label: 'inv_cat_phone', icon: Smartphone, color: '#6d5ad6', bg: '#ece9fb' },
  { key: 'tablet', label: 'inv_cat_tablet', icon: Tablet, color: '#9a4fc4', bg: '#f3e9fa' },
  { key: 'accessory', label: 'inv_cat_accessory', icon: Headphones, color: '#b06b0c', bg: '#fbefda' },
  { key: 'printer', label: 'inv_cat_printer', icon: Printer, color: '#52646d', bg: '#eef2f4' },
  { key: 'vehicle', label: 'inv_cat_vehicle', icon: Car, color: '#df5740', bg: '#fbe9e6' },
  { key: 'furniture', label: 'inv_cat_furniture', icon: Armchair, color: '#16a06b', bg: '#e1f5ec' },
  { key: 'badge', label: 'inv_cat_badge', icon: IdCard, color: '#0b5f72', bg: '#dff3f6' },
  { key: 'other', label: 'inv_cat_other', icon: Package, color: '#5f7079', bg: '#f1f4f5' },
];
export const categoryOf = (key?: string | null) => CATEGORIES.find(c => c.key === key) ?? CATEGORIES[CATEGORIES.length - 1];

export const STATUS: Record<AssetStatus, { label: TKey; bg: string; fg: string; dot: string }> = {
  available: { label: 'inv_st_available', bg: '#e1f5ec', fg: '#0f6f49', dot: '#16a06b' },
  assigned: { label: 'inv_st_assigned', bg: '#e4f2f4', fg: '#0b5f72', dot: '#16b6c8' },
  repair: { label: 'inv_st_repair', bg: '#fbefda', fg: '#8a5207', dot: '#df9326' },
  retired: { label: 'inv_st_retired', bg: '#eef2f4', fg: '#52646d', dot: '#9fb0b7' },
  lost: { label: 'inv_st_lost', bg: '#fbe9e6', fg: '#a33a28', dot: '#df5740' },
};

export const CONDITIONS: { key: AssetCondition; label: TKey }[] = [
  { key: 'new', label: 'inv_cond_new' },
  { key: 'good', label: 'inv_cond_good' },
  { key: 'fair', label: 'inv_cond_fair' },
  { key: 'damaged', label: 'inv_cond_damaged' },
];

export const money = (n?: number | null) =>
  n == null ? '—' : Math.round(n).toLocaleString('fr-FR').replace(/[  \s]/g, ' ');

export const dmy = (v?: string | null) => (v ? v.slice(0, 10).split('-').reverse().join('/') : '—');

export function StatusChip({ status, t }: { status: AssetStatus; t: (k: TKey) => string }) {
  const s = STATUS[status] ?? STATUS.available;
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, height: 24, padding: '0 10px', borderRadius: 99, background: s.bg, color: s.fg, fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap' }}>
      <span style={{ width: 6, height: 6, borderRadius: '50%', background: s.dot }} />{t(s.label)}
    </span>
  );
}

export function CategoryTile({ category, size = 38, photo }: { category?: string | null; size?: number; photo?: string | null }) {
  const c = categoryOf(category);
  const Icon = c.icon;
  const box: CSSProperties = { width: size, height: size, borderRadius: size * 0.3, flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', background: c.bg, color: c.color, overflow: 'hidden' };
  return photo ? <span style={box}><img src={photo} alt="" style={{ width: '100%', height: '100%', objectFit: 'cover' }} /></span> : <span style={box}><Icon size={size * 0.48} /></span>;
}

/** SVG markup of a QR code (crisp at any print size). */
export function qrSvg(text: string, px = 160): string {
  const qr = qrcode(0, 'M');
  qr.addData(text);
  qr.make();
  const n = qr.getModuleCount();
  let d = '';
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) d += `M${c},${r}h1v1h-1z`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-2 -2 ${n + 4} ${n + 4}" width="${px}" height="${px}" shape-rendering="crispEdges"><rect x="-2" y="-2" width="${n + 4}" height="${n + 4}" fill="#fff"/><path d="${d}" fill="#0a1c24"/></svg>`;
}

export const assetLink = (id: string) => `${window.location.origin}/app/inventory?asset=${id}`;

const esc = (s: string) => s.replace(/[&<>"]/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]!));

/** Opens a print sheet of QR labels (3 per row on A4), one per asset. */
export function printLabels(items: { id: string; name: string; asset_tag?: string | null; serial_number?: string | null }[], company: string) {
  const w = window.open('', '_blank');
  if (!w) return false;
  const cards = items.map(a => `
    <div class="l">${qrSvg(assetLink(a.id), 92)}
      <div class="t"><div class="c">${esc(company)}</div><div class="g">${esc(a.asset_tag || '')}</div>
      <div class="n">${esc(a.name)}</div>${a.serial_number ? `<div class="s">S/N ${esc(a.serial_number)}</div>` : ''}</div>
    </div>`).join('');
  w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>Étiquettes</title><style>
    @page{size:A4;margin:10mm} body{margin:0;font-family:system-ui,sans-serif;color:#0a1c24}
    .g0{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm}
    .l{display:flex;gap:3mm;align-items:center;border:1px dashed #b9c8cd;border-radius:3mm;padding:3mm;break-inside:avoid;height:30mm;box-sizing:border-box}
    .t{min-width:0}.c{font-size:7pt;color:#5d7079;text-transform:uppercase;letter-spacing:.06em}
    .g{font:700 12pt ui-monospace,monospace;color:#0e6f84;margin-top:1mm}.n{font-size:8.5pt;font-weight:600;margin-top:1mm;overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
    .s{font-size:7pt;color:#5d7079;margin-top:.5mm}
  </style></head><body><div class="g0">${cards}</div><script>window.onload=()=>{window.print()}</script></body></html>`);
  w.document.close();
  return true;
}
