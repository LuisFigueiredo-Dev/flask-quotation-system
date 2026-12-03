/* Formulário de orçamento: itens dinâmicos, cálculos e envio para a API.
 * Todos os cálculos usam inteiros (centavos / milésimos) para evitar erros de ponto flutuante;
 * o backend repete os mesmos cálculos e é a fonte da verdade. */
(() => {
  const form = document.getElementById('quotationForm');
  if (!form) return;
  const { $, esc, brl, api, toast, flash } = App;
  const qid = form.dataset.id;
  const body = $('#itemsBody');

  // ------------------------------------------------------------ números
  /** "1.234,56" / "1234.56" -> inteiro escalado (scale casas), arredondando metade para cima. null se inválido. */
  function scaled(str, scale) {
    let s = String(str ?? '').trim().replace(/R\$|\s/g, '');
    if (!s) return null;
    if (s.includes(',')) s = s.replace(/\./g, '').replace(',', '.');
    const m = /^(-?)(\d*)\.?(\d*)$/.exec(s);
    if (!m || (m[2] === '' && m[3] === '')) return null;
    let frac = m[3], round = 0;
    if (frac.length > scale) { round = frac.charCodeAt(scale) >= 53 ? 1 : 0; frac = frac.slice(0, scale); }
    const v = Number((m[2] || '0') + frac.padEnd(scale, '0')) + round;
    return m[1] ? -v : v;
  }
  const cents = (c) => brl(c / 100);
  const toInput = (s) => String(s ?? '').replace('.', ',');

  // ------------------------------------------------------------ itens
  function addRow(item = {}) {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td data-label="Código" class="col-code"><input type="text" data-f="code" maxlength="60" value="${esc(item.code)}"></td>
      <td data-label="Descrição *"><input type="text" data-f="description" maxlength="500" value="${esc(item.description)}"></td>
      <td data-label="Qtd. *" class="col-qty"><input type="text" data-f="quantity" inputmode="decimal" value="${esc(toInput(item.quantity ?? '1'))}"></td>
      <td data-label="Un." class="col-unit"><input type="text" data-f="unit" list="unitList" maxlength="20" value="${esc(item.unit ?? 'un')}"></td>
      <td data-label="Valor unit. *" class="col-money"><input type="text" data-f="unit_price" inputmode="decimal" placeholder="0,00" value="${esc(toInput(item.unit_price))}"></td>
      <td data-label="Desconto" class="col-money"><input type="text" data-f="discount" inputmode="decimal" placeholder="0,00" value="${esc(item.discount && item.discount !== '0.00' ? toInput(item.discount) : '')}"></td>
      <td data-label="Total" class="col-total">R$ 0,00</td>
      <td class="actions"><button type="button" class="icon-btn danger" data-remove title="Remover item"><svg class="ic"><use href="#i-trash"/></svg></button></td>`;
    body.appendChild(tr);
    recalc();
    return tr;
  }

  function removeRow(tr) {
    tr.remove();
    if (!body.children.length) addRow();      // sempre mantém ao menos uma linha
    recalc();
  }

  const field = (tr, f) => tr.querySelector(`[data-f="${f}"]`).value;

  /** Recalcula linhas e totais. Retorna { subtotal, discount, total }. */
  function recalc() {
    let subtotal = 0;
    for (const tr of body.children) {
      const q = scaled(field(tr, 'quantity'), 3), p = scaled(field(tr, 'unit_price'), 2);
      const d = scaled(field(tr, 'discount'), 2) || 0;
      let total = 0, bad = false;
      if (q > 0 && p > 0) {
        total = Math.floor((q * p + 500) / 1000) - d;        // qtd × preço, metade para cima, menos desconto
        if (total < 0 || d < 0) { bad = true; total = 0; }
      }
      tr.classList.toggle('row-error', bad);
      tr.querySelector('.col-total').textContent = cents(total);
      subtotal += total;
    }
    const type = $('#discount_type').value;
    const dv = Math.max(0, scaled($('#discount_value').value, 2) || 0);
    let discount = type === 'percent' ? Math.floor((subtotal * dv + 5000) / 10000) : dv;
    const over = discount > subtotal;
    $('#discount_value').classList.toggle('invalid', over || (type === 'percent' && dv > 10000));
    if (over) discount = subtotal;
    const total = subtotal - discount;
    $('#t_subtotal').textContent = cents(subtotal);
    $('#t_discount').textContent = '− ' + cents(discount);
    $('#t_total').textContent = cents(total);
    return { subtotal, discount, total };
  }

  // ------------------------------------------------------------ máscaras
  function maskDoc(v) {
    const d = v.replace(/\D/g, '').slice(0, 14);
    if (d.length <= 11) {
      return d.replace(/(\d{3})(\d)/, '$1.$2').replace(/(\d{3})(\d)/, '$1.$2').replace(/(\d{3})(\d{1,2})$/, '$1-$2');
    }
    return d.replace(/^(\d{2})(\d)/, '$1.$2').replace(/^(\d{2})\.(\d{3})(\d)/, '$1.$2.$3')
      .replace(/\.(\d{3})(\d)/, '.$1/$2').replace(/(\d{4})(\d)/, '$1-$2');
  }
  function maskPhone(v) {
    const d = v.replace(/\D/g, '').slice(0, 11);
    if (d.length <= 2) return d;
    const r = d.slice(2), cut = d.length > 10 ? 5 : 4;
    return `(${d.slice(0, 2)}) ${r.slice(0, cut)}${r.length > cut ? '-' + r.slice(cut) : ''}`;
  }
  $('#c_document').addEventListener('input', (e) => { e.target.value = maskDoc(e.target.value); });
  $('#c_phone').addEventListener('input', (e) => { e.target.value = maskPhone(e.target.value); });

  // ------------------------------------------------------------ clientes (autocompletar)
  let found = {}, timer;
  $('#c_name').addEventListener('input', (e) => {
    clearTimeout(timer);
    const term = e.target.value.trim();
    if (term.length < 2) return;
    timer = setTimeout(async () => {
      try {
        const list = await api('/api/customers?q=' + encodeURIComponent(term));
        found = {};
        $('#customerList').innerHTML = list.map((c) => { found[c.name] = c; return `<option value="${esc(c.name)}" label="${esc(c.document)}"></option>`; }).join('');
      } catch (err) { /* autocompletar é opcional */ }
    }, 250);
  });
  $('#c_name').addEventListener('change', (e) => {
    const c = found[e.target.value];
    if (!c) return;
    $('#c_document').value = c.document; $('#c_contact').value = c.contact; $('#c_phone').value = c.phone;
    $('#c_email').value = c.email; $('#c_address').value = c.address; $('#c_city').value = c.city; $('#c_state').value = c.state;
  });

  // ------------------------------------------------------------ preencher / coletar
  function fill(q) {
    $('#quotation_number').value = q.quotation_number;
    if (q.superseded_by) toast(`Atenção: este orçamento foi substituído pela revisão nº ${q.superseded_by_number}.`, 'error');
    $('#issue_date').value = q.issue_date; $('#expiration_date').value = q.expiration_date; $('#status').value = q.status;
    const c = q.customer;
    $('#c_name').value = c.name; $('#c_document').value = c.document; $('#c_contact').value = c.contact;
    $('#c_phone').value = c.phone; $('#c_email').value = c.email; $('#c_address').value = c.address;
    $('#c_city').value = c.city; $('#c_state').value = c.state;
    body.innerHTML = '';
    q.items.forEach(addRow);
    $('#discount_type').value = q.discount_type; $('#discount_value').value = toInput(q.discount_value);
    for (const f of ['payment_terms', 'delivery_time', 'execution_time', 'warranty', 'notes']) $('#' + f).value = q[f];
    recalc();
  }

  function collect() {
    return {
      issue_date: $('#issue_date').value, expiration_date: $('#expiration_date').value, status: $('#status').value,
      customer: {
        name: $('#c_name').value, document: $('#c_document').value, contact: $('#c_contact').value,
        phone: $('#c_phone').value, email: $('#c_email').value, address: $('#c_address').value,
        city: $('#c_city').value, state: $('#c_state').value,
      },
      items: [...body.children].map((tr) => ({
        code: field(tr, 'code'), description: field(tr, 'description'), quantity: field(tr, 'quantity'),
        unit: field(tr, 'unit'), unit_price: field(tr, 'unit_price'), discount: field(tr, 'discount'),
      })),
      discount_type: $('#discount_type').value, discount_value: $('#discount_value').value || '0',
      payment_terms: $('#payment_terms').value, delivery_time: $('#delivery_time').value,
      execution_time: $('#execution_time').value, warranty: $('#warranty').value, notes: $('#notes').value,
    };
  }

  /** Validação rápida no navegador (o backend valida tudo de novo). */
  function check(p) {
    const errs = [];
    document.querySelectorAll('.invalid').forEach((el) => el.classList.remove('invalid'));
    const need = (id, msg) => { if (!$('#' + id).value.trim()) { errs.push(msg); $('#' + id).classList.add('invalid'); } };
    need('c_name', 'Informe o nome / razão social do cliente.');
    need('issue_date', 'Informe a data de emissão.');
    need('expiration_date', 'Informe a data de validade.');
    if (p.issue_date && p.expiration_date && p.expiration_date < p.issue_date) errs.push('A data de validade não pode ser anterior à emissão.');
    [...body.children].forEach((tr, i) => {
      const n = `Item ${i + 1}`;
      const mark = (f) => tr.querySelector(`[data-f="${f}"]`).classList.add('invalid');
      if (!field(tr, 'description').trim()) { errs.push(`${n}: informe a descrição.`); mark('description'); }
      if (!(scaled(field(tr, 'quantity'), 3) > 0)) { errs.push(`${n}: a quantidade deve ser maior que zero.`); mark('quantity'); }
      if (!(scaled(field(tr, 'unit_price'), 2) > 0)) { errs.push(`${n}: o valor unitário deve ser maior que zero.`); mark('unit_price'); }
      if (tr.classList.contains('row-error')) { errs.push(`${n}: desconto inválido ou maior que o valor do item.`); mark('discount'); }
    });
    return errs;
  }

  function showErrors(list) {
    const box = $('#formErrors');
    box.innerHTML = `<strong>Não foi possível salvar o orçamento:</strong><ul>${list.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>`;
    box.hidden = false;
    box.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  // ------------------------------------------------------------ eventos
  $('#addItem').addEventListener('click', () => addRow().querySelector('[data-f="description"]').focus());
  body.addEventListener('click', (e) => { const b = e.target.closest('[data-remove]'); if (b) removeRow(b.closest('tr')); });
  form.addEventListener('input', recalc);
  $('#discount_type').addEventListener('change', recalc);

  let after = 'list';
  form.querySelectorAll('button[type=submit]').forEach((b) => b.addEventListener('click', () => { after = b.dataset.after; }));

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    $('#formErrors').hidden = true;
    const payload = collect();
    const errs = check(payload);
    if (errs.length) return showErrors(errs);

    const buttons = form.querySelectorAll('button[type=submit]');
    buttons.forEach((b) => { b.disabled = true; });
    try {
      const saved = await api(qid ? `/api/quotations/${qid}` : '/api/quotations',
        { method: qid ? 'PUT' : 'POST', body: payload });
      flash(`Orçamento nº ${saved.quotation_number} ${qid ? 'atualizado' : 'criado'} com sucesso.`);
      window.location.href = after === 'view' ? `/orcamentos/${saved.id}/visualizar` : '/orcamentos';
    } catch (err) {
      showErrors(err.details && err.details.length ? err.details : [err.message]);
      buttons.forEach((b) => { b.disabled = false; });
    }
  });

  // ------------------------------------------------------------ início
  (async () => {
    try {
      if (qid) {
        fill(await api(`/api/quotations/${qid}`));
      } else {
        $('#issue_date').value = form.dataset.today;
        $('#expiration_date').value = form.dataset.validity;
        $('#quotation_number').value = (await api('/api/quotations/next-number')).number;
        addRow();
      }
    } catch (err) { toast(err.message, 'error'); if (!body.children.length) addRow(); }
  })();
})();
