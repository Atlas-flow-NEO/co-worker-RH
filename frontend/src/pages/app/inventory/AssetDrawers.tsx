import { useMemo, useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeftRight, CircleCheck, CircleSlash, FileText, History, PackagePlus, Pencil, Printer, Search, Sparkles, ShieldAlert, Trash2,
  Undo2, UserPlus, Wrench,
} from 'lucide-react';
import {
  assignAsset, createAsset, deleteAsset, getAsset, getApiError, listEmployees, nextAssetTag, openHandoverPdf, returnAsset, setAssetStatus,
  updateAsset,
} from '@/services/api';
import type { Asset, AssetCondition, AssetEvent, AssetInput } from '@/services/api';
import { Button, Checkbox, Drawer, Input, Modal, Select, Spinner, Textarea } from '@/components/ui';
import { useLang, type TKey } from '@/lib/lang';
import { useNotify } from '@/lib/notify';
import { tf } from '@/lib/format';
import { avatarGradient, initialsOf } from '@/lib/visual';
import {
  CATEGORIES, CONDITIONS, CategoryTile, DISPLAY, MONO, StatusChip, barcodeSvg, barcodeValue, categoryOf, dmy, generateSerial, money, printLabels,
} from './inventoryShared';

/** Who can receive equipment: active employees and interns (interns are employees with status "intern"). */
const loadPeople = async () => {
  const [staff, interns] = await Promise.all([
    listEmployees({ status: 'active', limit: 1000 }),
    listEmployees({ status: 'intern', limit: 1000 }).catch(() => ({ data: [] as Awaited<ReturnType<typeof listEmployees>>['data'] })),
  ]);
  const data = [...staff.data, ...interns.data].sort((a, b) => a.full_name.localeCompare(b.full_name));
  return { data };
};

const invalidate = (qc: ReturnType<typeof useQueryClient>) => {
  qc.invalidateQueries({ queryKey: ['assets'] });
  qc.invalidateQueries({ queryKey: ['asset'] });
  qc.invalidateQueries({ queryKey: ['asset-stats'] });
  qc.invalidateQueries({ queryKey: ['employee-files'] });
};

// ── create / edit ─────────────────────────────────────────────────────────────

type Form = Record<keyof AssetInput, string>;
const EMPTY: Partial<Form> = { name: '', category: 'laptop', condition: 'good' };

export function AssetFormDrawer({ open, onClose, asset, locations, onSaved }: {
  open: boolean; onClose: () => void; asset?: Asset | null; locations: string[]; onSaved?: (a: Asset) => void;
}) {
  const { t } = useLang();
  const notify = useNotify();
  const qc = useQueryClient();
  const [f, setF] = useState<Partial<Form>>(() => (asset ? toForm(asset) : EMPTY));
  const [holder, setHolder] = useState('');
  const [err, setErr] = useState('');
  const [tagBusy, setTagBusy] = useState(false);
  const { data: emps } = useQuery({ queryKey: ['employees', 'inventory'], queryFn: loadPeople, enabled: open && !asset });
  const set = (k: keyof Form) => (e: { target: { value: string } }) => setF(s => ({ ...s, [k]: e.target.value }));

  const save = useMutation({
    mutationFn: () => {
      const body: AssetInput = {
        ...Object.fromEntries(Object.entries(f).map(([k, v]) => [k, typeof v === 'string' ? v.trim() || null : v])),
        purchase_price: f.purchase_price ? Number(String(f.purchase_price).replace(',', '.')) : null,
      } as AssetInput;
      return asset ? updateAsset(asset.id, body) : createAsset({ ...body, name: f.name!.trim(), employee_id: holder || null });
    },
    onSuccess: a => {
      invalidate(qc);
      notify.success(t(asset ? 'inv_saved' : 'inv_created'));
      onSaved?.(a);
      onClose();
    },
    onError: e => setErr(getApiError(e, t('error'))),
  });

  const submit = () => {
    if (!f.name?.trim()) { setErr(t('inv_err_name')); return; }
    if (f.purchase_price && Number.isNaN(Number(String(f.purchase_price).replace(',', '.')))) { setErr(t('inv_err_price')); return; }
    setErr('');
    save.mutate();
  };

  return (
    <Drawer
      open={open} onClose={onClose} width={560} icon={asset ? <Pencil size={18} /> : <PackagePlus size={18} />}
      title={t(asset ? 'inv_edit_title' : 'inv_new_title')} subtitle={t('inv_form_sub')}
      onSubmit={e => { e.preventDefault(); submit(); }}
      footer={<>
        <Button type="button" variant="ghost" onClick={onClose}>{t('cancel')}</Button>
        <Button type="submit" loading={save.isPending}>{t(asset ? 'save' : 'inv_add')}</Button>
      </>}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
        <div>
          <Label>{t('inv_f_category')}</Label>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5,1fr)', gap: 8 }}>
            {CATEGORIES.map(c => {
              const Icon = c.icon, on = f.category === c.key;
              return (
                <button key={c.key} type="button" onClick={() => setF(s => ({ ...s, category: c.key }))} aria-pressed={on}
                  style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6, padding: '10px 4px', borderRadius: 12, border: `1.5px solid ${on ? c.color : '#e2e8eb'}`, background: on ? c.bg : '#fff', color: on ? c.color : '#52646d', fontFamily: 'inherit', fontSize: 11.5, fontWeight: 600, cursor: 'pointer', transition: 'all .15s' }}>
                  <Icon size={18} />{t(c.label)}
                </button>
              );
            })}
          </div>
        </div>
        <Input label={`${t('inv_f_name')} *`} value={f.name ?? ''} onChange={set('name')} placeholder={t('inv_f_name_ph')} autoFocus />
        <Grid>
          <Input label={t('inv_f_brand')} value={f.brand ?? ''} onChange={set('brand')} placeholder="HP, Apple, Dell…" />
          <Input label={t('inv_f_model')} value={f.model ?? ''} onChange={set('model')} />
          <WithGenerate onGenerate={() => setF(x => ({ ...x, serial_number: generateSerial() }))}>
            <Input label={t('inv_f_serial')} value={f.serial_number ?? ''} onChange={set('serial_number')} style={{ fontFamily: MONO }} />
          </WithGenerate>
          <WithGenerate busy={tagBusy} onGenerate={async () => {
            setTagBusy(true);
            try { const tag = await nextAssetTag(); setF(x => ({ ...x, asset_tag: tag })); } catch (e) { setErr(getApiError(e, t('error'))); } finally { setTagBusy(false); }
          }}>
            <Input label={t('inv_f_tag')} value={f.asset_tag ?? ''} onChange={set('asset_tag')} placeholder={t('inv_f_tag_ph')} style={{ fontFamily: MONO }} />
          </WithGenerate>
          <Input label={t('inv_f_location')} value={f.location ?? ''} onChange={set('location')} list="inv-locations" placeholder={t('inv_f_location_ph')} />
          <Select label={t('inv_f_condition')} value={f.condition ?? 'good'} onChange={set('condition')}>
            {CONDITIONS.map(c => <option key={c.key} value={c.key}>{t(c.label)}</option>)}
          </Select>
        </Grid>
        <datalist id="inv-locations">{locations.map(l => <option key={l} value={l} />)}</datalist>
        <Section>{t('inv_f_purchase')}</Section>
        <Grid>
          <Input label={t('inv_f_purchase_date')} type="date" value={f.purchase_date ?? ''} onChange={set('purchase_date')} />
          <Input label={t('inv_f_price')} inputMode="decimal" value={f.purchase_price ?? ''} onChange={set('purchase_price')} placeholder="0" />
          <Input label={t('inv_f_supplier')} value={f.supplier ?? ''} onChange={set('supplier')} />
          <Input label={t('inv_f_warranty')} type="date" value={f.warranty_end ?? ''} onChange={set('warranty_end')} />
        </Grid>
        {!asset && (
          <>
            <Section>{t('inv_f_assign_now')}</Section>
            <Select label={t('inv_f_holder')} value={holder} onChange={e => setHolder(e.target.value)} hint={t('inv_f_holder_hint')}>
              <option value="">{t('inv_in_stock')}</option>
              {(emps?.data ?? []).map(e => <option key={e.id} value={e.id}>{e.full_name}{e.status === 'intern' ? ` (${t('inv_intern')})` : ''}{e.department ? ` — ${e.department}` : ''}</option>)}
            </Select>
          </>
        )}
        <Textarea label={t('inv_f_notes')} value={f.notes ?? ''} onChange={set('notes')} rows={3} />
        {err && <div role="alert" style={{ padding: '10px 12px', borderRadius: 10, background: '#fbe9e6', color: '#a33a28', fontSize: 13 }}>{err}</div>}
      </div>
    </Drawer>
  );
}

function toForm(a: Asset): Partial<Form> {
  const out: Record<string, string> = {};
  (['name', 'category', 'serial_number', 'asset_tag', 'brand', 'model', 'location', 'condition', 'purchase_date', 'purchase_price', 'supplier', 'warranty_end', 'notes'] as const)
    .forEach(k => { const v = a[k]; out[k] = v == null ? '' : String(v).slice(0, k.endsWith('date') || k === 'warranty_end' ? 10 : undefined); });
  return out as Partial<Form>;
}

function WithGenerate({ children, onGenerate, busy }: { children: ReactNode; onGenerate: () => void; busy?: boolean }) {
  const { t } = useLang();
  return (
    <div style={{ position: 'relative' }}>
      {children}
      <button type="button" onClick={onGenerate} disabled={busy} title={t('inv_generate')}
        style={{ position: 'absolute', insetInlineEnd: 6, top: 30, height: 30, display: 'inline-flex', alignItems: 'center', gap: 5, padding: '0 9px', borderRadius: 8, border: 'none', background: '#e4f2f4', color: '#0b5f72', fontFamily: 'inherit', fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
        {busy ? <Spinner size={12} /> : <Sparkles size={13} />}{t('inv_generate')}
      </button>
    </div>
  );
}

const Label = ({ children }: { children: ReactNode }) => <div style={{ fontSize: 12.5, fontWeight: 600, color: '#33474f', marginBottom: 8 }}>{children}</div>;
const Grid = ({ children }: { children: ReactNode }) => <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(200px,1fr))', gap: 14 }}>{children}</div>;
const Section = ({ children }: { children: ReactNode }) => (
  <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 11, fontWeight: 700, letterSpacing: '.08em', textTransform: 'uppercase', color: '#5f7079', marginTop: 4 }}>
    {children}<span style={{ flex: 1, height: 1, background: '#eef2f4' }} />
  </div>
);

// ── assign / return ──────────────────────────────────────────────────────────

export function AssignModal({ asset, onClose }: { asset: Asset; onClose: () => void }) {
  const { t } = useLang();
  const notify = useNotify();
  const qc = useQueryClient();
  const [q, setQ] = useState('');
  const [emp, setEmp] = useState('');
  const [cond, setCond] = useState<AssetCondition>(asset.condition ?? 'good');
  const [note, setNote] = useState('');
  const [file, setFile] = useState(true);
  const { data, isLoading } = useQuery({ queryKey: ['employees', 'inventory'], queryFn: loadPeople });
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (data?.data ?? []).filter(e => e.id !== asset.employee_id && (!s || `${e.full_name} ${e.department ?? ''} ${e.position ?? ''}`.toLowerCase().includes(s)));
  }, [data, q, asset.employee_id]);
  const transfer = !!asset.employee_id;

  const go = useMutation({
    mutationFn: () => assignAsset(asset.id, { employee_id: emp, condition: cond, note: note.trim() || undefined, file_to_employee: file }),
    onSuccess: r => {
      invalidate(qc);
      notify.success(tf(t('inv_assigned_toast'), { name: r.employees?.full_name ?? '' }), r.filed ? { description: t('inv_filed') } : undefined);
      if (r.event_id) void openHandoverPdf(asset.id, r.event_id);
      onClose();
    },
    onError: e => notify.error(getApiError(e, t('error'))),
  });

  return (
    <Modal open onClose={onClose} width={520} icon={transfer ? <ArrowLeftRight size={18} /> : <UserPlus size={18} />}
      title={t(transfer ? 'inv_transfer_title' : 'inv_assign_title')} subtitle={asset.name}
      footer={<>
        <Button variant="ghost" onClick={onClose}>{t('cancel')}</Button>
        <Button disabled={!emp} loading={go.isPending} onClick={() => go.mutate()} icon={<FileText size={15} />}>{t('inv_assign_go')}</Button>
      </>}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div style={{ position: 'relative' }}>
          <Search size={15} style={{ position: 'absolute', insetInlineStart: 12, top: 12, color: '#7d8f97' }} />
          <input value={q} onChange={e => setQ(e.target.value)} placeholder={t('inv_search_emp')} autoFocus
            style={{ width: '100%', height: 40, padding: '0 12px 0 34px', paddingInlineStart: 34, borderRadius: 11, border: '1px solid #d6dfe3', fontFamily: 'inherit', fontSize: 14, outline: 'none' }} />
        </div>
        <div style={{ maxHeight: 230, overflowY: 'auto', border: '1px solid #eef2f4', borderRadius: 12 }}>
          {isLoading && <div style={{ padding: 20, display: 'flex', justifyContent: 'center' }}><Spinner /></div>}
          {!isLoading && !list.length && <div style={{ padding: 18, fontSize: 13, color: '#52646d', textAlign: 'center' }}>{t('inv_no_emp')}</div>}
          {list.map(e => {
            const on = e.id === emp;
            return (
              <button key={e.id} type="button" onClick={() => setEmp(e.id)} aria-pressed={on}
                style={{ display: 'flex', alignItems: 'center', gap: 10, width: '100%', padding: '9px 12px', border: 'none', borderBottom: '1px solid #f1f4f5', background: on ? '#e4f2f4' : '#fff', fontFamily: 'inherit', textAlign: 'start', cursor: 'pointer' }}>
                <span style={{ width: 30, height: 30, borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', background: avatarGradient(e.full_name), color: '#fff', fontSize: 11, fontWeight: 700, flexShrink: 0 }}>{initialsOf(e.full_name)}</span>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13.5, fontWeight: 600, color: '#0a1c24' }}>{e.full_name}
                    {e.status === 'intern' && <span style={{ fontSize: 10.5, fontWeight: 700, padding: '1px 7px', borderRadius: 99, background: '#ece9fb', color: '#5444b8' }}>{t('inv_intern')}</span>}
                  </span>
                  <span style={{ display: 'block', fontSize: 12, color: '#5f7079' }}>{[e.position, e.department].filter(Boolean).join(' · ') || '—'}</span>
                </span>
                {on && <CircleCheck size={17} color="#0e6f84" />}
              </button>
            );
          })}
        </div>
        <ConditionPicker value={cond} onChange={setCond} />
        <Textarea label={t('inv_note')} value={note} onChange={e => setNote(e.target.value)} rows={2} placeholder={t('inv_note_ph')} />
        <Check checked={file} onChange={setFile} label={t('inv_file_to_emp')} />
      </div>
    </Modal>
  );
}

export function ReturnModal({ asset, onClose }: { asset: Asset; onClose: () => void }) {
  const { t } = useLang();
  const notify = useNotify();
  const qc = useQueryClient();
  const [cond, setCond] = useState<AssetCondition>(asset.condition ?? 'good');
  const [note, setNote] = useState('');
  const [repair, setRepair] = useState(false);
  const [file, setFile] = useState(true);
  const go = useMutation({
    mutationFn: () => returnAsset(asset.id, { condition: cond, note: note.trim() || undefined, next_status: repair ? 'repair' : 'available', file_to_employee: file }),
    onSuccess: r => {
      invalidate(qc);
      notify.success(t(r.status === 'repair' ? 'inv_returned_repair' : 'inv_returned_toast'), r.filed ? { description: t('inv_filed') } : undefined);
      if (r.event_id) void openHandoverPdf(asset.id, r.event_id);
      onClose();
    },
    onError: e => notify.error(getApiError(e, t('error'))),
  });
  return (
    <Modal open onClose={onClose} width={480} icon={<Undo2 size={18} />} title={t('inv_return_title')}
      subtitle={tf(t('inv_return_sub'), { name: asset.employees?.full_name ?? '' })}
      footer={<>
        <Button variant="ghost" onClick={onClose}>{t('cancel')}</Button>
        <Button loading={go.isPending} onClick={() => go.mutate()} icon={<FileText size={15} />}>{t('inv_return_go')}</Button>
      </>}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <ConditionPicker value={cond} onChange={c => { setCond(c); if (c === 'damaged') setRepair(true); }} />
        <Textarea label={t('inv_note')} value={note} onChange={e => setNote(e.target.value)} rows={2} placeholder={t('inv_return_note_ph')} />
        <Check checked={repair} onChange={setRepair} label={t('inv_send_repair')} />
        <Check checked={file} onChange={setFile} label={t('inv_file_to_emp')} />
      </div>
    </Modal>
  );
}

function Check({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 13.5, color: '#33474f', cursor: 'pointer' }} onClick={e => { if (!(e.target as HTMLElement).closest('button')) onChange(!checked); }}>
      <Checkbox checked={checked} onChange={onChange} label={label} />{label}
    </div>
  );
}

function ConditionPicker({ value, onChange }: { value: AssetCondition; onChange: (c: AssetCondition) => void }) {
  const { t } = useLang();
  const color: Record<AssetCondition, string> = { new: '#16a06b', good: '#0e6f84', fair: '#b06b0c', damaged: '#a33a28' };
  return (
    <div>
      <Label>{t('inv_f_condition')}</Label>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 6 }}>
        {CONDITIONS.map(c => {
          const on = c.key === value;
          return (
            <button key={c.key} type="button" onClick={() => onChange(c.key)} aria-pressed={on}
              style={{ height: 36, borderRadius: 10, border: `1.5px solid ${on ? color[c.key] : '#e2e8eb'}`, background: on ? `${color[c.key]}14` : '#fff', color: on ? color[c.key] : '#52646d', fontFamily: 'inherit', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}>
              {t(c.label)}
            </button>
          );
        })}
      </div>
    </div>
  );
}

// ── detail ────────────────────────────────────────────────────────────────────

const EVENT: Record<AssetEvent['kind'], { label: TKey; color: string; icon: typeof History }> = {
  created: { label: 'inv_ev_created', color: '#0e6f84', icon: PackagePlus },
  assigned: { label: 'inv_ev_assigned', color: '#16b6c8', icon: UserPlus },
  returned: { label: 'inv_ev_returned', color: '#16a06b', icon: Undo2 },
  repair: { label: 'inv_ev_repair', color: '#df9326', icon: Wrench },
  repaired: { label: 'inv_ev_repaired', color: '#16a06b', icon: CircleCheck },
  available: { label: 'inv_ev_available', color: '#16a06b', icon: CircleCheck },
  retired: { label: 'inv_ev_retired', color: '#7d8f97', icon: CircleSlash },
  lost: { label: 'inv_ev_lost', color: '#df5740', icon: ShieldAlert },
  updated: { label: 'inv_ev_updated', color: '#7d8f97', icon: Pencil },
  issue: { label: 'inv_ev_issue', color: '#df5740', icon: ShieldAlert },
};

export function AssetDetailDrawer({ id, onClose, onEdit, company, locale }: {
  id: string; onClose: () => void; onEdit: (a: Asset) => void; company: string; locale: string;
}) {
  const { t } = useLang();
  const notify = useNotify();
  const qc = useQueryClient();
  const [modal, setModal] = useState<'assign' | 'return' | null>(null);
  const [openedAt] = useState(() => Date.now());
  const { data: a, isLoading, error } = useQuery({ queryKey: ['asset', id], queryFn: () => getAsset(id) });
  const status = useMutation({
    mutationFn: (s: 'available' | 'repair' | 'retired' | 'lost') => setAssetStatus(id, { status: s }),
    onSuccess: () => { invalidate(qc); notify.success(t('inv_status_saved')); },
    onError: e => notify.error(getApiError(e, t('error'))),
  });
  const remove = useMutation({
    mutationFn: () => deleteAsset(id),
    onSuccess: () => { invalidate(qc); notify.success(t('inv_deleted')); onClose(); },
    onError: e => notify.error(getApiError(e, t('error'))),
  });

  const cat = categoryOf(a?.category);
  const warrantyLeft = a?.warranty_end ? Math.ceil((new Date(a.warranty_end).getTime() - openedAt) / 864e5) : null;
  const held = a?.status === 'assigned' && a.employees;
  const gone = a?.status === 'retired' || a?.status === 'lost';

  return (
    <>
      <Drawer open onClose={onClose} width={580} title={a?.name ?? t('loading')} subtitle={a ? [a.asset_tag, t(cat.label)].filter(Boolean).join(' · ') : undefined}
        icon={<cat.icon size={18} />}
        footer={a && <>
          {!held && <Button variant="dangerOutline" size="sm" icon={<Trash2 size={14} />} loading={remove.isPending}
            onClick={() => { if (window.confirm(tf(t('inv_confirm_delete'), { name: a.name }))) remove.mutate(); }}>{t('delete')}</Button>}
          <span style={{ flex: 1 }} />
          <Button variant="secondary" size="sm" icon={<Pencil size={14} />} onClick={() => onEdit(a)}>{t('edit')}</Button>
        </>}
      >
        {isLoading && <div style={{ display: 'flex', justifyContent: 'center', padding: 40 }}><Spinner /></div>}
        {error && <div style={{ color: '#a33a28' }}>{getApiError(error, t('error'))}</div>}
        {a && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
            {/* holder card */}
            <div style={{ position: 'relative', overflow: 'hidden', borderRadius: 18, padding: 18, background: held ? 'linear-gradient(135deg,#06141a,#0b2a33)' : '#f6f9fa', color: held ? '#e8eff1' : '#0a1c24', border: held ? 'none' : '1px solid #e2e8eb' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                {held ? (
                  <span style={{ width: 44, height: 44, borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', background: avatarGradient(a.employees!.full_name), color: '#fff', fontWeight: 700, fontSize: 14, boxShadow: '0 0 0 3px rgba(255,255,255,.12)' }}>{initialsOf(a.employees!.full_name)}</span>
                ) : <CategoryTile category={a.category} size={44} photo={a.photo_url} />}
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontFamily: MONO, fontSize: 10.5, letterSpacing: '.12em', textTransform: 'uppercase', color: held ? '#5fe3f0' : '#5f7079' }}>{t(held ? 'inv_held_by' : 'inv_where')}</div>
                  <div style={{ fontFamily: DISPLAY, fontWeight: 700, fontSize: 18, letterSpacing: '-.02em', marginTop: 2 }}>{held ? a.employees!.full_name : t(gone ? 'inv_out_of_inventory' : 'inv_in_stock')}</div>
                  <div style={{ fontSize: 12.5, color: held ? '#9fb4bb' : '#52646d', marginTop: 1 }}>
                    {held ? `${[a.employees!.position, a.employees!.department].filter(Boolean).join(' · ')}${a.assigned_at ? ` · ${tf(t('inv_since'), { date: dmy(a.assigned_at) })}` : ''}` : a.location || '—'}
                  </div>
                </div>
                <StatusChip status={a.status} t={t} />
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 16 }}>
                {held ? <>
                  <ActionBtn dark onClick={() => setModal('return')} icon={<Undo2 size={14} />}>{t('inv_act_return')}</ActionBtn>
                  <ActionBtn dark onClick={() => setModal('assign')} icon={<ArrowLeftRight size={14} />}>{t('inv_act_transfer')}</ActionBtn>
                  <ActionBtn dark onClick={() => void openHandoverPdf(a.id)} icon={<FileText size={14} />}>{t('inv_act_form')}</ActionBtn>
                </> : gone ? (
                  <ActionBtn onClick={() => status.mutate('available')} icon={<CircleCheck size={14} />}>{t('inv_act_restore')}</ActionBtn>
                ) : <>
                  {a.status !== 'repair' && <ActionBtn primary onClick={() => setModal('assign')} icon={<UserPlus size={14} />}>{t('inv_act_assign')}</ActionBtn>}
                  {a.status === 'repair'
                    ? <ActionBtn primary onClick={() => status.mutate('available')} icon={<CircleCheck size={14} />}>{t('inv_act_repaired')}</ActionBtn>
                    : <ActionBtn onClick={() => status.mutate('repair')} icon={<Wrench size={14} />}>{t('inv_act_repair')}</ActionBtn>}
                  <ActionBtn onClick={() => { if (window.confirm(t('inv_confirm_retire'))) status.mutate('retired'); }} icon={<CircleSlash size={14} />}>{t('inv_act_retire')}</ActionBtn>
                  <ActionBtn onClick={() => { if (window.confirm(t('inv_confirm_lost'))) status.mutate('lost'); }} icon={<ShieldAlert size={14} />}>{t('inv_act_lost')}</ActionBtn>
                </>}
              </div>
            </div>

            {warrantyLeft !== null && warrantyLeft <= 30 && !gone && (
              <div style={{ display: 'flex', gap: 10, alignItems: 'center', padding: '10px 14px', borderRadius: 12, background: warrantyLeft < 0 ? '#f1f4f5' : '#fbefda', color: warrantyLeft < 0 ? '#52646d' : '#8a5207', fontSize: 13 }}>
                <ShieldAlert size={16} />{warrantyLeft < 0 ? tf(t('inv_warranty_over'), { date: dmy(a.warranty_end) }) : tf(t('inv_warranty_left'), { n: warrantyLeft })}
              </div>
            )}

            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 16, padding: '14px 16px', borderRadius: 16, border: '1px solid #e2e8eb', background: '#fff', flexWrap: 'wrap' }}>
                <span style={{ flex: '1 1 220px', display: 'flex', justifyContent: 'center' }} dangerouslySetInnerHTML={{ __html: barcodeSvg(barcodeValue(a), { height: 52, module: 1.6 }) }} />
                <button type="button" className="inv-ghost" style={{ height: 38 }} onClick={() => printLabels([a], company) || notify.error(t('inv_popup_blocked'))}>
                  <Printer size={15} />{t('inv_print_label')}
                </button>
              </div>
              <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px 16px' }}>
                <Info k={t('inv_f_brand')} v={[a.brand, a.model].filter(Boolean).join(' ')} />
                <Info k={t('inv_f_serial')} v={a.serial_number} mono />
                <Info k={t('inv_f_location')} v={a.location} />
                <Info k={t('inv_f_condition')} v={a.condition ? t(CONDITIONS.find(c => c.key === a.condition)!.label) : null} />
                <Info k={t('inv_f_purchase_date')} v={a.purchase_date ? dmy(a.purchase_date) : null} />
                <Info k={t('inv_f_price')} v={a.purchase_price != null ? `${money(a.purchase_price)} MAD` : null} />
                <Info k={t('inv_f_supplier')} v={a.supplier} />
                <Info k={t('inv_f_warranty')} v={a.warranty_end ? dmy(a.warranty_end) : null} />
              </dl>
            </div>
            {a.notes && <div style={{ fontSize: 13.5, lineHeight: 1.55, color: '#33474f', padding: '12px 14px', borderRadius: 12, background: '#f8fafb', whiteSpace: 'pre-wrap' }}>{a.notes}</div>}

            <div>
              <Section><History size={13} />{t('inv_history')}</Section>
              <ol style={{ listStyle: 'none', margin: '14px 0 0', padding: 0, position: 'relative' }}>
                {!a.events.length && <li style={{ fontSize: 13, color: '#52646d' }}>{t('inv_no_history')}</li>}
                {a.events.map((ev, i) => {
                  const m = EVENT[ev.kind] ?? EVENT.updated;
                  const Icon = m.icon;
                  const pdf = ev.kind === 'assigned' || ev.kind === 'returned';
                  return (
                    <li key={ev.id ?? i} style={{ position: 'relative', display: 'flex', gap: 12, paddingBottom: 16 }}>
                      {i < a.events.length - 1 && <span style={{ position: 'absolute', insetInlineStart: 13, top: 28, bottom: 0, width: 2, background: '#eef2f4' }} />}
                      <span style={{ width: 28, height: 28, borderRadius: '50%', flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', background: `${m.color}1a`, color: m.color }}><Icon size={14} /></span>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 13.5, fontWeight: 600 }}>
                          {t(m.label)}{ev.employees?.full_name && <span style={{ color: '#0e6f84' }}> · {ev.employees.full_name}</span>}
                        </div>
                        <div style={{ fontSize: 12, color: '#5f7079', marginTop: 1 }}>
                          {[ev.created_at && new Date(ev.created_at).toLocaleString(locale, { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }), ev.actor_name].filter(Boolean).join(' · ')}
                          {ev.condition && ev.kind !== 'updated' && ` · ${t(CONDITIONS.find(c => c.key === ev.condition)?.label ?? 'inv_cond_good')}`}
                        </div>
                        {ev.note && <div style={{ fontSize: 12.5, color: '#33474f', marginTop: 4 }}>{ev.kind === 'updated' ? `${t('inv_changed')} : ${ev.note}` : ev.note}</div>}
                        {pdf && ev.id && <button type="button" onClick={() => void openHandoverPdf(a.id, ev.id)} style={{ marginTop: 6, display: 'inline-flex', alignItems: 'center', gap: 5, padding: 0, border: 'none', background: 'none', color: '#0e6f84', fontFamily: 'inherit', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}><FileText size={13} />{t('inv_view_form')}</button>}
                      </div>
                    </li>
                  );
                })}
              </ol>
            </div>
          </div>
        )}
      </Drawer>
      {a && modal === 'assign' && <AssignModal asset={a} onClose={() => setModal(null)} />}
      {a && modal === 'return' && <ReturnModal asset={a} onClose={() => setModal(null)} />}
    </>
  );
}

function Info({ k, v, mono }: { k: string; v?: string | null; mono?: boolean }) {
  return (
    <div style={{ minWidth: 0 }}>
      <dt style={{ fontSize: 11, fontWeight: 700, letterSpacing: '.06em', textTransform: 'uppercase', color: '#7d8f97' }}>{k}</dt>
      <dd style={{ margin: '3px 0 0', fontSize: 13.5, fontWeight: 600, color: v ? '#0a1c24' : '#9fb0b7', fontFamily: mono && v ? MONO : undefined, overflow: 'hidden', textOverflow: 'ellipsis' }}>{v || '—'}</dd>
    </div>
  );
}

function ActionBtn({ children, icon, onClick, primary, dark }: { children: ReactNode; icon: ReactNode; onClick: () => void; primary?: boolean; dark?: boolean }) {
  return (
    <button type="button" onClick={onClick} className="inv-act"
      style={{
        display: 'inline-flex', alignItems: 'center', gap: 6, height: 34, padding: '0 12px', borderRadius: 10, fontFamily: 'inherit', fontSize: 12.5, fontWeight: 600, cursor: 'pointer',
        border: primary ? 'none' : dark ? '1px solid rgba(255,255,255,.16)' : '1px solid #d6dfe3',
        background: primary ? 'linear-gradient(135deg,#0e6f84,#16b6c8)' : dark ? 'rgba(255,255,255,.06)' : '#fff',
        color: primary || dark ? '#fff' : '#0a1c24',
      }}>
      {icon}{children}
    </button>
  );
}
