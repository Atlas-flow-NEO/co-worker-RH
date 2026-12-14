-- Contract types managed in Settings (/api/contract-types). The API reads rh.contract_types and falls back to
-- CDI / CDD / Stage / Freelance when the table is empty. No migration created it before. Safe to run again.
CREATE TABLE IF NOT EXISTS rh.contract_types (
    id          text PRIMARY KEY DEFAULT gen_random_uuid()::text,
    name        text NOT NULL,
    description text,
    is_active   boolean NOT NULL DEFAULT true,
    created_at  timestamptz NOT NULL DEFAULT now()
);

INSERT INTO rh.contract_types (id, name, description) VALUES
    ('cdi',       'CDI',       'Contrat à Durée Indéterminée'),
    ('cdd',       'CDD',       'Contrat à Durée Déterminée'),
    ('stage',     'Stage',     'Convention de stage'),
    ('freelance', 'Freelance', 'Contrat de prestation')
ON CONFLICT (id) DO NOTHING;
