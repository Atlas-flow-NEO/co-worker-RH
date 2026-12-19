import { FlaskConical } from 'lucide-react';
import { useDemo } from '@/lib/demo';
import { useLang } from '@/lib/lang';
import { tf } from '@/lib/format';

/** Thin strip at the top of every screen of the demo instance. Renders nothing elsewhere. */
export function DemoBanner() {
  const demo = useDemo();
  const { t } = useLang();
  if (!demo.demo) return null;
  return (
    <div role="note" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8, padding: '7px 14px', background: 'linear-gradient(90deg,#0e6f84,#16b6c8)', color: '#ffffff', fontSize: 12.5, fontWeight: 600, textAlign: 'center', flexWrap: 'wrap' }}>
      <FlaskConical size={14} />
      <span>{tf(t('demo_banner'), { hour: String(demo.reset_hour ?? 3).padStart(2, '0') })}</span>
    </div>
  );
}
