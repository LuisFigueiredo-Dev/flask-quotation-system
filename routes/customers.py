"""API de clientes (busca para autocompletar e cadastro)."""
from flask import Blueprint, jsonify, request

from database import get_db
from services import quotation_service as service

bp = Blueprint("customers", __name__)


@bp.get("/api/customers")
def api_search():
    return jsonify(service.search_customers(get_db(), request.args.get("q", "")))


@bp.post("/api/customers")
def api_create():
    customer = service.create_customer(get_db(), request.get_json(silent=True))
    return jsonify(customer), 201
