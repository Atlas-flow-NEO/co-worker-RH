import type { CSSProperties } from 'react';
import {
  Armchair, Car, Headphones, IdCard, Laptop, Monitor, Package, Printer, Smartphone, Tablet, type LucideIcon,
} from 'lucide-react';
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
  n == null ? '\u2014' : Math.round(n).toLocaleString('fr-FR').replace(/[\u202f\u00a0\s]/g, '\u00a0');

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

// ── Code 128 (set B): the barcode printed on products, read by any USB / phone scanner ──
const C128 = ('212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222 '
  + '123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 '
  + '111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 '
  + '231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421 '
  + '141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 '
  + '124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 '
  + '311141 411131 211412 211214 211232 2331112').split(' ');

/** Module widths (bar, space, bar…) of `text` in Code 128 B, quiet zones excluded. */
export function code128(text: string): number[] {
  const vals = [...text].map(ch => { const v = ch.charCodeAt(0) - 32; return v >= 0 && v < 95 ? v : 0; });
  const check = (104 + vals.reduce((sum, v, i) => sum + v * (i + 1), 0)) % 103;
  return [104, ...vals, check, 106].flatMap(v => [...C128[v]].map(Number));
}

/** SVG barcode with the human-readable code under it (like a product label). */
export function barcodeSvg(text: string, { height = 56, module = 2, caption = true }: { height?: number; module?: number; caption?: boolean } = {}): string {
  const widths = code128(text);
  const quiet = 10;
  const total = widths.reduce((a, b) => a + b, 0) + quiet * 2;
  let x = quiet, rects = '';
  widths.forEach((w, i) => { if (i % 2 === 0) rects += `<rect x="${x}" y="0" width="${w}" height="${height}"/>`; x += w; });
  const capH = caption ? 16 : 0;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${height + capH}" width="${total * module}" height="${(height + capH) * module}" shape-rendering="crispEdges" style="max-width:100%;height:auto">`
    + `<rect width="${total}" height="${height + capH}" fill="#fff"/><g fill="#0a1c24">${rects}</g>`
    + (caption ? `<text x="${total / 2}" y="${height + 13}" text-anchor="middle" font-family="ui-monospace,Consolas,monospace" font-size="12" letter-spacing="2" fill="#0a1c24">${esc(text)}</text>` : '')
    + '</svg>';
}

/** What the barcode carries: the inventory code (typed by a scanner into the search box). */
export const barcodeValue = (a: { id: string; asset_tag?: string | null }) => a.asset_tag || a.id.slice(0, 8).toUpperCase();

/** A serial number for items that have none: SN + date + 4 random characters. */
export const generateSerial = () =>
  `SN${new Date().toISOString().slice(2, 10).replace(/-/g, '')}${Math.random().toString(36).slice(2, 6).toUpperCase()}`;

function esc(s: string) { return s.replace(/[&<>"]/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]!)); }

/** Opens a print sheet of barcode labels (3 per row on A4), one per asset. */
export function printLabels(items: { id: string; name: string; asset_tag?: string | null; serial_number?: string | null }[], company: string) {
  const w = window.open('', '_blank');
  if (!w) return false;
  const cards = items.map(a => `
    <div class="l"><div class="c">${esc(company)}</div><div class="n">${esc(a.name)}</div>
      <div class="b">${barcodeSvg(barcodeValue(a), { height: 46, module: 1.6 })}</div>
      ${a.serial_number ? `<div class="s">S/N ${esc(a.serial_number)}</div>` : ''}
    </div>`).join('');
  w.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>Étiquettes</title><style>
    @page{size:A4;margin:10mm} body{margin:0;font-family:system-ui,sans-serif;color:#0a1c24}
    .g0{display:grid;grid-template-columns:repeat(3,1fr);gap:4mm}
    .l{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1mm;border:1px dashed #b9c8cd;border-radius:3mm;padding:3mm;break-inside:avoid;height:36mm;box-sizing:border-box;text-align:center;overflow:hidden}
    .c{font-size:6.5pt;color:#5d7079;text-transform:uppercase;letter-spacing:.08em}
    .n{font-size:8.5pt;font-weight:700;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
    .b svg{width:52mm;height:auto}.s{font-size:6.5pt;color:#5d7079}
  </style></head><body><div class="g0">${cards}</div><script>window.onload=()=>{window.print()}</script></body></html>`);
  w.document.close();
  return true;
}
