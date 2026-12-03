"""Acesso ao SQLite: conexão, transações e criação do esquema.

Valores monetários são gravados em CENTAVOS (INTEGER) para evitar erros de
arredondamento de ponto flutuante. Quantidades são gravadas como TEXT decimal.
"""
import os
import sqlite3
from contextlib import contextmanager

from flask import current_app, g

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    document   TEXT NOT NULL DEFAULT '',
    contact    TEXT NOT NULL DEFAULT '',
    phone      TEXT NOT NULL DEFAULT '',
    email      TEXT NOT NULL DEFAULT '',
    address    TEXT NOT NULL DEFAULT '',
    city       TEXT NOT NULL DEFAULT '',
    state      TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_customers_name     ON customers(name);
CREATE INDEX IF NOT EXISTS idx_customers_document ON customers(document);

CREATE TABLE IF NOT EXISTS quotations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    quotation_number TEXT    NOT NULL UNIQUE,
    customer_id      INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT,
    issue_date       TEXT    NOT NULL,
    expiration_date  TEXT    NOT NULL,
    status           TEXT    NOT NULL DEFAULT 'aberto'
                     CHECK (status IN ('aberto','aprovado','rejeitado')),
    subtotal         INTEGER NOT NULL DEFAULT 0,   -- centavos
    discount         INTEGER NOT NULL DEFAULT 0,   -- centavos (valor final do desconto geral)
    discount_type    TEXT    NOT NULL DEFAULT 'value' CHECK (discount_type IN ('value','percent')),
    discount_value   TEXT    NOT NULL DEFAULT '0', -- valor digitado (R$ ou %)
    total            INTEGER NOT NULL DEFAULT 0,   -- centavos
    payment_terms    TEXT NOT NULL DEFAULT '',
    delivery_time    TEXT NOT NULL DEFAULT '',
    execution_time   TEXT NOT NULL DEFAULT '',
    warranty         TEXT NOT NULL DEFAULT '',
    notes            TEXT NOT NULL DEFAULT '',
    revision         INTEGER NOT NULL DEFAULT 0,   -- 0 = original; 1, 2... = revisões
    superseded_by    INTEGER REFERENCES quotations(id) ON DELETE SET NULL, -- id da revisão que o substituiu
    created_at       TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_quotations_customer ON quotations(customer_id);
CREATE INDEX IF NOT EXISTS idx_quotations_issue    ON quotations(issue_date);
CREATE INDEX IF NOT EXISTS idx_quotations_status   ON quotations(status);

-- Último sequencial emitido em cada dia (prefixo AAMMDD); garante que números nunca se repitam
CREATE TABLE IF NOT EXISTS number_counters (
    prefix TEXT PRIMARY KEY,
    last   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS quotation_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    quotation_id INTEGER NOT NULL REFERENCES quotations(id) ON DELETE CASCADE,
    code         TEXT    NOT NULL DEFAULT '',
    description  TEXT    NOT NULL,
    quantity     TEXT    NOT NULL,                 -- decimal em texto (3 casas)
    unit         TEXT    NOT NULL DEFAULT '',
    unit_price   INTEGER NOT NULL,                 -- centavos
    discount     INTEGER NOT NULL DEFAULT 0,       -- centavos
    total        INTEGER NOT NULL,                 -- centavos
    position     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_items_quotation ON quotation_items(quotation_id);
"""


def connect(path):
    """Abre uma conexão com integridade referencial ligada.

    isolation_level=None => autocommit; as transações são controladas
    explicitamente por transaction().
    """
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    """Conexão da requisição atual (uma por requisição)."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_PATH"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction(db):
    """Transação atômica: confirma ao final ou desfaz tudo em caso de erro."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


def _migrate(conn):
    """Atualiza bancos criados por versões anteriores (sem perder dados)."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(quotations)")}
    if "revision" not in cols:
        conn.execute("ALTER TABLE quotations ADD COLUMN revision INTEGER NOT NULL DEFAULT 0")
    if "superseded_by" not in cols:
        conn.execute("ALTER TABLE quotations ADD COLUMN superseded_by INTEGER "
                     "REFERENCES quotations(id) ON DELETE SET NULL")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_quotations_superseded ON quotations(superseded_by)")


def init_db(path=None):
    """Cria o arquivo e as tabelas caso ainda não existam."""
    path = path or config.DATABASE_PATH
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Banco de dados pronto em: {config.DATABASE_PATH}")
