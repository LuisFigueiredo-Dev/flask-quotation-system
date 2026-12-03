"""Persistência da tabela quotation_items."""


def insert_many(db, quotation_id, items):
    db.executemany(
        """INSERT INTO quotation_items
           (quotation_id, code, description, quantity, unit, unit_price, discount, total, position)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        [
            (quotation_id, i["code"], i["description"], i["quantity"], i["unit"],
             i["unit_price"], i["discount"], i["total"], pos)
            for pos, i in enumerate(items)
        ],
    )


def list_for(db, quotation_id):
    rows = db.execute(
        "SELECT * FROM quotation_items WHERE quotation_id = ? ORDER BY position, id",
        (quotation_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def delete_for(db, quotation_id):
    db.execute("DELETE FROM quotation_items WHERE quotation_id = ?", (quotation_id,))
