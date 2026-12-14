-- Inventaire du matériel: extends rh.assets and adds the per-item history (rh.asset_events).
-- Statuses: available | assigned | repair | retired | lost. Safe to run again.
SET search_path = rh, public, extensions;

ALTER TABLE rh.assets
  ADD COLUMN IF NOT EXISTS asset_tag       TEXT,
  ADD COLUMN IF NOT EXISTS brand           TEXT,
  ADD COLUMN IF NOT EXISTS model           TEXT,
  ADD COLUMN IF NOT EXISTS location        TEXT,
  ADD COLUMN IF NOT EXISTS condition       TEXT DEFAULT 'good',
  ADD COLUMN IF NOT EXISTS purchase_date   DATE,
  ADD COLUMN IF NOT EXISTS purchase_price  NUMERIC(12,2),
  ADD COLUMN IF NOT EXISTS supplier        TEXT,
  ADD COLUMN IF NOT EXISTS warranty_end    DATE,
  ADD COLUMN IF NOT EXISTS photo_url       TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS assets_asset_tag_key ON rh.assets (asset_tag) WHERE asset_tag IS NOT NULL;
CREATE INDEX IF NOT EXISTS assets_employee_idx ON rh.assets (employee_id);
CREATE INDEX IF NOT EXISTS assets_status_idx   ON rh.assets (status);

CREATE TABLE IF NOT EXISTS rh.asset_events (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_id     UUID NOT NULL REFERENCES rh.assets(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL,          -- created | assigned | returned | repair | repaired | retired | lost | updated
    employee_id  UUID REFERENCES rh.employees(id) ON DELETE SET NULL,
    condition    TEXT,
    note         TEXT,
    actor_id     UUID,
    actor_name   TEXT,
    created_at   TIMESTAMPTZ DEFAULT now() NOT NULL
);
CREATE INDEX IF NOT EXISTS asset_events_asset_idx ON rh.asset_events (asset_id, created_at DESC);

GRANT ALL ON rh.asset_events TO service_role;
REVOKE ALL ON rh.asset_events FROM anon, authenticated;
NOTIFY pgrst, 'reload schema';
