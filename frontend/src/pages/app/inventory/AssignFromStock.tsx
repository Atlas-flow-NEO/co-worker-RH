import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CircleCheck, FileText, PackagePlus, Search } from 'lucide-react';
import { assignAsset, getApiError, listAssets, openHandoverPdf } from '@/services/api';
import { Button, Modal, Spinner } from '@/components/ui';
import { useLang } from '@/lib/lang';
import { useNotify } from '@/lib/notify';
import { tf } from '@/lib/format';
import { CategoryTile, MONO, categoryOf } from './inventoryShared';

/** Pick an in-stock item and hand it to a given employee (used from the employee file and onboarding). */
export function AssignFromStockModal({ employeeId, employeeName, onClose }: { employeeId: string; employeeName: string; onClose: () => void }) {
  const { t } = useLang();
  const notify = useNotify();
  const qc = useQueryClient();
  const [q, setQ] = useState('');
  const [pick, setPick] = useState('');
  const { data, isLoading } = useQuery({ queryKey: ['assets', 'stock'], queryFn: () => listAssets({ status: 'available' }) });
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (data?.data ?? []).filter(a => !s || [a.name, a.asset_tag, a.brand, a.model, a.serial_number].some(v => v?.toLowerCase().includes(s)));
  }, [data, q]);
  const go = useMutation({
    mutationFn: () => assignAsset(pick, { employee_id: employeeId, file_to_employee: true }),
    onSuccess: r => {
      qc.invalidateQueries({ queryKey: ['assets'] });
      qc.invalidateQueries({ queryKey: ['asset-stats'] });
      qc.invalidateQueries({ queryKey: ['employee-files'] });
      notify.success(tf(t('inv_assigned_toast'), { name: employeeName }), r.filed ? { description: t('inv_filed') } : undefined);
      if (r.event_id) void openHandoverPdf(pick, r.event_id);
      onClose();
    },
    onError: e => notify.error(getApiError(e, t('error'))),
  });
  return (
    <Modal open onClose={onClose} width={520} icon={<PackagePlus size={18} />} title={t('inv_emp_assign')} subtitle={employeeName}
      footer={<>
        <Button variant="ghost" onClick={onClose}>{t('cancel')}</Button>
        <Button disabled={!pick} loading={go.isPending} onClick={() => go.mutate()} icon={<FileText size={15} />}>{t('inv_assign_go')}</Button>
      </>}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ position: 'relative' }}>
          <Search size={15} style={{ position: 'absolute', insetInlineStart: 12, top: 12, color: '#7d8f97' }} />
          <input value={q} onChange={e => setQ(e.target.value)} placeholder={t('inv_search')} autoFocus
            style={{ width: '100%', height: 40, paddingInlineStart: 34, paddingInlineEnd: 12, borderRadius: 11, border: '1px solid #d6dfe3', fontFamily: 'inherit', fontSize: 14, outline: 'none' }} />
        </div>
        <div style={{ maxHeight: 300, overflowY: 'auto', border: '1px solid #eef2f4', borderRadius: 12 }}>
          {isLoading && <div style={{ padding: 20, display: 'flex', justifyContent: 'center' }}><Spinner /></div>}
          {!isLoading && !list.length && <div style={{ padding: 18, fontSize: 13, color: '#52646d', textAlign: 'center' }}>{t('inv_stock_empty')}</div>}
          {list.map(a => {
            const on = a.id === pick;
            return (
              <button key={a.id} type="button" onClick={() => setPick(a.id)} aria-pressed={on}
                style={{ display: 'flex', alignItems: 'center', gap: 10, width: '100%', padding: '9px 12px', border: 'none', borderBottom: '1px solid #f1f4f5', background: on ? '#e4f2f4' : '#fff', fontFamily: 'inherit', textAlign: 'start', cursor: 'pointer' }}>
                <CategoryTile category={a.category} size={32} photo={a.photo_url} />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: 13.5, fontWeight: 600, color: '#0a1c24' }}>{a.name}</span>
                  <span style={{ display: 'block', fontSize: 12, color: '#5f7079' }}><span style={{ fontFamily: MONO }}>{a.asset_tag}</span> · {[a.brand, a.model].filter(Boolean).join(' ') || t(categoryOf(a.category).label)}</span>
                </span>
                {on && <CircleCheck size={17} color="#0e6f84" />}
              </button>
            );
          })}
        </div>
      </div>
    </Modal>
  );
}

/** Onboarding hero button: shows what the new hire already received and opens the stock picker. */
export function OnboardingEquipmentButton({ employeeId, employeeName }: { employeeId: string; employeeName: string }) {
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  const { data } = useQuery({ queryKey: ['assets', 'employee', employeeId], queryFn: () => listAssets({ employee_id: employeeId }) });
  const n = (data?.data ?? []).filter(a => a.status === 'assigned').length;
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}
        style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 7, height: 36, padding: '0 14px', borderRadius: 11, border: '1px solid rgba(255,255,255,.16)', background: 'rgba(255,255,255,.06)', color: '#e8eff1', fontFamily: 'inherit', fontSize: 13, fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap' }}>
        <PackagePlus size={15} style={{ color: n ? '#4fd3a0' : '#f6c26b' }} />{n ? tf(t('inv_onb_has'), { n }) : t('inv_onb_prepare')}
      </button>
      {open && <AssignFromStockModal employeeId={employeeId} employeeName={employeeName} onClose={() => setOpen(false)} />}
    </>
  );
}
