import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowRight, FileText, PackageOpen, Plus, Undo2 } from 'lucide-react';
import { listAssets, openHandoverPdf } from '@/services/api';
import type { Asset } from '@/services/api';
import { RV } from '@/components/motion';
import { Spinner } from '@/components/ui';
import { useLang } from '@/lib/lang';
import { tf } from '@/lib/format';
import { AssignFromStockModal } from './AssignFromStock';
import { ReturnModal } from './AssetDrawers';
import './InventoryPage.css';
import { CategoryTile, DISPLAY, MONO, StatusChip, categoryOf, dmy, money } from './inventoryShared';

/** "Matériel" tab of the employee file: what the person holds, hand-over forms, take back, assign from stock. */
export function EmployeeEquipment({ employeeId, employeeName, active }: { employeeId: string; employeeName: string; active: boolean }) {
  const { t } = useLang();
  const [ret, setRet] = useState<Asset | null>(null);
  const [assign, setAssign] = useState(false);
  const { data, isLoading } = useQuery({ queryKey: ['assets', 'employee', employeeId], queryFn: () => listAssets({ employee_id: employeeId }) });
  const items = (data?.data ?? []).filter(a => a.status === 'assigned');
  const value = items.reduce((s, a) => s + (a.purchase_price ?? 0), 0);

  return (
    <RV as="div" variant="up" style={{ borderRadius: 20, background: '#fff', border: '1px solid #e2e8eb', overflow: 'hidden' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '16px 20px', flexWrap: 'wrap', borderBottom: '1px solid #eef2f4' }}>
        <div style={{ flex: 1, minWidth: 200 }}>
          <div style={{ fontFamily: DISPLAY, fontWeight: 700, fontSize: 16 }}>{t('inv_emp_title')}</div>
          <div style={{ fontSize: 13, color: '#52646d' }}>
            {items.length ? tf(t('inv_emp_count'), { n: items.length, value: money(value) }) : t('inv_emp_none_short')}
          </div>
        </div>
        {!active && items.length > 0 && (
          <span style={{ padding: '6px 10px', borderRadius: 10, background: '#fbe9e6', color: '#a33a28', fontSize: 12.5, fontWeight: 600 }}>{t('inv_emp_departed')}</span>
        )}
        {active && (
          <button type="button" className="inv-ghost" style={{ height: 36 }} onClick={() => setAssign(true)}><Plus size={14} />{t('inv_emp_assign')}</button>
        )}
      </div>
      {isLoading && <div style={{ padding: 28, display: 'flex', justifyContent: 'center' }}><Spinner /></div>}
      {!isLoading && !items.length && (
        <div style={{ padding: '30px 20px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, textAlign: 'center', color: '#52646d', fontSize: 13.5 }}>
          <PackageOpen size={28} color="#9fb0b7" />{tf(t('inv_emp_none'), { name: employeeName })}
        </div>
      )}
      {items.map(a => (
        <div key={a.id} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '12px 20px', borderBottom: '1px solid #f1f4f5', flexWrap: 'wrap' }}>
          <CategoryTile category={a.category} photo={a.photo_url} />
          <div style={{ flex: '1 1 200px', minWidth: 0 }}>
            <div style={{ fontSize: 14, fontWeight: 600 }}>{a.name}</div>
            <div style={{ fontSize: 12, color: '#5f7079' }}>
              <span style={{ fontFamily: MONO, color: '#0e6f84', fontWeight: 600 }}>{a.asset_tag}</span>
              {' · '}{[a.brand, a.model].filter(Boolean).join(' ') || t(categoryOf(a.category).label)}
              {a.assigned_at && ` · ${tf(t('inv_since'), { date: dmy(a.assigned_at) })}`}
            </div>
          </div>
          <StatusChip status={a.status} t={t} />
          <button type="button" className="inv-ghost" style={{ height: 34, fontSize: 12.5 }} onClick={() => void openHandoverPdf(a.id)}><FileText size={14} />{t('inv_act_form')}</button>
          <button type="button" className="inv-ghost" style={{ height: 34, fontSize: 12.5 }} onClick={() => setRet(a)}><Undo2 size={14} />{t('inv_act_return')}</button>
        </div>
      ))}
      <Link to="/app/inventory" style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: 6, padding: '12px 20px', fontSize: 13, fontWeight: 600, color: '#0e6f84', textDecoration: 'none' }}>
        {t('inv_emp_open')}<ArrowRight size={14} className="wy-flip" />
      </Link>
      {ret && <ReturnModal asset={ret} onClose={() => setRet(null)} />}
      {assign && <AssignFromStockModal employeeId={employeeId} employeeName={employeeName} onClose={() => setAssign(false)} />}
    </RV>
  );
}
