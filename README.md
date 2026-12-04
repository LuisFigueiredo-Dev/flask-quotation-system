# 📋 Sistema Web de Orçamentos

![Python](https://shields.io)
![Flask](https://shields.io)
![SQLite](https://shields.io)
![Windows](https://shields.io)


Sistema web local para geração, controle e versionamento de orçamentos comerciais, desenvolvido com **Flask**, **SQLite** e **HTML/CSS/JavaScript**.

---

## 🚀 Execução Rápida (Windows)

Dê dois cliques no arquivo **`iniciar.bat`**. Ele realiza automaticamente todo o processo:
1. Cria o ambiente virtual (`venv`).
2. Instala as dependências do projeto.
3. Inicializa o banco de dados SQLite.
4. Inicia o servidor e abre o navegador em `http://127.0.0.1:5000`.

> **Nota:** A internet é necessária apenas na **primeira** execução para baixar as bibliotecas; depois disso, o sistema funciona 100% offline. Caso atualize o `requirements.txt` no futuro, apague o arquivo `venv\.instalado` para forçar a reinstalação.

---

## 🛠️ Instalação e Execução Manual

Caso prefira rodar pelo **PowerShell** ou **Prompt de Comando**:

1. Instale o [Python 3.10+](https://www.python.org/downloads/) (lembre-se de marcar a opção **Add python.exe to PATH**).
2. No terminal, dentro da pasta do projeto, execute os comandos abaixo:

```bash
# 1. Crie o ambiente virtual
python -m venv venv

# 2. Ative o ambiente virtual
venv\Scripts\activate

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Inicialize o banco de dados (também ocorre automaticamente ao abrir o app)
python database.py

# 5. Inicie o sistema
python app.py
```

3. Acesse no navegador: **`http://127.0.0.1:5000`**

---

## ⚙️ Personalização

* **Dados da empresa:** Edite o dicionário `COMPANY` no arquivo `config.py` para alterar as informações exibidas no cabeçalho dos orçamentos.
* **Logotipo:** Substitua o arquivo `static/img/logo.png` (formato PNG, preferencialmente quadrado).
* **Regras gerais:** Validade padrão, itens por página e opções de status podem ser ajustados em `config.py`.

---

## 🖨️ Impressão e Geração de PDF

1. Na tela de consulta, clique em **Visualizar** ou **Imprimir**.
2. Na visualização do documento, clique em **Imprimir / Salvar como PDF** e selecione **"Salvar como PDF"** como destino (papel **A4**).
3. **Dica:** Para evitar que o endereço local (`127.0.0.1...`) e a numeração de página apareçam no rodapé, abra *Mais configurações* na janela de impressão e desmarque **Cabeçalhos e rodapés** (o navegador memoriza essa opção).

---

## 🧪 Testes Automatizados

Para rodar a suíte de testes do sistema, execute no terminal:

```bash
python -m unittest discover -s tests -v
```

---

## 🧠 Arquitetura e Regras de Negócio

* **Precisão Financeira:** Valores monetários são armazenados em centavos (`INTEGER`) e calculados com `Decimal` (arredondamento *metade para cima*). O frontend utiliza a mesma aritmética inteira e o backend recalcula todos os valores por segurança.
* **Numeração Inteligente:** Segue o padrão **`AAMMDDnn`** (ano, mês, dia e sequencial diário — ex: `26120201` para o 1º orçamento de 02/12/2026). O sequencial reinicia diariamente e nunca é reutilizado, mesmo após exclusões.
* **Controle de Revisões:** O botão **Revisar** cria uma cópia versionada (`<original>-R1`, `-R2`...) com data atual e nova validade. O orçamento anterior recebe o status *"Substituído"* e deixa de somar no dashboard. Se a revisão for excluída, o anterior volta a ser o vigente.
* **Integridade Histórica:** Alterar o cadastro de um cliente não modifica os dados registrados em orçamentos emitidos anteriormente.
* **Backup:** Para fazer cópia de segurança, basta copiar o arquivo `database/quotations.db`.

---

## 📸 Telas do Sistema

### Dashboard e Visão Geral
<img width="959" height="470" alt="Dashboard e Visão Geral" src="https://github.com/user-attachments/assets/de789ad3-c92d-426f-8736-c3644aba551d" />

### Consulta e Filtros
<img width="959" height="470" alt="Consulta e Filtros" src="https://github.com/user-attachments/assets/f5be628b-042f-43f1-b99e-7868c0f4b680" />

### Cadastro e Edição de Orçamento
<img width="959" height="472" alt="Cadastro e Edição de Orçamento" src="https://github.com/user-attachments/assets/10827f02-011e-4b01-be09-6a7dd18f70ce" />

### Visualização para Impressão / PDF
<img width="959" height="470" alt="Visualização para Impressão e PDF" src="https://github.com/user-attachments/assets/2b4438ba-253a-4a0d-bd64-092b335ae636" />
