import { useQuery } from '@tanstack/react-query';
import { api } from '@/services/api/client';

export type DemoInfo = {
  demo: boolean;
  accounts?: { role: 'hr' | 'admin' | 'employee' | 'intern'; label: string; email: string; name: string }[];
  password?: string;
  reset_hour?: number;
};

/** Is this the demo instance (fictitious data, demo logins)? Asked once per visit; false on the company's own Atam. */
export const useDemo = () =>
  useQuery({
    queryKey: ['demo-info'],
    queryFn: () => api.get<DemoInfo>('/demo').then(r => r.data).catch(() => ({ demo: false }) as DemoInfo),
    staleTime: Infinity,
    retry: false,
  }).data ?? { demo: false };
