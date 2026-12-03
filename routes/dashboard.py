"""Rotas do dashboard."""
from flask import Blueprint, jsonify, render_template

from database import get_db
from services import quotation_service as service

bp = Blueprint("dashboard", __name__)


@bp.get("/")
def page():
    return render_template("dashboard.html")


@bp.get("/api/dashboard")
def api_dashboard():
    return jsonify(service.dashboard(get_db()))
