/* Utilitários globais (App) e telas Dashboard / Consulta. */
const App = (() => {
  const $ = (s, r = document) => r.querySelector(s);
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const brl = (v) => Number(v || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  const dateBR = (iso) => (iso ? iso.slice(0, 10).split('-').reverse().join('/') : '');
  const badge = (status, label) => `<span class="badge badge-${esc(status)}">${esc(label)}</span>`;

  /** Chamada à API JSON; lança Error com .details (lista) quando falha. */
  async function api(url, options = {}) {
    const opts = { headers: { Accept: 'application/json' }, ...options };
    if (opts.body && typeof opts.body !== 'string') {
      opts.body = JSON.stringify(opts.body);
      opts.headers['Content-Type'] = 'application/json';
    }
    let res;
    try { res = await fetch(url, opts); }
    catch (e) { const err = new Error('Não foi possível conectar ao servidor. Verifique se o sistema está em execução.'); err.details = []; throw err; }
    let data = null;
    try { data = await res.json(); } catch (e) { /* resposta sem corpo */ }
    if (!res.ok) {
      const err = new Error((data && data.error) || 'Erro ao processar a solicitação.');
      err.details = (data && data.details) || [];
      throw err;
    }
    return data;
  }

  function toast(message, type = 'info') {
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = message;
    $('#toasts').appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  /** Diálogo de confirmação; resolve true/false. */
  function confirmDialog(title, message, okLabel = 'Confirmar') {
    return new Promise((resolve) => {
      const dlg = $('#confirmDlg');
      $('#confirmTitle').textContent = title;
      $('#confirmMsg').textContent = message;
      $('#confirmYes').textContent = okLabel;
      const done = (v) => { dlg.close(); $('#confirmYes').onclick = $('#confirmNo').onclick = null; resolve(v); };
      $('#confirmYes').onclick = () => done(true);
      $('#confirmNo').onclick = () => done(false);
      dlg.oncancel = (e) => { e.preventDefault(); done(false); };
      dlg.showModal();
    });
  }

  /** Mensagem exibida após redirecionamento (ex.: "Orçamento salvo"). */
  const flash = (msg, type = 'success') => sessionStorage.setItem('flash', JSON.stringify({ msg, type }));

  const icon = (n) => `<svg class="ic" aria-hidden="true"><use href="#i-${n}"/></svg>`;

  function rowHtml(q) {
    return `<tr>
      <td data-label="Número"><strong>${esc(q.quotation_number)}</strong></td>
      <td data-label="Data">${dateBR(q.issue_date)}</td>
      <td data-label="Cliente">${esc(q.customer_name)}</td>
      <td data-label="Valor total" class="num">${brl(q.total)}</td>
      <td data-label="Status">${q.superseded ? '<span class="badge badge-sub">Substituído</span>' : badge(q.status, q.status_label)}</td>
      <td class="actions">
        <a class="icon-btn" title="Visualizar" href="/orcamentos/${q.id}/visualizar" target="_blank" rel="noopener">${icon('eye')}</a>
        <a class="icon-btn" title="Imprimir" href="/orcamentos/${q.id}/imprimir" target="_blank" rel="noopener">${icon('printer')}</a>
        ${q.superseded ? '' : `<button class="icon-btn" type="button" title="Revisar (criar nova versão)" data-revise="${q.id}" data-num="${esc(q.quotation_number)}">${icon('copy')}</button>`}
        <a class="icon-btn" title="Editar" href="/orcamentos/${q.id}/editar">${icon('edit')}</a>
        <button class="icon-btn danger" type="button" title="Excluir" data-del="${q.id}" data-num="${esc(q.quotation_number)}">${icon('trash')}</button>
      </td></tr>`;
  }

  // ---------------------------------------------------------------- Dashboard
  async function initDashboard() {
    try {
      const d = await api('/api/dashboard');
      $('#kpi-total').textContent = d.total_count;
      $('#kpi-amount').textContent = brl(d.total_amount);
      for (const [code, s] of Object.entries(d.by_status)) {
        $(`#kpi-${code}`).textContent = s.qty;
        $(`#kpi-${code}-sub`).textContent = brl(s.amount);
      }
      $('#recentBody').innerHTML = d.recent.length
        ? d.recent.map(rowHtml).join('')
        : '<tr><td colspan="6" class="muted center">Nenhum orçamento cadastrado ainda.</td></tr>';
      bindDelete(initDashboard);
    } catch (e) { toast(e.message, 'error'); }
  }

  // ---------------------------------------------------------------- Consulta
  function initList() {
    const form = $('#filters'), body = $('#listBody'), pager = $('#pager');
    let page = 1;

    async function load() {
      const p = new URLSearchParams();
      new FormData(form).forEach((v, k) => { if (String(v).trim()) p.set(k, String(v).trim()); });
      p.set('page', page);
      try {
        const d = await api('/api/quotations?' + p);
        page = d.page;
        body.innerHTML = d.items.length ? d.items.map(rowHtml).join('')
          : '<tr><td colspan="6" class="muted center">Nenhum orçamento encontrado.</td></tr>';
        renderPager(d);
      } catch (e) { toast(e.message, 'error'); }
    }

    function renderPager(d) {
      if (!d.total) { pager.innerHTML = ''; return; }
      const from = (d.page - 1) * d.per_page + 1, to = Math.min(d.total, d.page * d.per_page);
      const nums = [];
      for (let i = Math.max(1, d.page - 2); i <= Math.min(d.pages, d.page + 2); i++) {
        nums.push(`<button type="button" data-page="${i}" class="${i === d.page ? 'current' : ''}">${i}</button>`);
      }
      pager.innerHTML = `<span>Mostrando ${from}–${to} de ${d.total}</span>
        <div class="pages"><button type="button" data-page="${d.page - 1}" ${d.page <= 1 ? 'disabled' : ''}>‹</button>${nums.join('')}
        <button type="button" data-page="${d.page + 1}" ${d.page >= d.pages ? 'disabled' : ''}>›</button></div>`;
    }

    form.addEventListener('submit', (e) => { e.preventDefault(); page = 1; load(); });
    $('#clearFilters').addEventListener('click', () => { form.reset(); page = 1; load(); });
    pager.addEventListener('click', (e) => {
      const b = e.target.closest('button[data-page]');
      if (b && !b.disabled) { page = Number(b.dataset.page); load(); }
    });
    bindDelete(load);
    load();
  }

  /** Excluir e Revisar (delegação de eventos; sempre com confirmação). */
  function bindDelete(reload) {
    if (document.body.dataset.delBound) return;
    document.body.dataset.delBound = '1';
    document.addEventListener('click', async (e) => {
      const del = e.target.closest('[data-del]');
      const rev = e.target.closest('[data-revise]');
      if (del) {
        const ok = await confirmDialog('Excluir orçamento',
          `Deseja realmente excluir o orçamento nº ${del.dataset.num}? Esta ação não pode ser desfeita.`, 'Excluir');
        if (!ok) return;
        try {
          await api(`/api/quotations/${del.dataset.del}`, { method: 'DELETE' });
          toast('Orçamento excluído com sucesso.', 'success');
          reload();
        } catch (err) { toast(err.message, 'error'); }
      } else if (rev) {
        const ok = await confirmDialog('Revisar orçamento',
          `Criar uma revisão do orçamento nº ${rev.dataset.num}? Uma cópia será criada para você alterar e o original será mantido, marcado como "Substituído".`, 'Criar revisão');
        if (!ok) return;
        try {
          const n = await api(`/api/quotations/${rev.dataset.revise}/revise`, { method: 'POST' });
          flash(`Revisão nº ${n.quotation_number} criada. Ajuste o que for necessário e salve.`);
          window.location.href = `/orcamentos/${n.id}/editar`;
        } catch (err) { toast(err.message, 'error'); }
      }
    });
  }

  // ---------------------------------------------------------------- Inicialização
  document.addEventListener('DOMContentLoaded', () => {
    const sidebar = $('#sidebar'), backdrop = $('#backdrop');
    const toggle = (open) => { sidebar.classList.toggle('open', open); backdrop.classList.toggle('show', open); };
    $('#menuBtn').addEventListener('click', () => toggle(!sidebar.classList.contains('open')));
    backdrop.addEventListener('click', () => toggle(false));

    const f = sessionStorage.getItem('flash');
    if (f) { sessionStorage.removeItem('flash'); const { msg, type } = JSON.parse(f); toast(msg, type); }

    const page = document.body.dataset.page;
    if (page === 'dashboard') initDashboard();
    if (page === 'list') initList();
  });

  return { $, esc, brl, api, toast, confirmDialog, flash };
})();
