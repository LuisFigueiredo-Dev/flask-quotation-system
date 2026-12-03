"""Páginas e API REST (JSON) de orçamentos."""
from datetime import date, timedelta

from flask import Blueprint, current_app, jsonify, render_template, request

import config
from database import get_db
from services import quotation_service as service

bp = Blueprint("quotations", __name__)


# ------------------------------------------------------------------ páginas
@bp.get("/orcamentos")
def page_list():
    return render_template("quotations.html")


@bp.get("/orcamentos/novo")
def page_new():
    today = date.today()
    return render_template("quotation_form.html", quotation_id=None, today=today.isoformat(),
                           validity=(today + timedelta(days=config.DEFAULT_VALIDITY_DAYS)).isoformat())


@bp.get("/orcamentos/<int:quotation_id>/editar")
def page_edit(quotation_id):
    service.get_quotation(get_db(), quotation_id)      # 404 se não existir
    return render_template("quotation_form.html", quotation_id=quotation_id, today="", validity="")


@bp.get("/orcamentos/<int:quotation_id>/visualizar")
def page_view(quotation_id):
    return render_template("quotation_print.html", q=service.get_quotation(get_db(), quotation_id), auto=False)


@bp.get("/orcamentos/<int:quotation_id>/imprimir")
def page_print(quotation_id):
    return render_template("quotation_print.html", q=service.get_quotation(get_db(), quotation_id), auto=True)


# ------------------------------------------------------------------ API
@bp.get("/api/quotations")
def api_list():
    return jsonify(service.list_quotations(get_db(), request.args))


@bp.get("/api/quotations/next-number")
def api_next_number():
    return jsonify({"number": service.preview_next_number(get_db())})


@bp.get("/api/quotations/<int:quotation_id>")
def api_get(quotation_id):
    return jsonify(service.get_quotation(get_db(), quotation_id))


@bp.post("/api/quotations")
def api_create():
    q = service.create_quotation(get_db(), request.get_json(silent=True))
    return jsonify(q), 201


@bp.post("/api/quotations/<int:quotation_id>/revise")
def api_revise(quotation_id):
    return jsonify(service.revise_quotation(get_db(), quotation_id)), 201


@bp.put("/api/quotations/<int:quotation_id>")
def api_update(quotation_id):
    return jsonify(service.update_quotation(get_db(), quotation_id, request.get_json(silent=True)))


@bp.delete("/api/quotations/<int:quotation_id>")
def api_delete(quotation_id):
    service.delete_quotation(get_db(), quotation_id)
    return jsonify({"ok": True})
