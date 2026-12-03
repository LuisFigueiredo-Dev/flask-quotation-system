"""Testes automatizados da API e das regras de negócio.
Executar:  python -m unittest discover -s tests -v
"""
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date  # noqa: E402
from app import create_app  # noqa: E402
from services import quotation_service  # noqa: E402

CUSTOMER = {"name": "Cliente Teste Ltda", "document": "12.345.678/0001-95", "contact": "Maria",
            "phone": "(54) 99999-1234", "email": "maria@teste.com", "address": "Rua A, 10",
            "city": "Garibaldi", "state": "rs"}


def payload(**kw):
    base = {"issue_date": "2026-12-01", "expiration_date": "2026-12-16", "status": "aberto",
            "customer": dict(CUSTOMER),
            "items": [
                {"code": "A1", "description": "Serviço A", "quantity": "3", "unit": "h", "unit_price": "10,10", "discount": "0,30"},
                {"code": "B2", "description": "Produto B", "quantity": "1,5", "unit": "un", "unit_price": "99.99", "discount": ""},
            ],
            "discount_type": "percent", "discount_value": "10",
            "payment_terms": "30 dias", "delivery_time": "5 dias", "execution_time": "2 dias",
            "warranty": "90 dias", "notes": "Obs"}
    base.update(kw)
    return base


class SistemaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "t.db")
        self.day = date(2026, 12, 2)
        quotation_service._today = lambda: self.day       # data fixa nos testes
        self.app = create_app(self.db_path)
        self.c = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, **kw):
        return self.c.post("/api/quotations", json=payload(**kw))

    # --- cadastro de cliente
    def test_customer_create_and_search(self):
        r = self.c.post("/api/customers", json=CUSTOMER)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json["state"], "RS")
        again = self.c.post("/api/customers", json=CUSTOMER)          # idêntico: reaproveita
        self.assertEqual(again.json["id"], r.json["id"])
        self.assertEqual(len(self.c.get("/api/customers?q=teste").json), 1)
        self.assertEqual(self.c.post("/api/customers", json={"name": ""}).status_code, 422)

    # --- criação + cálculos
    def test_create_and_calculations(self):
        r = self.post()
        self.assertEqual(r.status_code, 201, r.json)
        q = r.json
        self.assertEqual(q["quotation_number"], "26120201")
        self.assertEqual([i["total"] for i in q["items"]], ["30.00", "149.99"])   # 149,985 -> 149,99
        self.assertEqual(q["subtotal"], "179.99")
        self.assertEqual(q["discount"], "18.00")                                   # 17,999 -> 18,00
        self.assertEqual(q["total"], "161.99")
        self.assertEqual(self.post().json["quotation_number"], "26120202")           # sequencial do dia

    def test_discount_by_value(self):
        q = self.post(discount_type="value", discount_value="9,99").json
        self.assertEqual((q["discount"], q["total"]), ("9.99", "170.00"))

    def test_client_totals_are_ignored(self):
        q = self.post(total="1", subtotal="1").json
        self.assertEqual(q["total"], "161.99")

    # --- regras de validação
    def test_validations(self):
        bad = [
            dict(customer={**CUSTOMER, "name": ""}),
            dict(items=[]),
            dict(items=[{"description": "x", "quantity": "0", "unit_price": "1"}]),
            dict(items=[{"description": "x", "quantity": "1", "unit_price": "0"}]),
            dict(items=[{"description": "x", "quantity": "1", "unit_price": "-5"}]),
            dict(items=[{"description": "", "quantity": "1", "unit_price": "5"}]),
            dict(items=[{"description": "x", "quantity": "1", "unit_price": "5", "discount": "6"}]),
            dict(discount_type="percent", discount_value="101"),
            dict(discount_type="value", discount_value="99999"),
            dict(expiration_date="2026-11-01"),
            dict(status="xyz"),
            dict(customer={**CUSTOMER, "document": "123"}),
        ]
        for kw in bad:
            r = self.post(**kw)
            self.assertEqual(r.status_code, 422, kw)
            self.assertTrue(r.json["details"])
        self.assertEqual(self.c.get("/api/quotations").json["total"], 0)           # nada foi gravado
        self.assertEqual(self.c.post("/api/quotations", data="x", content_type="application/json").status_code, 422)

    def test_rollback_on_failure(self):
        """Se algo falha no meio da transação, nem o orçamento nem o cliente ficam gravados."""
        from models import quotation_item
        original = quotation_item.insert_many

        def boom(*a, **k):
            raise sqlite3.OperationalError("falha simulada")
        quotation_item.insert_many = boom
        try:
            self.assertEqual(self.post().status_code, 500)
        finally:
            quotation_item.insert_many = original
        con = sqlite3.connect(self.db_path)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM quotations").fetchone()[0], 0)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM customers").fetchone()[0], 0)
        con.close()

    # --- edição preserva dados originais
    def test_edit_preserves_original_data(self):
        q = self.post().json
        before = self.c.get(f"/api/quotations/{q['id']}").json
        new_items = [{"description": "Só um item", "quantity": "2", "unit": "un", "unit_price": "50"}]
        r = self.c.put(f"/api/quotations/{q['id']}", json=payload(items=new_items, discount_type="value",
                       discount_value="0", status="aprovado", customer={**CUSTOMER, "city": "Bento"}))
        self.assertEqual(r.status_code, 200, r.json)
        e = r.json
        self.assertEqual((e["quotation_number"], e["created_at"]), (before["quotation_number"], before["created_at"]))
        self.assertEqual((len(e["items"]), e["total"], e["status"]), (1, "100.00", "aprovado"))
        self.assertEqual(e["customer"]["city"], "Bento")
        self.assertEqual(self.c.put("/api/quotations/999", json=payload()).status_code, 404)
        # erro na edição não altera o orçamento
        self.assertEqual(self.c.put(f"/api/quotations/{q['id']}", json=payload(items=[])).status_code, 422)
        self.assertEqual(self.c.get(f"/api/quotations/{q['id']}").json["total"], "100.00")

    def test_customer_history_is_kept(self):
        a = self.post().json
        b = self.post(customer={**CUSTOMER, "city": "Outra"}).json
        self.assertNotEqual(a["customer"]["id"], b["customer"]["id"])
        self.assertEqual(self.c.get(f"/api/quotations/{a['id']}").json["customer"]["city"], "Garibaldi")

    def test_number_is_never_reused(self):
        a = self.post().json
        self.c.delete(f"/api/quotations/{a['id']}")
        self.assertEqual(self.post().json["quotation_number"], "26120202")
        self.assertEqual(self.c.get("/api/quotations/next-number").json["number"], "26120203")

    def test_number_format_aammddnn(self):
        self.assertEqual(self.c.get("/api/quotations/next-number").json["number"], "26120201")
        self.assertEqual(self.post().json["quotation_number"], "26120201")
        self.day = date(2026, 12, 3)                      # novo dia: sequencial recomeça em 01
        self.assertEqual(self.post().json["quotation_number"], "26120301")
        self.assertEqual(self.post().json["quotation_number"], "26120302")
        self.day = date(2027, 1, 5)
        self.assertEqual(self.post().json["quotation_number"], "27010501")

    def test_more_than_99_in_a_day(self):
        con = sqlite3.connect(self.db_path)
        con.execute("INSERT INTO number_counters VALUES ('261202', 99)"); con.commit(); con.close()
        self.assertEqual(self.post().json["quotation_number"], "261202100")

    # --- exclusão
    def test_delete_removes_items(self):
        q = self.post().json
        self.assertEqual(self.c.delete(f"/api/quotations/{q['id']}").status_code, 200)
        self.assertEqual(self.c.get(f"/api/quotations/{q['id']}").status_code, 404)
        self.assertEqual(self.c.delete(f"/api/quotations/{q['id']}").status_code, 404)
        con = sqlite3.connect(self.db_path)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM quotation_items").fetchone()[0], 0)
        con.close()

    # --- consulta / filtros / paginação
    def test_search_filters_and_paging(self):
        for i in range(12):
            self.post(customer={**CUSTOMER, "name": f"Empresa {i}"},
                      issue_date=f"2026-11-{i + 1:02d}", expiration_date="2026-12-30",
                      status="aprovado" if i % 2 else "aberto")
        g = lambda qs: self.c.get("/api/quotations?" + qs).json
        self.assertEqual((g("")["total"], len(g("")["items"]), g("")["pages"]), (12, 10, 2))
        self.assertEqual(len(g("page=2")["items"]), 2)
        self.assertEqual(g("status=aprovado")["total"], 6)
        self.assertEqual(g("customer=Empresa 11")["total"], 1)
        self.assertEqual(g("number=26120203")["total"], 1)
        self.assertEqual(g("date_from=2026-11-05&date_to=2026-11-08")["total"], 4)
        self.assertEqual(g("customer=' OR 1=1 --")["total"], 0)                    # SQL injection inofensivo
        d = self.c.get("/api/dashboard").json
        self.assertEqual((d["total_count"], d["by_status"]["aprovado"]["qty"], len(d["recent"])), (12, 6, 5))
        self.assertEqual(d["total_amount"], "1943.88")                              # 12 × 161,99

    # --- persistência
    def test_persistence_after_restart(self):
        q = self.post().json
        app2 = create_app(self.db_path)                                             # "reinicia" o sistema
        r = app2.test_client().get(f"/api/quotations/{q['id']}")
        self.assertEqual(r.json["total"], "161.99")

    # --- revisão de orçamento
    def revise(self, qid):
        return self.c.post(f"/api/quotations/{qid}/revise")

    def test_revise_creates_copy_and_supersedes_original(self):
        orig = self.post(status="aprovado").json
        self.day = date(2026, 12, 20)                              # dias depois
        r = self.revise(orig["id"])
        self.assertEqual(r.status_code, 201, r.json)
        rev = r.json
        self.assertEqual(rev["quotation_number"], "26120201-R1")
        self.assertEqual(rev["revision"], 1)
        self.assertEqual((rev["status"], rev["issue_date"], rev["expiration_date"]), ("aberto", "2026-12-20", "2027-01-04"))
        for k in ("subtotal", "discount", "total", "payment_terms", "warranty", "notes", "discount_type", "discount_value"):
            self.assertEqual(rev[k], orig[k], k)
        self.assertEqual(rev["items"], orig["items"])
        self.assertEqual(rev["customer"]["id"], orig["customer"]["id"])
        old = self.c.get(f"/api/quotations/{orig['id']}").json     # original intacto e marcado
        self.assertEqual((old["status"], old["total"], old["superseded_by"], old["superseded_by_number"]),
                         ("aprovado", "161.99", rev["id"], "26120201-R1"))
        self.assertEqual(old["items"], orig["items"])

    def test_revise_rules(self):
        a = self.post().json
        self.assertEqual(self.revise(999).status_code, 404)
        r1 = self.revise(a["id"]).json
        r = self.revise(a["id"])                                   # original já foi revisado
        self.assertEqual(r.status_code, 409)
        self.assertIn("26120201-R1", r.json["error"])
        r2 = self.revise(r1["id"]).json                            # revisão da revisão
        self.assertEqual(r2["quotation_number"], "26120201-R2")
        self.assertEqual(self.c.get(f"/api/quotations/{r1['id']}").json["superseded_by"], r2["id"])

    def test_revision_is_editable_and_independent(self):
        a = self.post().json
        r = self.revise(a["id"]).json
        items = [{"description": "Novo valor", "quantity": "1", "unit": "un", "unit_price": "500"}]
        e = self.c.put(f"/api/quotations/{r['id']}", json=payload(items=items, discount_type="value", discount_value="0")).json
        self.assertEqual((e["quotation_number"], e["total"], e["revision"]), ("26120201-R1", "500.00", 1))
        self.assertEqual(self.c.get(f"/api/quotations/{a['id']}").json["total"], "161.99")

    def test_revision_does_not_disturb_daily_sequence(self):
        a = self.post().json
        self.revise(a["id"])
        self.assertEqual(self.c.get("/api/quotations/next-number").json["number"], "26120202")
        self.assertEqual(self.post().json["quotation_number"], "26120202")

    def test_dashboard_ignores_superseded(self):
        a = self.post().json
        self.post()
        self.revise(a["id"])                                       # 3 registros, 1 substituído
        d = self.c.get("/api/dashboard").json
        self.assertEqual((d["total_count"], d["by_status"]["aberto"]["qty"], d["total_amount"]), (2, 2, "323.98"))
        lst = self.c.get("/api/quotations").json
        self.assertEqual(lst["total"], 3)                          # a consulta mostra todos
        self.assertEqual(sorted(i["superseded"] for i in lst["items"]), [False, False, True])
        self.assertEqual(self.c.get("/api/quotations?number=-R1").json["total"], 1)

    def test_delete_revision_restores_original_and_number_not_reused(self):
        a = self.post().json
        r1 = self.revise(a["id"]).json
        self.assertEqual(self.c.delete(f"/api/quotations/{r1['id']}").status_code, 200)
        o = self.c.get(f"/api/quotations/{a['id']}").json
        self.assertIsNone(o["superseded_by"])                      # voltou a ser a versão vigente
        self.assertEqual(self.c.get("/api/dashboard").json["total_count"], 1)
        self.assertEqual(self.revise(a["id"]).json["quotation_number"], "26120201-R2")   # R1 não é reutilizado
        con = sqlite3.connect(self.db_path)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM quotation_items WHERE quotation_id=?", (r1["id"],)).fetchone()[0], 0)
        con.close()

    def test_delete_original_keeps_revision(self):
        a = self.post().json
        r1 = self.revise(a["id"]).json
        self.assertEqual(self.c.delete(f"/api/quotations/{a['id']}").status_code, 200)
        self.assertEqual(self.c.get(f"/api/quotations/{r1['id']}").json["total"], "161.99")

    def test_revise_rollback_on_failure(self):
        a = self.post().json
        from models import quotation_item
        original = quotation_item.insert_many
        quotation_item.insert_many = lambda *x, **k: (_ for _ in ()).throw(sqlite3.OperationalError("falha"))
        try:
            self.assertEqual(self.revise(a["id"]).status_code, 500)
        finally:
            quotation_item.insert_many = original
        self.assertEqual(self.c.get("/api/quotations").json["total"], 1)
        self.assertIsNone(self.c.get(f"/api/quotations/{a['id']}").json["superseded_by"])
        self.assertEqual(self.revise(a["id"]).json["quotation_number"], "26120201-R1")   # contador também voltou

    def test_print_shows_revision(self):
        a = self.post().json
        r = self.revise(a["id"]).json
        html = self.c.get(f"/orcamentos/{r['id']}/visualizar").get_data(as_text=True)
        self.assertIn("26120201-R1", html)
        self.assertIn("Revisão 1", html)
        old = self.c.get(f"/orcamentos/{a['id']}/visualizar").get_data(as_text=True)
        self.assertIn("Substituído pelo nº 26120201-R1", old)
        self.assertNotIn("Revisão 1", old)

    def test_migration_from_old_database(self):
        """Banco criado pela versão anterior (sem colunas de revisão) é atualizado sem perder dados."""
        path = os.path.join(self.tmp.name, "antigo.db")
        con = sqlite3.connect(path)
        con.executescript("""
        CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, document TEXT NOT NULL DEFAULT '',
            contact TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
        CREATE TABLE quotations (id INTEGER PRIMARY KEY AUTOINCREMENT, quotation_number TEXT NOT NULL UNIQUE,
            customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE RESTRICT, issue_date TEXT NOT NULL,
            expiration_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'aberto' CHECK (status IN ('aberto','aprovado','rejeitado')),
            subtotal INTEGER NOT NULL DEFAULT 0, discount INTEGER NOT NULL DEFAULT 0,
            discount_type TEXT NOT NULL DEFAULT 'value', discount_value TEXT NOT NULL DEFAULT '0', total INTEGER NOT NULL DEFAULT 0,
            payment_terms TEXT NOT NULL DEFAULT '', delivery_time TEXT NOT NULL DEFAULT '', execution_time TEXT NOT NULL DEFAULT '',
            warranty TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')), updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
        CREATE TABLE quotation_items (id INTEGER PRIMARY KEY AUTOINCREMENT,
            quotation_id INTEGER NOT NULL REFERENCES quotations(id) ON DELETE CASCADE, code TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL, quantity TEXT NOT NULL, unit TEXT NOT NULL DEFAULT '', unit_price INTEGER NOT NULL,
            discount INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL, position INTEGER NOT NULL DEFAULT 0);
        INSERT INTO customers (name) VALUES ('Cliente Antigo');
        INSERT INTO quotations (quotation_number, customer_id, issue_date, expiration_date, subtotal, total)
            VALUES ('000007', 1, '2026-11-01', '2026-11-16', 10000, 10000);
        INSERT INTO quotation_items (quotation_id, description, quantity, unit_price, total) VALUES (1, 'Serviço antigo', '1', 10000, 10000);
        """)
        con.commit(); con.close()
        c = create_app(path).test_client()
        old = c.get("/api/quotations/1").json
        self.assertEqual((old["quotation_number"], old["total"], old["revision"], old["superseded_by"]), ("000007", "100.00", 0, None))
        r = c.post("/api/quotations/1/revise")
        self.assertEqual((r.status_code, r.json["quotation_number"], r.json["total"]), (201, "000007-R1", "100.00"))
        n = c.post("/api/quotations", json=payload()).json                  # numeração nova convive com a antiga
        self.assertEqual(n["quotation_number"], "26120201")
        create_app(path)                                                    # reabrir não repete a migração nem falha

    # --- páginas
    def test_pages_render(self):
        q = self.post().json
        for url in ["/", "/orcamentos", "/orcamentos/novo", f"/orcamentos/{q['id']}/editar",
                    f"/orcamentos/{q['id']}/visualizar", f"/orcamentos/{q['id']}/imprimir"]:
            self.assertEqual(self.c.get(url).status_code, 200, url)
        html = self.c.get(f"/orcamentos/{q['id']}/visualizar").get_data(as_text=True)
        for text in ["26120201", "Cliente Teste Ltda", "161,99", "179,99", "149,99", "30 dias", "90 dias", "De acordo"]:
            self.assertIn(text, html)
        self.assertIn("window.print()", self.c.get(f"/orcamentos/{q['id']}/imprimir").get_data(as_text=True))
        self.assertEqual(self.c.get("/orcamentos/999/visualizar").status_code, 404)
        self.assertEqual(self.c.get("/api/inexistente").json["error"] is not None, True)

    def test_xss_is_escaped_in_print(self):
        q = self.post(notes="<script>alert(1)</script>").json
        html = self.c.get(f"/orcamentos/{q['id']}/visualizar").get_data(as_text=True)
        self.assertNotIn("<script>alert(1)</script>", html)


if __name__ == "__main__":
    unittest.main()
