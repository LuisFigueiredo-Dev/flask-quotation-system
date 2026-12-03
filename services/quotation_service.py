"""Regras de negócio: validação, cálculos (Decimal) e transações.

O backend é a fonte da verdade: recalcula todos os valores a partir de
quantidade, valor unitário e descontos, ignorando totais enviados pelo navegador.
"""
import re
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

import config
from database import transaction
from models import customer as customer_model
from models import quotation as quotation_model
from models import quotation_item as item_model

CENT = Decimal("0.01")
MILLI = Decimal("0.001")
MAX_QTY = Decimal("1000000000")
MAX_MONEY = Decimal("10000000000")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ----------------------------------------------------------------- erros
class ServiceError(Exception):
    status = 400


class ValidationError(ServiceError):
    status = 422

    def __init__(self, errors):
        super().__init__("Verifique os campos informados.")
        self.errors = errors


class ConflictError(ServiceError):
    status = 409


class NotFoundError(ServiceError):
    status = 404


# ----------------------------------------------------------------- utilitários
def to_decimal(value):
    """Converte '1.234,56', '1234.56' ou número em Decimal (ValueError se inválido)."""
    if isinstance(value, Decimal):
        d = value
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        d = Decimal(str(value))
    else:
        s = str(value if value is not None else "").replace("R$", "").replace(" ", "").strip()
        if not s:
            raise ValueError("vazio")
        if "," in s:                      # formato brasileiro: ponto = milhar
            s = s.replace(".", "").replace(",", ".")
        try:
            d = Decimal(s)
        except Exception as exc:
            raise ValueError("inválido") from exc
    if not d.is_finite():
        raise ValueError("inválido")
    return d


def money(d):
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


def cents(d):
    return int(money(d) * 100)


def fmt_money(c):
    """Centavos (int) -> '1234.56'."""
    return str((Decimal(c) / 100).quantize(CENT))


def fmt_qty(q):
    return format(Decimal(q).normalize(), "f")


def _text(value, maxlen=300):
    return ("" if value is None else str(value)).strip()[:maxlen]


def _today():
    """Data de hoje (função separada para facilitar testes)."""
    return date.today()


def _parse_date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------- validação
def _validate_customer(raw, errors):
    raw = raw if isinstance(raw, dict) else {}
    c = {f: _text(raw.get(f), 200) for f in customer_model.FIELDS}
    c["address"] = _text(raw.get("address"), 300)
    c["state"] = c["state"].upper()
    if not c["name"]:
        errors.append("Informe o nome / razão social do cliente.")
    if c["document"] and len(re.sub(r"\D", "", c["document"])) not in (11, 14):
        errors.append("CPF/CNPJ inválido: informe 11 (CPF) ou 14 (CNPJ) dígitos.")
    if c["email"] and not EMAIL_RE.match(c["email"]):
        errors.append("E-mail do cliente inválido.")
    if c["state"] and not re.fullmatch(r"[A-Z]{2}", c["state"]):
        errors.append("Estado inválido: use a sigla (ex.: RS).")
    return c


def _validate_items(raw_items, errors):
    """Valida e calcula os itens. Retorna (lista de itens, subtotal Decimal)."""
    if not isinstance(raw_items, list) or not raw_items:
        errors.append("Adicione pelo menos um item ao orçamento.")
        return [], Decimal(0)

    items, subtotal = [], Decimal(0)
    for n, raw in enumerate(raw_items, 1):
        label = f"Item {n}"
        if not isinstance(raw, dict):
            errors.append(f"{label}: dados inválidos.")
            continue
        description = _text(raw.get("description"), 500)
        if not description:
            errors.append(f"{label}: informe a descrição.")

        try:
            qty = to_decimal(raw.get("quantity")).quantize(MILLI, rounding=ROUND_HALF_UP)
        except ValueError:
            qty = Decimal(0)
        if qty <= 0 or qty > MAX_QTY:
            errors.append(f"{label}: a quantidade deve ser maior que zero.")

        try:
            price = money(to_decimal(raw.get("unit_price")))
        except ValueError:
            price = Decimal(0)
        if price <= 0 or price > MAX_MONEY:
            errors.append(f"{label}: o valor unitário deve ser maior que zero.")

        discount = Decimal(0)
        if raw.get("discount") not in (None, ""):
            try:
                discount = money(to_decimal(raw.get("discount")))
            except ValueError:
                errors.append(f"{label}: desconto inválido.")
        if discount < 0:
            errors.append(f"{label}: o desconto não pode ser negativo.")

        gross = money(qty * price)
        if discount > gross:
            errors.append(f"{label}: o desconto é maior que o valor do item.")
        total = gross - discount
        subtotal += total
        items.append({
            "code": _text(raw.get("code"), 60), "description": description,
            "quantity": str(qty), "unit": _text(raw.get("unit"), 20),
            "unit_price": cents(price), "discount": cents(discount), "total": cents(total),
        })
    return items, subtotal


def build_quotation(payload):
    """Valida o payload e devolve os dados limpos e calculados (ou ValidationError)."""
    if not isinstance(payload, dict):
        raise ValidationError(["Corpo da requisição inválido."])
    errors = []

    cust = _validate_customer(payload.get("customer"), errors)

    issue = _parse_date(payload.get("issue_date"))
    expiration = _parse_date(payload.get("expiration_date"))
    if not issue:
        errors.append("Informe a data de emissão.")
    if not expiration:
        errors.append("Informe a data de validade.")
    if issue and expiration and expiration < issue:
        errors.append("A data de validade não pode ser anterior à emissão.")

    status = _text(payload.get("status") or "aberto", 20)
    if status not in config.STATUSES:
        errors.append("Status inválido.")

    items, subtotal = _validate_items(payload.get("items"), errors)

    # Desconto geral: percentual ou valor em R$
    dtype = payload.get("discount_type") or "value"
    if dtype not in ("percent", "value"):
        errors.append("Tipo de desconto geral inválido.")
        dtype = "value"
    try:
        raw_dv = payload.get("discount_value")
        dv = to_decimal(0 if raw_dv in (None, "") else raw_dv)
    except ValueError:
        errors.append("Desconto geral inválido.")
        dv = Decimal(0)
    if dv < 0:
        errors.append("O desconto geral não pode ser negativo.")
    if dtype == "percent":
        dv = dv.quantize(CENT, rounding=ROUND_HALF_UP)
        if dv > 100:
            errors.append("O desconto percentual não pode passar de 100%.")
        discount = money(subtotal * dv / 100)
    else:
        dv = money(dv)
        discount = dv
    if discount > subtotal:
        errors.append("O desconto geral é maior que o subtotal.")

    if errors:
        raise ValidationError(errors)

    return {
        "customer": cust, "issue_date": issue.isoformat(), "expiration_date": expiration.isoformat(),
        "status": status, "items": items,
        "subtotal": cents(subtotal), "discount": cents(discount),
        "discount_type": dtype, "discount_value": str(dv), "total": cents(subtotal - discount),
        "payment_terms": _text(payload.get("payment_terms"), 300),
        "delivery_time": _text(payload.get("delivery_time"), 300),
        "execution_time": _text(payload.get("execution_time"), 300),
        "warranty": _text(payload.get("warranty"), 300),
        "notes": _text(payload.get("notes"), 3000),
    }


# ----------------------------------------------------------------- serialização
def _serialize(row, items):
    return {
        "id": row["id"], "quotation_number": row["quotation_number"],
        "status": row["status"], "status_label": config.STATUSES.get(row["status"], row["status"]),
        "revision": row["revision"], "superseded_by": row["superseded_by"],
        "superseded_by_number": row["superseded_by_number"],
        "issue_date": row["issue_date"], "expiration_date": row["expiration_date"],
        "customer": {
            "id": row["customer_id"], "name": row["customer_name"], "document": row["customer_document"],
            "contact": row["customer_contact"], "phone": row["customer_phone"],
            "email": row["customer_email"], "address": row["customer_address"],
            "city": row["customer_city"], "state": row["customer_state"],
        },
        "items": [{
            "code": i["code"], "description": i["description"], "quantity": fmt_qty(i["quantity"]),
            "unit": i["unit"], "unit_price": fmt_money(i["unit_price"]),
            "discount": fmt_money(i["discount"]), "total": fmt_money(i["total"]),
        } for i in items],
        "subtotal": fmt_money(row["subtotal"]), "discount": fmt_money(row["discount"]),
        "discount_type": row["discount_type"], "discount_value": row["discount_value"],
        "total": fmt_money(row["total"]),
        "payment_terms": row["payment_terms"], "delivery_time": row["delivery_time"],
        "execution_time": row["execution_time"], "warranty": row["warranty"], "notes": row["notes"],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


def _serialize_summary(row):
    return {
        "id": row["id"], "quotation_number": row["quotation_number"],
        "issue_date": row["issue_date"], "customer_name": row["customer_name"],
        "total": fmt_money(row["total"]), "status": row["status"],
        "revision": row["revision"], "superseded": row["superseded_by"] is not None,
        "status_label": config.STATUSES.get(row["status"], row["status"]),
    }


# ----------------------------------------------------------------- casos de uso
def get_quotation(db, quotation_id):
    row = quotation_model.get(db, quotation_id)
    if not row:
        raise NotFoundError("Orçamento não encontrado.")
    return _serialize(row, item_model.list_for(db, quotation_id))


def preview_next_number(db):
    return quotation_model.next_number(db, _today())


def _resolve_customer(db, data):
    """Reaproveita cliente idêntico; se os dados mudaram, cria novo registro.

    Assim, orçamentos antigos preservam os dados que tinham quando foram emitidos.
    """
    return customer_model.find_identical(db, data) or customer_model.insert(db, data)


def create_quotation(db, payload):
    data = build_quotation(payload)
    with transaction(db):
        data["customer_id"] = _resolve_customer(db, data["customer"])
        data["quotation_number"] = quotation_model.reserve_number(db, _today())
        data["revision"] = 0
        qid = quotation_model.insert(db, data)
        item_model.insert_many(db, qid, data["items"])
    return get_quotation(db, qid)


def update_quotation(db, quotation_id, payload):
    if not quotation_model.get(db, quotation_id):
        raise NotFoundError("Orçamento não encontrado.")
    data = build_quotation(payload)
    with transaction(db):
        data["customer_id"] = _resolve_customer(db, data["customer"])
        quotation_model.update(db, quotation_id, data)   # número e created_at são preservados
        item_model.delete_for(db, quotation_id)
        item_model.insert_many(db, quotation_id, data["items"])
    return get_quotation(db, quotation_id)


def revise_quotation(db, quotation_id):
    """Cria uma revisão (cópia) do orçamento e marca o original como substituído.

    A cópia recebe o número <original>-R<n>, data de hoje, nova validade e status
    "em aberto". O original é mantido intacto no histórico.
    """
    row = quotation_model.get(db, quotation_id)
    if not row:
        raise NotFoundError("Orçamento não encontrado.")
    if row["superseded_by"]:
        raise ConflictError(
            f"O orçamento nº {row['quotation_number']} já foi revisado "
            f"(nº {row['superseded_by_number']}). Revise a versão mais recente.")
    items = item_model.list_for(db, quotation_id)
    today = _today()
    data = {c: row[c] for c in quotation_model.UPDATE_COLS}
    data.update(issue_date=today.isoformat(), status="aberto",
                expiration_date=(today + timedelta(days=config.DEFAULT_VALIDITY_DAYS)).isoformat())
    base = row["quotation_number"].split("-R")[0]
    with transaction(db):
        data["quotation_number"], data["revision"] = quotation_model.reserve_revision(db, base)
        new_id = quotation_model.insert(db, data)
        item_model.insert_many(db, new_id, items)
        quotation_model.mark_superseded(db, quotation_id, new_id)
    return get_quotation(db, new_id)


def delete_quotation(db, quotation_id):
    if not quotation_model.get(db, quotation_id):
        raise NotFoundError("Orçamento não encontrado.")
    with transaction(db):
        item_model.delete_for(db, quotation_id)   # exclusão controlada dos itens
        quotation_model.delete(db, quotation_id)


def list_quotations(db, args):
    def to_int(v, default, lo, hi):
        try:
            return max(lo, min(hi, int(v)))
        except (TypeError, ValueError):
            return default

    page = to_int(args.get("page"), 1, 1, 10**6)
    per_page = to_int(args.get("per_page"), config.PER_PAGE, 1, 100)
    status = args.get("status", "")
    filters = {
        "number": _text(args.get("number"), 30),
        "customer": _text(args.get("customer"), 100),
        "status": status if status in config.STATUSES else "",
        "date_from": args.get("date_from") if _parse_date(args.get("date_from")) else "",
        "date_to": args.get("date_to") if _parse_date(args.get("date_to")) else "",
    }
    rows, total = quotation_model.search(db, filters, page, per_page)
    pages = max(1, -(-total // per_page))
    return {"items": [_serialize_summary(r) for r in rows],
            "total": total, "page": page, "pages": pages, "per_page": per_page}


def dashboard(db):
    stats = quotation_model.stats(db)
    out = {"by_status": {}, "total_count": 0, "total_amount": 0}
    for code in config.STATUSES:
        s = stats.get(code, {"qty": 0, "amount": 0})
        out["by_status"][code] = {"label": config.STATUSES[code], "qty": s["qty"],
                                  "amount": fmt_money(s["amount"])}
        out["total_count"] += s["qty"]
        out["total_amount"] += s["amount"]
    out["total_amount"] = fmt_money(out["total_amount"])
    out["recent"] = [_serialize_summary(r) for r in quotation_model.recent(db, 5)]
    return out


def search_customers(db, term):
    return customer_model.search(db, _text(term, 100))


def create_customer(db, payload):
    errors = []
    data = _validate_customer(payload, errors)
    if errors:
        raise ValidationError(errors)
    with transaction(db):
        cid = _resolve_customer(db, data)
    return customer_model.get(db, cid)
