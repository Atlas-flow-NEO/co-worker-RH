import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import {
  ArrowRight, Boxes, CircleAlert, FileSpreadsheet, LayoutGrid, List, PackageCheck, PackageOpen, Plus, Barcode, ShieldAlert,
  Upload, UserRoundX, Users, Wrench,
} from 'lucide-react';
import { getAppSettings } from '@/lib/appSettings';
import { exportAssetsCsv, getApiError, getAssetStats, importAssets, listAssets } from '@/services/api';
import type { Asset, AssetStatus } from '@/services/api';
import { RV, CountText } from '@/components/motion';
import { SearchInput, SegmentedTabs, Spinner } from '@/components/ui';
import { useLang, type TKey } from '@/lib/lang';
import { useNotify } from '@/lib/notify';
import { tf } from '@/lib/format';
import { avatarGradient, initialsOf } from '@/lib/visual';
import { AssetDetailDrawer, AssetFormDrawer } from './AssetDrawers';
import { CATEGORIES, CategoryTile, DISPLAY, MONO, STATUS, StatusChip, categoryOf, dmy, money, printLabels } from './inventoryShared';
import './InventoryPage.css';

const LOCALE: Record<string, string> = { fr: 'fr-FR', en: 'en-GB', ar: 'ar-MA' };
type Filter = 'all' | AssetStatus;
const FILTERS: Filter[] = ['all', 'assigned', 'available', 'repair', 'retired', 'lost'];

export default function InventoryPage() {
  const { t, lang } = useLang();
  const notify = useNotify();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState('');
  const [status, setStatus] = useState<Filter>('all');
  const [cat, setCat] = useState('');
  const [loc, setLoc] = useState('');
  const [view, setView] = useState<'table' | 'grid'>(() => (localStorage.getItem('inv-view') === 'grid' ? 'grid' : 'table'));
  const [form, setForm] = useState<{ open: boolean; asset?: Asset | null }>({ open: false });
  const fileRef = useRef<HTMLInputElement>(null);
  const openId = params.get('asset');
  const setOpenId = (id: string | null) => setParams(p => { const n = new URLSearchParams(p); if (id) n.set('asset', id); else n.delete('asset'); return n; }, { replace: true });

  const { data, isLoading } = useQuery({ queryKey: ['assets'], queryFn: () => listAssets() });
  const { data: stats } = useQuery({ queryKey: ['asset-stats'], queryFn: getAssetStats });
  const { data: settings } = useQuery({ queryKey: ['app-settings'], queryFn: getAppSettings, staleTime: 300_000 });
  const company = settings?.company.name ?? 'Atlas NéoDig';
  const assets = useMemo(() => data?.data ?? [], [data]);
  const locations = useMemo(() => [...new Set(assets.map(a => a.location).filter(Boolean) as string[])].sort(), [assets]);
  const usedCats = useMemo(() => CATEGORIES.filter(c => assets.some(a => categoryOf(a.category).key === c.key)), [assets]);

  const shown = useMemo(() => {
    const s = q.trim().toLowerCase();
    return assets.filter(a =>
      (status === 'all' || a.status === status) &&
      (!cat || categoryOf(a.category).key === cat) &&
      (!loc || a.location === loc) &&
      (!s || [a.name, a.asset_tag, a.serial_number, a.brand, a.model, a.employees?.full_name, a.employees?.department, a.location]
        .some(v => v?.toLowerCase().includes(s))));
  }, [assets, q, status, cat, loc]);

  // Barcode scanner: it types the code fast and ends with Enter. Open the item it names, wherever the focus is.
  const assetsRef = useRef(assets);
  useEffect(() => { assetsRef.current = assets; }, [assets]);
  useEffect(() => {
    let buf = '', last = 0;
    const onKey = (e: KeyboardEvent) => {
      const now = Date.now();
      if (now - last > 60) buf = '';
      last = now;
      if (e.key === 'Enter') {
        const code = buf.trim().toLowerCase();
        buf = '';
        if (code.length < 4) return;
        const hit = assetsRef.current.find(a => a.asset_tag?.toLowerCase() === code || a.serial_number?.toLowerCase() === code);
        if (hit) { e.preventDefault(); setQ(''); setOpenId(hit.id); }
      } else if (e.key.length === 1) buf += e.key;
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const importer = useMutation({
    mutationFn: importAssets,
    onSuccess: r => {
      qc.invalidateQueries({ queryKey: ['assets'] });
      qc.invalidateQueries({ queryKey: ['asset-stats'] });
      const notes = [
        r.errors.length ? tf(t('inv_import_errors'), { n: r.errors.length, first: `${r.errors[0].line}: ${r.errors[0].error}` }) : '',
        r.unknown_people?.length ? tf(t('inv_import_unknown'), { names: r.unknown_people.slice(0, 4).join(', ') }) : '',
      ].filter(Boolean).join(' · ');
      (r.created ? notify.success : notify.error)(tf(t('inv_imported'), { n: r.created }), notes ? { description: notes, duration: 9000 } : undefined);
    },
    onError: e => notify.error(getApiError(e, t('error'))),
  });

  const by = stats?.by_status ?? {};
  const total = stats?.total ?? 0;
  const live = total - (by.retired ?? 0) - (by.lost ?? 0);
  const rate = live ? Math.round(((by.assigned ?? 0) / live) * 100) : 0;
  const alerts = (stats?.warranty_soon.length ?? 0) + (stats?.departed_holders.length ?? 0) + (by.repair ?? 0);
  const cats = Object.entries(stats?.by_category ?? {}).sort((a, b) => b[1].count - a[1].count).slice(0, 5);
  const catMax = Math.max(1, ...cats.map(([, v]) => v.count));
  const switchView = (v: 'table' | 'grid') => { setView(v); localStorage.setItem('inv-view', v); };

  return (
    <div style={{ padding: '28px 32px 56px', display: 'flex', flexDirection: 'column', gap: 20, maxWidth: 1440, width: '100%' }}>
      {/* header */}
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', justifyContent: 'space-between', gap: 16 }}>
        <div>
          <RV as="h1" variant="up" style={{ margin: 0, fontFamily: DISPLAY, fontWeight: 700, fontSize: 'clamp(30px,3vw,40px)', letterSpacing: '-.045em', lineHeight: 1.05 }}>{t('inv_title')}</RV>
          <RV as="p" variant="up" delay={60} style={{ margin: '8px 0 0', fontSize: 15, color: '#52646d' }}>{t('inv_subtitle')}</RV>
        </div>
        <RV as="div" variant="up" delay={100} style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <input ref={fileRef} type="file" accept=".csv,.xlsx,.xls" hidden onChange={e => { const f = e.target.files?.[0]; if (f) importer.mutate(f); e.target.value = ''; }} />
          <button type="button" className="inv-ghost" onClick={() => fileRef.current?.click()} disabled={importer.isPending}>
            {importer.isPending ? <Spinner size={15} /> : <Upload size={15} />}{t('inv_import')}
          </button>
          <button type="button" className="inv-ghost" onClick={() => (assets.length ? void exportAssetsCsv() : notify.info(t('inv_nothing_export')))}><FileSpreadsheet size={15} />{t('inv_export')}</button>
          <button type="button" className="inv-ghost" onClick={() => { const l = shown.filter(a => a.status !== 'retired' && a.status !== 'lost'); if (!l.length) notify.info(t('inv_nothing_export')); else if (!printLabels(l, company)) notify.error(t('inv_popup_blocked')); }}>
            <Barcode size={15} />{t('inv_labels')}
          </button>
          <button type="button" className="inv-primary" onClick={() => setForm({ open: true, asset: null })}>
            <span className="wedy-shine inv-shine" /><Plus size={16} style={{ position: 'relative' }} /><span style={{ position: 'relative' }}>{t('inv_add')}</span>
          </button>
        </RV>
      </div>

      {/* hero */}
      <RV as="section" variant="up" delay={80} style={{ position: 'relative', overflow: 'hidden', borderRadius: 24, background: '#06141a', color: '#e8eff1', padding: '24px 26px', isolation: 'isolate' }}>
        <div aria-hidden="true" style={{ position: 'absolute', inset: 0, zIndex: -1, pointerEvents: 'none' }}>
          <div className="wedy-drift" style={{ position: 'absolute', left: '-6%', top: '-90%', width: 520, height: 520, borderRadius: '50%', background: 'radial-gradient(closest-side,rgba(14,111,132,.6),transparent)' }} />
          <div className="wedy-drift" style={{ position: 'absolute', right: '-4%', bottom: '-80%', width: 480, height: 480, borderRadius: '50%', background: 'radial-gradient(closest-side,rgba(109,90,214,.3),transparent)', ['--dur' as string]: '26s', ['--delay' as string]: '-8s' } as CSSProperties} />
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 32, alignItems: 'center' }}>
          <div style={{ minWidth: 220 }}>
            <div style={{ fontFamily: MONO, fontSize: 11, letterSpacing: '.14em', color: '#5fe3f0' }}>{t('inv_hero_value')}</div>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, marginTop: 6 }}>
              <CountText text={money(stats?.value ?? 0)} style={{ fontFamily: DISPLAY, fontWeight: 800, fontSize: 42, letterSpacing: '-.05em' }} />
              <span style={{ fontSize: 14, color: '#9fb4bb' }}>MAD</span>
            </div>
            <div style={{ fontSize: 13.5, color: '#9fb4bb', marginTop: 2 }}>{tf(t('inv_hero_items'), { n: live })}</div>
          </div>

          <Donut by={by} live={live} rate={rate} t={t} />

          <div style={{ flex: '1 1 240px', minWidth: 220, display: 'flex', flexDirection: 'column', gap: 9 }}>
            <div style={{ fontFamily: MONO, fontSize: 11, letterSpacing: '.14em', color: '#5fe3f0' }}>{t('inv_hero_by_cat')}</div>
            {!cats.length && <div style={{ fontSize: 13, color: '#8ea5ad' }}>{t('inv_hero_empty')}</div>}
            {cats.map(([k, v]) => {
              const c = categoryOf(k);
              return (
                <button key={k} type="button" onClick={() => setCat(cat === c.key ? '' : c.key)} className="inv-catbar" aria-pressed={cat === c.key}>
                  <c.icon size={14} style={{ color: '#9fe7ef', flexShrink: 0 }} />
                  <span style={{ width: 92, fontSize: 12.5, textAlign: 'start', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{t(c.label)}</span>
                  <span style={{ flex: 1, height: 6, borderRadius: 6, background: 'rgba(255,255,255,.08)', overflow: 'hidden' }}>
                    <span style={{ display: 'block', height: '100%', width: `${(v.count / catMax) * 100}%`, borderRadius: 6, background: 'linear-gradient(90deg,#16b6c8,#2bbd86)', transition: 'width .9s cubic-bezier(.2,.8,.2,1)' }} />
                  </span>
                  <span style={{ fontFamily: MONO, fontSize: 12, width: 24, textAlign: 'end' }}>{v.count}</span>
                </button>
              );
            })}
          </div>

          <div style={{ flex: '1 1 260px', minWidth: 240, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div style={{ fontFamily: MONO, fontSize: 11, letterSpacing: '.14em', color: alerts ? '#f6c26b' : '#5fe3f0' }}>{tf(t('inv_hero_alerts'), { n: alerts })}</div>
            {!alerts && <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: '#9fb4bb' }}><PackageCheck size={16} color="#2bbd86" />{t('inv_hero_no_alert')}</div>}
            {stats?.departed_holders.slice(0, 2).map(d => (
              <Alert key={d.id} icon={<UserRoundX size={14} />} color="#ff9b87" onClick={() => setOpenId(d.id)}>{tf(t('inv_alert_departed'), { name: d.employee, item: d.name })}</Alert>
            ))}
            {stats?.warranty_soon.slice(0, 2).map(w => (
              <Alert key={w.id} icon={<ShieldAlert size={14} />} color="#f6c26b" onClick={() => setOpenId(w.id)}>{tf(t('inv_alert_warranty'), { item: w.name, date: dmy(w.warranty_end) })}</Alert>
            ))}
            {(by.repair ?? 0) > 0 && (
              <Alert icon={<Wrench size={14} />} color="#f6c26b" onClick={() => setStatus('repair')}>{tf(t('inv_alert_repair'), { n: by.repair ?? 0 })}</Alert>
            )}
          </div>
        </div>
      </RV>

      {/* KPIs */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(200px,1fr))', gap: 12 }}>
        <Kpi icon={Boxes} color="#0e6f84" label="inv_kpi_total" value={live} sub={tf(t('inv_kpi_total_sub'), { n: (by.retired ?? 0) + (by.lost ?? 0) })} onClick={() => setStatus('all')} delay={100} />
        <Kpi icon={Users} color="#16b6c8" label="inv_kpi_assigned" value={by.assigned ?? 0} sub={tf(t('inv_kpi_rate'), { n: rate })} onClick={() => setStatus('assigned')} delay={150} />
        <Kpi icon={PackageOpen} color="#16a06b" label="inv_kpi_stock" value={by.available ?? 0} sub={t('inv_kpi_stock_sub')} onClick={() => setStatus('available')} delay={200} />
        <Kpi icon={Wrench} color="#df9326" label="inv_kpi_repair" value={by.repair ?? 0} sub={t('inv_kpi_repair_sub')} onClick={() => setStatus('repair')} delay={250} />
      </div>

      {/* list */}
      <RV as="div" variant="up" delay={80} style={{ borderRadius: 20, background: '#fff', border: '1px solid #e2e8eb', overflow: 'hidden' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10, padding: '14px 16px', borderBottom: '1px solid #eef2f4' }}>
          <SearchInput value={q} onChange={e => setQ(e.target.value)} placeholder={t('inv_search')} style={{ flex: '1 1 260px', maxWidth: 380 }} />
          <select className="inv-select" value={cat} onChange={e => setCat(e.target.value)} aria-label={t('inv_f_category')}>
            <option value="">{t('inv_all_cats')}</option>
            {(usedCats.length ? usedCats : CATEGORIES).map(c => <option key={c.key} value={c.key}>{t(c.label)}</option>)}
          </select>
          {locations.length > 0 && (
            <select className="inv-select" value={loc} onChange={e => setLoc(e.target.value)} aria-label={t('inv_f_location')}>
              <option value="">{t('inv_all_sites')}</option>
              {locations.map(l => <option key={l} value={l}>{l}</option>)}
            </select>
          )}
          <span style={{ marginInlineStart: 'auto' }} />
          <SegmentedTabs ariaLabel={t('inv_view')} iconOnly value={view} onChange={switchView} items={[
            { value: 'table', icon: <List size={15} />, ariaLabel: t('inv_view_table') },
            { value: 'grid', icon: <LayoutGrid size={15} />, ariaLabel: t('inv_view_grid') },
          ]} />
        </div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', padding: '10px 16px', borderBottom: '1px solid #eef2f4' }}>
          {FILTERS.map(f => {
            const n = f === 'all' ? total : by[f] ?? 0;
            if (f !== 'all' && f !== 'assigned' && f !== 'available' && !n) return null;
            const on = status === f;
            return (
              <button key={f} type="button" onClick={() => setStatus(f)} aria-pressed={on} className={`inv-pill${on ? ' is-on' : ''}`}>
                {f !== 'all' && <span style={{ width: 6, height: 6, borderRadius: '50%', background: STATUS[f].dot }} />}
                {t(f === 'all' ? 'inv_all' : STATUS[f].label)}<span className="inv-pill-n">{n}</span>
              </button>
            );
          })}
        </div>

        {isLoading && <div style={{ display: 'flex', justifyContent: 'center', padding: 40 }}><Spinner /></div>}
        {!isLoading && !assets.length && <Empty onAdd={() => setForm({ open: true, asset: null })} onImport={() => fileRef.current?.click()} t={t} />}
        {!isLoading && assets.length > 0 && !shown.length && <div style={{ padding: '36px 20px', textAlign: 'center', fontSize: 14, color: '#52646d' }}>{t('inv_no_match')}</div>}

        {view === 'table' && shown.length > 0 && (
          <div style={{ overflowX: 'auto' }}>
            <div style={{ minWidth: 960 }}>
              <div className="inv-row inv-head">
                <span>{t('inv_col_item')}</span><span>{t('inv_col_code')}</span><span>{t('inv_col_holder')}</span><span>{t('inv_f_location')}</span>
                <span>{t('inv_col_status')}</span><span style={{ textAlign: 'end' }}>{t('inv_col_value')}</span><span />
              </div>
              {shown.map((a, i) => (
                <RV key={a.id} as="div" variant="up" delay={Math.min(i, 12) * 35} className="inv-row inv-line" role="button" tabIndex={0}
                  onClick={() => setOpenId(a.id)} onKeyDown={(e: React.KeyboardEvent) => { if (e.key === 'Enter') setOpenId(a.id); }}>
                  <span style={{ display: 'flex', alignItems: 'center', gap: 12, minWidth: 0 }}>
                    <CategoryTile category={a.category} photo={a.photo_url} />
                    <span style={{ minWidth: 0 }}>
                      <span style={{ display: 'block', fontSize: 14, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.name}</span>
                      <span style={{ display: 'block', fontSize: 12, color: '#5f7079', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{[a.brand, a.model].filter(Boolean).join(' ') || t(categoryOf(a.category).label)}</span>
                    </span>
                  </span>
                  <span style={{ minWidth: 0 }}>
                    <span style={{ display: 'block', fontFamily: MONO, fontSize: 12.5, fontWeight: 600, color: '#0e6f84' }}>{a.asset_tag || '—'}</span>
                    {a.serial_number && <span style={{ display: 'block', fontFamily: MONO, fontSize: 11, color: '#7d8f97', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.serial_number}</span>}
                  </span>
                  <Holder a={a} t={t} />
                  <span style={{ fontSize: 13, color: '#33474f', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.location || '—'}</span>
                  <span><StatusChip status={a.status} t={t} /></span>
                  <span style={{ textAlign: 'end', fontFamily: MONO, fontSize: 12.5 }}>{a.purchase_price != null ? money(a.purchase_price) : '—'}</span>
                  <span style={{ display: 'flex', justifyContent: 'flex-end', color: '#9fb0b7' }}><ArrowRight size={15} className="wy-flip" /></span>
                </RV>
              ))}
            </div>
          </div>
        )}

        {view === 'grid' && shown.length > 0 && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill,minmax(250px,1fr))', gap: 14, padding: 16 }}>
            {shown.map((a, i) => (
              <RV key={a.id} as="button" type="button" variant="up" delay={Math.min(i, 12) * 35} className="inv-card" onClick={() => setOpenId(a.id)}>
                <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 }}>
                  <CategoryTile category={a.category} photo={a.photo_url} size={46} />
                  <StatusChip status={a.status} t={t} />
                </div>
                <div style={{ marginTop: 14, fontSize: 15, fontWeight: 700, color: '#0a1c24', textAlign: 'start', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.name}</div>
                <div style={{ fontSize: 12.5, color: '#5f7079', textAlign: 'start', minHeight: 18 }}>{[a.brand, a.model].filter(Boolean).join(' ')}</div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 12, paddingTop: 12, borderTop: '1px dashed #e2e8eb', gap: 8 }}>
                  <Holder a={a} t={t} compact />
                  <span style={{ fontFamily: MONO, fontSize: 11.5, fontWeight: 600, color: '#0e6f84', flexShrink: 0 }}>{a.asset_tag}</span>
                </div>
              </RV>
            ))}
          </div>
        )}
        {shown.length > 0 && (
          <div style={{ padding: '12px 16px', fontSize: 12.5, color: '#5f7079', borderTop: '1px solid #eef2f4' }}>
            {tf(t('inv_shown'), { n: shown.length, total: assets.length })}
          </div>
        )}
      </RV>

      {form.open && (
        <AssetFormDrawer open onClose={() => setForm({ open: false })} asset={form.asset} locations={locations}
          onSaved={a => { if (!form.asset) setOpenId(a.id); }} />
      )}
      {openId && !form.open && (
        <AssetDetailDrawer id={openId} onClose={() => setOpenId(null)} company={company} locale={LOCALE[lang] ?? 'fr-FR'}
          onEdit={a => setForm({ open: true, asset: a })} />
      )}
    </div>
  );
}

function Holder({ a, t, compact }: { a: Asset; t: (k: TKey) => string; compact?: boolean }) {
  const e = a.employees;
  if (a.status === 'assigned' && e) {
    const left = e.status && e.status !== 'active';
    return (
      <span style={{ display: 'flex', alignItems: 'center', gap: 9, minWidth: 0 }}>
        <span style={{ width: compact ? 26 : 30, height: compact ? 26 : 30, borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', background: avatarGradient(e.full_name), color: '#fff', fontSize: 10.5, fontWeight: 700, flexShrink: 0 }}>{initialsOf(e.full_name)}</span>
        <span style={{ minWidth: 0 }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 13, fontWeight: 600, color: '#0a1c24', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {e.full_name}{left && <CircleAlert size={13} color="#df5740" aria-label={t('inv_left_company')} />}
          </span>
          {!compact && <span style={{ display: 'block', fontSize: 11.5, color: '#5f7079', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{e.department || '—'}</span>}
        </span>
      </span>
    );
  }
  return <span style={{ fontSize: 13, color: '#7d8f97' }}>{t(a.status === 'retired' || a.status === 'lost' ? 'inv_out_of_inventory' : 'inv_in_stock')}</span>;
}

function Donut({ by, live, rate, t }: { by: Partial<Record<AssetStatus, number>>; live: number; rate: number; t: (k: TKey) => string }) {
  const R = 46, C = 2 * Math.PI * R;
  const parts: [AssetStatus, string][] = [['assigned', '#16b6c8'], ['available', '#2bbd86'], ['repair', '#f6a93b']];
  let off = 0;
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
      <svg width="120" height="120" viewBox="0 0 120 120" role="img" aria-label={tf(t('inv_kpi_rate'), { n: rate })}>
        <circle cx="60" cy="60" r={R} fill="none" stroke="rgba(255,255,255,.08)" strokeWidth="12" />
        {live > 0 && parts.map(([k, c]) => {
          const len = ((by[k] ?? 0) / live) * C;
          const el = <circle key={k} cx="60" cy="60" r={R} fill="none" stroke={c} strokeWidth="12" strokeDasharray={`${Math.max(len - 2, 0)} ${C}`} strokeDashoffset={-off} transform="rotate(-90 60 60)" strokeLinecap="round" style={{ transition: 'stroke-dasharray .9s' }} />;
          off += len;
          return el;
        })}
        <text x="60" y="58" textAnchor="middle" fill="#fff" style={{ fontFamily: DISPLAY, fontWeight: 800, fontSize: 24 }}>{rate}%</text>
        <text x="60" y="76" textAnchor="middle" fill="#8ea5ad" style={{ fontSize: 10 }}>{t('inv_donut_used')}</text>
      </svg>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {parts.map(([k, c]) => (
          <span key={k} style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12.5, color: '#cfdde1' }}>
            <span style={{ width: 8, height: 8, borderRadius: 3, background: c }} />{t(STATUS[k].label)}
            <b style={{ fontFamily: MONO, fontWeight: 600, color: '#fff' }}>{by[k] ?? 0}</b>
          </span>
        ))}
      </div>
    </div>
  );
}

function Alert({ icon, color, children, onClick }: { icon: ReactNode; color: string; children: ReactNode; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="inv-alert">
      <span style={{ color, flexShrink: 0, display: 'flex' }}>{icon}</span><span style={{ flex: 1, textAlign: 'start' }}>{children}</span><ArrowRight size={13} className="wy-flip" />
    </button>
  );
}

function Kpi({ icon: Icon, color, label, value, sub, onClick, delay }: { icon: typeof Boxes; color: string; label: TKey; value: number; sub: string; onClick: () => void; delay: number }) {
  const { t } = useLang();
  return (
    <RV as="button" type="button" variant="up" delay={delay} onClick={onClick} className="inv-kpi">
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 11, fontWeight: 700, letterSpacing: '.06em', textTransform: 'uppercase', color: '#5f7079' }}>
        <span style={{ width: 26, height: 26, borderRadius: 8, display: 'flex', alignItems: 'center', justifyContent: 'center', background: `${color}1a`, color }}><Icon size={14} /></span>{t(label)}
      </div>
      <CountText text={String(value)} style={{ display: 'block', marginTop: 10, fontFamily: DISPLAY, fontSize: 32, fontWeight: 800, letterSpacing: '-.04em', color: '#0a1c24', textAlign: 'start' }} />
      <div style={{ marginTop: 2, fontSize: 12, color: '#52646d', textAlign: 'start' }}>{sub}</div>
    </RV>
  );
}

function Empty({ onAdd, onImport, t }: { onAdd: () => void; onImport: () => void; t: (k: TKey) => string }) {
  return (
    <div style={{ padding: '48px 20px', display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center', gap: 10 }}>
      <span style={{ width: 64, height: 64, borderRadius: 20, display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'linear-gradient(135deg,#e4f2f4,#ece9fb)', color: '#0e6f84' }}><Boxes size={30} /></span>
      <div style={{ fontFamily: DISPLAY, fontSize: 20, fontWeight: 700, letterSpacing: '-.02em' }}>{t('inv_empty_title')}</div>
      <div style={{ fontSize: 14, color: '#52646d', maxWidth: 440, lineHeight: 1.55 }}>{t('inv_empty_text')}</div>
      <div style={{ display: 'flex', gap: 8, marginTop: 6 }}>
        <button type="button" className="inv-primary" onClick={onAdd}><Plus size={15} />{t('inv_add')}</button>
        <button type="button" className="inv-ghost" onClick={onImport}><Upload size={15} />{t('inv_import')}</button>
      </div>
    </div>
  );
}
