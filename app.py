"""Ponto de entrada: python app.py  ->  http://127.0.0.1:5000"""
import logging
import sqlite3
from datetime import datetime
from decimal import Decimal

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

import config
from database import close_db, init_db
from routes import customers, dashboard, quotations
from services.quotation_service import ServiceError


def brl(value):
    """'1234.5' -> '1.234,50'."""
    try:
        d = Decimal(str(value if value not in (None, "") else 0))
    except Exception:
        return str(value)
    return format(d, ",.2f").replace(",", "X").replace(".", ",").replace("X", ".")


def datebr(value):
    """'2026-12-01' -> '01/12/2026'."""
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return value or ""


def qty(value):
    return str(value).replace(".", ",")


def create_app(database_path=None):
    app = Flask(__name__)
    app.config["DATABASE_PATH"] = str(database_path or config.DATABASE_PATH)
    app.json.ensure_ascii = False

    init_db(app.config["DATABASE_PATH"])          # cria o banco na primeira execução
    app.teardown_appcontext(close_db)

    app.jinja_env.filters.update(brl=brl, datebr=datebr, qty=qty)
    app.context_processor(lambda: {"company": config.COMPANY, "statuses": config.STATUSES})
    for module in (dashboard, customers, quotations):
        app.register_blueprint(module.bp)

    def wants_json():
        return request.path.startswith("/api/")

    @app.errorhandler(ServiceError)
    def service_error(e):
        return jsonify(error=str(e), details=getattr(e, "errors", [])), e.status

    @app.errorhandler(HTTPException)
    def http_error(e):
        if wants_json():
            return jsonify(error=e.description, details=[]), e.code
        return render_template("error.html", code=e.code, message=e.description), e.code

    @app.errorhandler(Exception)
    def unexpected(e):
        app.logger.exception("Erro inesperado")
        msg = ("Erro ao acessar o banco de dados. Tente novamente."
               if isinstance(e, sqlite3.Error) else "Ocorreu um erro inesperado. Tente novamente.")
        if wants_json():
            return jsonify(error=msg, details=[]), 500
        return render_template("error.html", code=500, message=msg), 500

    return app


app = create_app()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(f"Sistema de Orçamentos em http://{config.HOST}:{config.PORT}  (Ctrl+C para encerrar)")
    app.run(host=config.HOST, port=config.PORT, debug=False)
