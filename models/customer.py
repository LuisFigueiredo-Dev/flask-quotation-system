"""Persistência da tabela customers (somente SQL parametrizado)."""

FIELDS = ("name", "document", "contact", "phone", "email", "address", "city", "state")


def find_identical(db, data):
    """Id de um cliente com exatamente os mesmos dados (ou None)."""
    where = " AND ".join(f"{f} = ?" for f in FIELDS)
    row = db.execute(
        f"SELECT id FROM customers WHERE {where} ORDER BY id DESC LIMIT 1",
        [data[f] for f in FIELDS],
    ).fetchone()
    return row["id"] if row else None


def insert(db, data):
    cols = ", ".join(FIELDS)
    marks = ", ".join("?" for _ in FIELDS)
    cur = db.execute(f"INSERT INTO customers ({cols}) VALUES ({marks})", [data[f] for f in FIELDS])
    return cur.lastrowid


def get(db, customer_id):
    row = db.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    return dict(row) if row else None


def search(db, term="", limit=20):
    """Clientes distintos (o cadastro mais recente de cada) filtrados por nome/documento."""
    like = f"%{term}%"
    rows = db.execute(
        """SELECT * FROM customers
            WHERE id IN (SELECT MAX(id) FROM customers
                          GROUP BY CASE WHEN document <> '' THEN document
                                        ELSE 'n:' || LOWER(name) END)
              AND (name LIKE ? OR document LIKE ?)
            ORDER BY name COLLATE NOCASE LIMIT ?""",
        (like, like, limit),
    ).fetchall()
    return [dict(r) for r in rows]
