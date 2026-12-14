// /reset-password — landing page of invitation and password-reset links. Two kinds of links:
//   - sent by Supabase Auth:  #access_token=…&type=invite|recovery
//   - built by Atam (no Supabase redirect needed):  ?token_hash=…&type=invite|recovery
// The person chooses a password here, then signs in normally. Same card and styles as the login screen.
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight, CircleAlert, KeyRound, Lock } from 'lucide-react';
import '@/styles/login.css';
import { useLang } from '@/lib/lang';
import { useNotify } from '@/lib/notify';
import { getApiError, setPasswordFromLink } from '@/services/api';
import { BrandPanel } from '@/components/login/BrandPanel';
import { LoginReveal as R } from '@/components/login/LoginReveal';
import type { MosaicHandle } from '@/components/login/AvatarMosaic';

type LinkToken = { access_token: string } | { token_hash: string; type: string };

function tokenFromLink(): LinkToken | null {
  const hash = new URLSearchParams(window.location.hash.replace(/^#/, ''));
  if (hash.get('error')) return null;
  const at = hash.get('access_token');
  if (at) return { access_token: at };
  const query = new URLSearchParams(window.location.search);
  const th = query.get('token_hash'), type = query.get('type');
  return th && type ? { token_hash: th, type } : null;
}

export default function ResetPasswordPage() {
  const { t } = useLang();
  const notify = useNotify();
  const navigate = useNavigate();
  const mosaicRef = useRef<MosaicHandle>(null);
  const [token] = useState(tokenFromLink);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    // keep the token out of the address bar (history, screenshots)
    if (window.location.hash || window.location.search) window.history.replaceState(null, '', window.location.pathname);
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (password.length < 8) { setError(t('rp_sub')); return; }
    if (password !== confirm) { setError(t('rp_mismatch')); return; }
    setLoading(true);
    try {
      await setPasswordFromLink(token!, password);
      notify.success(t('rp_done'));
      navigate('/login', { replace: true });
    } catch (err) {
      setError(getApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="lg">
      <main className="lg-main">
        <div className="lg-top">
          <R variant="down"><Link to="/login" className="lg-back"><ArrowLeft size={15} />{t('login_submit')}</Link></R>
        </div>
        <div className="lg-stage">
          <R variant="up" delay={120} className="lg-card-wrap">
            <div className="lg-card-glow" aria-hidden="true" />
            <div className="lg-card">
              {!token ? (
                <div className="lg-form">
                  <R as="h1" variant="up" className="lg-h1">{t('rp_title')}</R>
                  <R variant="up" delay={80} className="lg-error" role="alert" style={{ marginTop: 20 }}><CircleAlert size={17} /><span>{t('rp_invalid')}</span></R>
                </div>
              ) : (
                <form onSubmit={submit} noValidate className="lg-form">
                  <R variant="up" className="lg-badge"><Lock size={12} />{t('login_secure_badge')}</R>
                  <R as="h1" variant="up" delay={60} className="lg-h1">{t('rp_title')}</R>
                  <R as="p" variant="up" delay={120} className="lg-sub">{t('rp_sub')}</R>

                  {([['rp_password', password, setPassword], ['rp_confirm', confirm, setConfirm]] as const).map(([label, value, set], i) => (
                    <R key={label} as="label" variant="up" delay={180 + i * 60} className="lg-field" style={{ marginTop: i ? 18 : 30 }}>
                      <span className="lg-label">{t(label)}</span>
                      <span className="lg-ctl">
                        <span className="lg-ico"><KeyRound size={17} /></span>
                        <input
                          type="password" autoComplete="new-password" className="lg-input" value={value}
                          onChange={e => { set(e.target.value); setError(''); }}
                        />
                      </span>
                    </R>
                  ))}

                  {error && <R variant="up" className="lg-error" role="alert"><CircleAlert size={17} /><span>{error}</span></R>}

                  <R variant="up" delay={320} style={{ marginTop: 26 }}>
                    <button type="submit" className="lg-submit" disabled={loading}>
                      <span>{t('rp_submit')}</span><ArrowRight size={18} />
                    </button>
                  </R>
                </form>
              )}
            </div>
          </R>
        </div>
      </main>
      <BrandPanel mosaicRef={mosaicRef} />
    </div>
  );
}
