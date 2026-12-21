(function () {
  'use strict';

  const prepTab = document.getElementById('tabPrep');
  const invoiceTab = document.getElementById('tabInvoice');
  const frame = document.getElementById('prepFrame');
  const allowed = new Set([
    'prep_get_settings', 'prep_save_settings', 'prep_choose_source', 'prep_select_source', 'prep_inspect',
    'prep_extract', 'prep_export'
  ]);

  function showPage(page) {
    document.body.dataset.page = page;
    prepTab.setAttribute('aria-selected', String(page === 'prep'));
    invoiceTab.setAttribute('aria-selected', String(page === 'invoice'));
    if (page === 'invoice') {
      requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));
    }
  }
  prepTab.addEventListener('click', () => showPage('prep'));
  invoiceTab.addEventListener('click', () => showPage('invoice'));

  function waitForApi() {
    return new Promise((resolve, reject) => {
      const started = Date.now();
      function check() {
        if (window.pywebview && window.pywebview.api) {
          resolve(window.pywebview.api);
        } else if (Date.now() - started > 15000) {
          reject(new Error('桌面程式尚未就緒。'));
        } else {
          setTimeout(check, 100);
        }
      }
      check();
    });
  }

  window.addEventListener('message', async (event) => {
    if (event.source !== frame.contentWindow || !event.data) return;
    const message = event.data;
    if (message.channel !== 'prep-request' || !allowed.has(message.method)) return;
    let result;
    try {
      const api = await waitForApi();
      result = await api[message.method](...(Array.isArray(message.args) ? message.args : []));
    } catch (error) {
      result = {ok: false, error: error.message || '操作失敗。'};
    }
    frame.contentWindow.postMessage({channel: 'prep-response', id: message.id, result}, '*');
  });
})();
