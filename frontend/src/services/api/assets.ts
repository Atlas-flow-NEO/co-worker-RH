import { api } from './client';

export type AssetStatus = 'available' | 'assigned' | 'repair' | 'retired' | 'lost';
export type AssetCondition = 'new' | 'good' | 'fair' | 'damaged';

export type AssetHolder = {
  id: string; full_name: string; department?: string; position?: string; email?: string; matricule?: string; status?: string;
};

export type Asset = {
  id: string; name: string; category?: string | null; serial_number?: string | null; asset_tag?: string | null;
  brand?: string | null; model?: string | null; location?: string | null; condition?: AssetCondition | null;
  purchase_date?: string | null; purchase_price?: number | null; supplier?: string | null; warranty_end?: string | null;
  photo_url?: string | null; notes?: string | null;
  employee_id?: string | null; status: AssetStatus; assigned_at?: string | null; created_at?: string; updated_at?: string;
  employees?: AssetHolder | null;
};

export type AssetEvent = {
  id: string; asset_id: string; kind: 'created' | 'assigned' | 'returned' | 'repair' | 'repaired' | 'retired' | 'lost' | 'available' | 'updated' | 'issue';
  employee_id?: string | null; condition?: AssetCondition | null; note?: string | null; actor_name?: string | null; created_at: string;
  employees?: { full_name: string } | null;
};

export type AssetStats = {
  total: number; value: number;
  by_status: Partial<Record<AssetStatus, number>>;
  by_category: Record<string, { count: number; value: number }>;
  warranty_soon: { id: string; name: string; asset_tag?: string; warranty_end: string }[];
  departed_holders: { id: string; name: string; asset_tag?: string; employee: string }[];
};

export type AssetInput = Partial<Omit<Asset, 'id' | 'status' | 'employees' | 'assigned_at' | 'created_at' | 'updated_at'>>;

export const listAssets = (params?: Record<string, string>) =>
  api.get<{ data: Asset[]; count: number }>('/assets', { params }).then(r => r.data);

export const nextAssetTag = () => api.get<{ asset_tag: string }>('/assets/next-tag').then(r => r.data.asset_tag);

export const getAssetStats = () => api.get<AssetStats>('/assets/stats').then(r => r.data);

export const getAsset = (id: string) => api.get<Asset & { events: AssetEvent[] }>(`/assets/${id}`).then(r => r.data);

export const createAsset = (body: AssetInput & { name: string; employee_id?: string | null }) =>
  api.post<Asset>('/assets', body).then(r => r.data);

export const updateAsset = (id: string, body: AssetInput) =>
  api.patch<Asset>(`/assets/${id}`, body).then(r => r.data);

export const deleteAsset = (id: string) => api.delete(`/assets/${id}`);

export const assignAsset = (id: string, body: { employee_id: string; condition?: AssetCondition; note?: string; file_to_employee?: boolean }) =>
  api.post<Asset & { event_id?: string; filed: boolean }>(`/assets/${id}/assign`, body).then(r => r.data);

export const returnAsset = (id: string, body: { condition?: AssetCondition; note?: string; next_status?: 'available' | 'repair'; file_to_employee?: boolean }) =>
  api.post<Asset & { event_id?: string; filed: boolean }>(`/assets/${id}/return`, body).then(r => r.data);

export const setAssetStatus = (id: string, body: { status: 'available' | 'repair' | 'retired' | 'lost'; note?: string }) =>
  api.post<Asset>(`/assets/${id}/status`, body).then(r => r.data);

export const importAssets = (file: File) => {
  const fd = new FormData();
  fd.append('file', file);
  return api.post<{ created: number; errors: { line: number; error: string }[]; unknown_people?: string[] }>('/assets/import', fd).then(r => r.data);
};

async function download(url: string, params: Record<string, string> | undefined, name: string, open = false) {
  const res = await api.get(url, { params, responseType: 'blob' });
  const href = URL.createObjectURL(res.data as Blob);
  if (open) {
    window.open(href, '_blank', 'noopener');
    setTimeout(() => URL.revokeObjectURL(href), 60_000);
    return;
  }
  const a = document.createElement('a');
  a.href = href; a.download = name; a.click();
  URL.revokeObjectURL(href);
}

export const exportAssetsCsv = () => download('/assets/export.csv', undefined, `inventaire-${new Date().toISOString().slice(0, 10)}.csv`);

export const openHandoverPdf = (id: string, eventId?: string) =>
  download(`/assets/${id}/handover.pdf`, eventId ? { event_id: eventId } : undefined, 'fiche.pdf', true);
