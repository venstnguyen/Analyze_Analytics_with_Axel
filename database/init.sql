CREATE TABLE IF NOT EXISTS financial_instruments (
    id BIGSERIAL PRIMARY KEY,
    ticker VARCHAR(12) NOT NULL UNIQUE,
    company_name VARCHAR(200) NOT NULL,
    sector VARCHAR(100) NOT NULL,
    market_cap BIGINT NOT NULL CHECK (market_cap > 0),
    debt_to_equity NUMERIC(8, 4) NOT NULL CHECK (debt_to_equity >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id BIGSERIAL PRIMARY KEY,
    conversation_id UUID NOT NULL,
    role VARCHAR(24) NOT NULL CHECK (role IN ('user', 'assistant', 'tool')),
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS conversation_messages_conversation_id_idx
    ON conversation_messages (conversation_id, created_at);

INSERT INTO financial_instruments (ticker, company_name, sector, market_cap, debt_to_equity)
VALUES
    ('NOVA', 'Nova Systems', 'Technology', 18500000000, 0.18),
    ('ORBIT', 'Orbit Software', 'Technology', 9200000000, 0.31),
    ('LUMEN', 'Lumen Devices', 'Technology', 6700000000, 0.24)
ON CONFLICT (ticker) DO NOTHING;