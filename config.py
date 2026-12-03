"""Configurações centrais do sistema de orçamentos.

Edite o dicionário COMPANY para que o cabeçalho do orçamento impresso
mostre os dados reais da sua empresa. O logotipo fica em static/img/logo.png
(basta substituir o arquivo por outro PNG, mantendo o mesmo nome).
"""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Banco SQLite (criado automaticamente na primeira execução)
DATABASE_PATH = BASE_DIR / "database" / "quotations.db"

HOST = "127.0.0.1"
PORT = 5000

PER_PAGE = 10               # registros por página na consulta
DEFAULT_VALIDITY_DAYS = 15  # validade sugerida para novos orçamentos

# Dados da empresa emitente (aparecem no documento impresso)
COMPANY = {
    "name": "Sua Empresa Ltda",
    "document": "00.000.000/0001-00",
    "address": "Rua Exemplo, 123 - Centro - Cidade/UF - CEP 00000-000",
    "phone": "(00) 0000-0000",
    "email": "contato@suaempresa.com.br",
}

# Status possíveis: código gravado no banco -> rótulo exibido
STATUSES = {
    "aberto": "Em aberto",
    "aprovado": "Aprovado",
    "rejeitado": "Rejeitado",
}
