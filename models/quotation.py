"""Persistência da tabela quotations (consultas sempre parametrizadas)."""

UPDATE_COLS = (
    "customer_id", "issue_date", "expiration_date", "status", "subtotal", "discount",
    "discount_type", "discount_value", "total", "payment_terms", "delivery_time",
    "execution_time", "warranty", "notes",
)
INSERT_COLS = ("quotation_number", "revision") + UPDATE_COLS

_SELECT = """SELECT q.*, c.name AS customer_name, c.document AS customer_document,
                    c.contact AS customer_contact, c.phone AS customer_phone,
                    c.email AS customer_email, c.address AS customer_address,
                    c.city AS customer_city, c.state AS customer_state,
                    s.quotation_number AS superseded_by_number
               FROM quotations q JOIN customers c ON c.id = q.customer_id
               LEFT JOIN quotations s ON s.id = q.superseded_by"""


def _day_last(db, prefix):
    """Maior sequencial já usado no dia (contador ou orçamentos existentes)."""
    row = db.execute("SELECT last FROM number_counters WHERE prefix = ?", (prefix,)).fetchone()
    counter = row[0] if row else 0
    existing = db.execute(
        "SELECT COALESCE(MAX(CAST(SUBSTR(quotation_number, 7) AS INTEGER)), 0) "
        "FROM quotations WHERE quotation_number LIKE ? AND LENGTH(quotation_number) >= 8",
        (prefix + "%",),
    ).fetchone()[0]
    return max(counter, existing)


def format_number(prefix, seq):
    return f"{prefix}{seq:02d}"          # AAMMDD + nn (passa de 99 -> 3 dígitos)


def next_number(db, day):
    """Prévia do próximo número do dia (AAMMDDnn), sem reservá-lo."""
    prefix = day.strftime("%y%m%d")
    return format_number(prefix, _day_last(db, prefix) + 1)


def reserve_number(db, day):
    """Reserva e devolve o próximo número do dia. Chamar dentro de transação.

    O contador por dia garante que um número nunca seja reutilizado,
    mesmo que o último orçamento do dia seja excluído.
    """
    prefix = day.strftime("%y%m%d")
    seq = _day_last(db, prefix) + 1
    db.execute(
        "INSERT INTO number_counters (prefix, last) VALUES (?, ?) "
        "ON CONFLICT(prefix) DO UPDATE SET last = excluded.last",
        (prefix, seq),
    )
    return format_number(prefix, seq)


def insert(db, data):
    cols = ", ".join(INSERT_COLS)
    marks = ", ".join("?" for _ in INSERT_COLS)
    cur = db.execute(f"INSERT INTO quotations ({cols}) VALUES ({marks})",
                     [data[c] for c in INSERT_COLS])
    return cur.lastrowid


def update(db, quotation_id, data):
    sets = ", ".join(f"{c} = ?" for c in UPDATE_COLS)
    db.execute(
        f"UPDATE quotations SET {sets}, updated_at = datetime('now','localtime') WHERE id = ?",
        [data[c] for c in UPDATE_COLS] + [quotation_id],
    )


def get(db, quotation_id):
    row = db.execute(_SELECT + " WHERE q.id = ?", (quotation_id,)).fetchone()
    return dict(row) if row else None


def delete(db, quotation_id):
    # se for uma revisão, o orçamento original volta a ser a versão vigente
    db.execute("UPDATE quotations SET superseded_by = NULL WHERE superseded_by = ?", (quotation_id,))
    db.execute("DELETE FROM quotations WHERE id = ?", (quotation_id,))


def search(db, filters, page, per_page):
    """Lista paginada. filters: number, customer, status, date_from, date_to."""
    where, params = [], []
    if filters.get("number"):
        where.append("q.quotation_number LIKE ?")
        params.append(f"%{filters['number']}%")
    if filters.get("customer"):
        where.append("c.name LIKE ?")
        params.append(f"%{filters['customer']}%")
    if filters.get("status"):
        where.append("q.status = ?")
        params.append(filters["status"])
    if filters.get("date_from"):
        where.append("q.issue_date >= ?")
        params.append(filters["date_from"])
    if filters.get("date_to"):
        where.append("q.issue_date <= ?")
        params.append(filters["date_to"])
    clause = (" WHERE " + " AND ".join(where)) if where else ""

    total = db.execute(
        "SELECT COUNT(*) FROM quotations q JOIN customers c ON c.id = q.customer_id" + clause,
        params,
    ).fetchone()[0]
    rows = db.execute(
        _SELECT + clause + " ORDER BY q.id DESC LIMIT ? OFFSET ?",
        params + [per_page, (page - 1) * per_page],
    ).fetchall()
    return [dict(r) for r in rows], total


def stats(db):
    rows = db.execute(
        "SELECT status, COUNT(*) AS qty, COALESCE(SUM(total), 0) AS amount "
        "FROM quotations WHERE superseded_by IS NULL GROUP BY status"
    ).fetchall()
    return {r["status"]: {"qty": r["qty"], "amount": r["amount"]} for r in rows}


def recent(db, limit=5):
    rows = db.execute(_SELECT + " ORDER BY q.id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def reserve_revision(db, base):
    """Reserva o próximo número de revisão de `base` (ex.: 26120201 -> 26120201-R1).

    Usa contador próprio, então o número de uma revisão excluída não é reutilizado.
    Chamar dentro de transação. Retorna (número, nº da revisão).
    """
    key = "R:" + base
    row = db.execute("SELECT last FROM number_counters WHERE prefix = ?", (key,)).fetchone()
    existing = db.execute(
        "SELECT COALESCE(MAX(CAST(SUBSTR(quotation_number, ?) AS INTEGER)), 0) "
        "FROM quotations WHERE quotation_number LIKE ?",
        (len(base) + 3, base + "-R%"),
    ).fetchone()[0]
    seq = max(row[0] if row else 0, existing) + 1
    db.execute(
        "INSERT INTO number_counters (prefix, last) VALUES (?, ?) "
        "ON CONFLICT(prefix) DO UPDATE SET last = excluded.last", (key, seq))
    return f"{base}-R{seq}", seq


def mark_superseded(db, quotation_id, new_id):
    db.execute("UPDATE quotations SET superseded_by = ? WHERE id = ?", (new_id, quotation_id))
