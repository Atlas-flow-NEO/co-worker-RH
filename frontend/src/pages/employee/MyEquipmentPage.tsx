import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CircleCheck, Clock, MessageSquareWarning, PackageOpen, ShieldCheck } from 'lucide-react';
import { api, getApiError } from '@/services/api';
import type { Asset } from '@/services/api';
import { RV } from '@/components/motion';
import { Button, Modal, Spinner, Textarea } from '@/components/ui';
import { useLang, type TKey } from '@/lib/lang';
import { useNotify } from '@/lib/notify';
import { tf } from '@/lib/format';
import { CategoryTile, CONDITIONS, DISPLAY, MONO, categoryOf, dmy } from '@/pages/app/inventory/inventoryShared';
import './portal.css';

type Report = { id: string; status: string; comment?: string; created_at: string };
type Kind = 'broken' | 'lost' | 'other';
const KINDS: { key: Kind; label: TKey }[] = [
  { key: 'broken', label: 'pm_kind_broken' }, { key: 'lost', label: 'pm_kind_lost' }, { key: 'other', label: 'pm_kind_other' },
];
const getMine = () => api.get<{ data: Asset[]; reports: Report[] }>('/portal/me/assets').then(r => r.data);

export default function MyEquipmentPage() {
  const { t } = useLang();
  const { data, isLoading, error } = useQuery({ queryKey: ['portal-assets'], queryFn: getMine });
  const [report, setReport] = useState<Asset | null>(null);
  const items = data?.data ?? [];
  const reports = data?.reports ?? [];

  return (
    <div style={{ maxWidth: 1180, margin: '0 auto', padding: '26px 24px 56px', display: 'flex', flexDirection: 'column', gap: 18 }}>
      <div>
        <RV as="h1" variant="up" style={{ margin: 0, fontFamily: DISPLAY, fontWeight: 700, fontSize: 'clamp(28px,3vw,38px)', letterSpacing: '-.045em', lineHeight: 1.05 }}>{t('pm_title')}</RV>
        <RV as="p" variant="up" delay={60} style={{ margin: '8px 0 0', fontSize: 15, color: '#52646d' }}>{t('pm_subtitle')}</RV>
      </div>

      {isLoading && <div style={{ display: 'flex', justifyContent: 'center', padding: 30 }}><Spinner /></div>}
      {error && <div style={{ padding: 16, borderRadius: 14, background: '#fbe9e6', color: '#a33a28' }}>{getApiError(error, t('error'))}</div>}
      {!isLoading && !error && !items.length && (
        <RV as="div" variant="up" style={{ padding: '44px 20px', borderRadius: 20, background: '#fff', border: '1px solid #e2e8eb', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10, textAlign: 'center' }}>
          <PackageOpen size={34} color="#9fb0b7" />
          <div style={{ fontFamily: DISPLAY, fontWeight: 700, fontSize: 18 }}>{t('pm_empty_title')}</div>
          <div style={{ fontSize: 14, color: '#52646d', maxWidth: 420 }}>{t('pm_empty_text')}</div>
        </RV>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill,minmax(min(100%,300px),1fr))', gap: 14 }}>
        {items.map((a, i) => (
          <RV key={a.id} as="div" variant="up" delay={i * 50} style={{ padding: 18, borderRadius: 20, background: '#fff', border: '1px solid #e2e8eb', display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <CategoryTile category={a.category} size={48} photo={a.photo_url} />
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 15.5, fontWeight: 700 }}>{a.name}</div>
                <div style={{ fontSize: 12.5, color: '#5f7079' }}>{[a.brand, a.model].filter(Boolean).join(' ') || t(categoryOf(a.category).label)}</div>
              </div>
            </div>
            <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px 12px', fontSize: 12.5 }}>
              <div><dt style={{ color: '#7d8f97' }}>{t('inv_f_tag')}</dt><dd style={{ margin: 0, fontFamily: MONO, fontWeight: 600, color: '#0e6f84' }}>{a.asset_tag || '—'}</dd></div>
              <div><dt style={{ color: '#7d8f97' }}>{t('inv_f_serial')}</dt><dd style={{ margin: 0, fontFamily: MONO, overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.serial_number || '—'}</dd></div>
              <div><dt style={{ color: '#7d8f97' }}>{t('pm_received')}</dt><dd style={{ margin: 0, fontWeight: 600 }}>{dmy(a.assigned_at)}</dd></div>
              <div><dt style={{ color: '#7d8f97' }}>{t('inv_f_condition')}</dt><dd style={{ margin: 0, fontWeight: 600 }}>{a.condition ? t(CONDITIONS.find(c => c.key === a.condition)!.label) : '—'}</dd></div>
            </dl>
            <button type="button" onClick={() => setReport(a)} className="pm-report">
              <MessageSquareWarning size={15} />{t('pm_report')}
            </button>
          </RV>
        ))}
      </div>

      {items.length > 0 && (
        <RV as="div" variant="up" style={{ display: 'flex', gap: 12, alignItems: 'flex-start', padding: '14px 18px', borderRadius: 16, background: '#e4f2f4', color: '#0b5f72', fontSize: 13.5, lineHeight: 1.55 }}>
          <ShieldCheck size={18} style={{ flexShrink: 0, marginTop: 2 }} />{t('pm_rules')}
        </RV>
      )}

      {reports.length > 0 && (
        <RV as="div" variant="up" style={{ borderRadius: 20, background: '#fff', border: '1px solid #e2e8eb', overflow: 'hidden' }}>
          <div style={{ padding: '14px 18px', fontFamily: DISPLAY, fontWeight: 700, fontSize: 16, borderBottom: '1px solid #eef2f4' }}>{t('pm_reports')}</div>
          {reports.map(r => {
            const open = r.status === 'pending';
            return (
              <div key={r.id} style={{ display: 'flex', gap: 12, alignItems: 'center', padding: '12px 18px', borderBottom: '1px solid #f1f4f5' }}>
                <span style={{ color: open ? '#df9326' : '#16a06b', display: 'flex' }}>{open ? <Clock size={16} /> : <CircleCheck size={16} />}</span>
                <span style={{ flex: 1, fontSize: 13.5 }}>{r.comment}</span>
                <span style={{ fontSize: 12, color: '#5f7079', whiteSpace: 'nowrap' }}>{dmy(r.created_at)}</span>
                <span style={{ fontSize: 12, fontWeight: 600, padding: '3px 9px', borderRadius: 99, background: open ? '#fbefda' : '#e1f5ec', color: open ? '#8a5207' : '#0f6f49', whiteSpace: 'nowrap' }}>{t(open ? 'pm_st_open' : 'pm_st_done')}</span>
              </div>
            );
          })}
        </RV>
      )}

      {report && <ReportModal asset={report} onClose={() => setReport(null)} />}
    </div>
  );
}

function ReportModal({ asset, onClose }: { asset: Asset; onClose: () => void }) {
  const { t } = useLang();
  const notify = useNotify();
  const qc = useQueryClient();
  const [kind, setKind] = useState<Kind>('broken');
  const [msg, setMsg] = useState('');
  const send = useMutation({
    mutationFn: () => api.post(`/portal/me/assets/${asset.id}/report`, { kind, message: msg.trim() }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['portal-assets'] }); notify.success(t('pm_sent')); onClose(); },
    onError: e => notify.error(getApiError(e, t('error'))),
  });
  return (
    <Modal open onClose={onClose} width={480} icon={<MessageSquareWarning size={18} />} title={t('pm_report')} subtitle={asset.name}
      footer={<>
        <Button variant="ghost" onClick={onClose}>{t('cancel')}</Button>
        <Button disabled={msg.trim().length < 3} loading={send.isPending} onClick={() => send.mutate()}>{t('pm_send')}</Button>
      </>}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 6 }}>
          {KINDS.map(k => {
            const on = k.key === kind;
            return (
              <button key={k.key} type="button" onClick={() => setKind(k.key)} aria-pressed={on}
                style={{ height: 38, borderRadius: 10, border: `1.5px solid ${on ? '#0e6f84' : '#e2e8eb'}`, background: on ? '#e4f2f4' : '#fff', color: on ? '#0e6f84' : '#52646d', fontFamily: 'inherit', fontSize: 12.5, fontWeight: 600, cursor: 'pointer' }}>
                {t(k.label)}
              </button>
            );
          })}
        </div>
        <Textarea label={t('pm_what')} value={msg} onChange={e => setMsg(e.target.value)} rows={4} placeholder={t('pm_what_ph')} autoFocus />
        <div style={{ fontSize: 12.5, color: '#5f7079' }}>{tf(t('pm_hint'), { tag: asset.asset_tag ?? '' })}</div>
      </div>
    </Modal>
  );
}
