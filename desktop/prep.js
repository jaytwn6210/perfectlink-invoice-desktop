(function () {
  'use strict';

  const DEFAULT_COLUMNS = ['Client', 'Product', 'Model', 'Service item', '合約原幣金額'];
  const DISPLAY_HEADERS = ['Contract No', 'Client', 'Product', 'Model', 'Service item', 'Total Amt$'];
  const HIDDEN_RESULT_HEADERS = new Set(['Number', 'Remark', 'Address']);
  const pending = new Map();
  let nextId = 1;
  let availableColumns = [];
  let result = null;
  let sourceFolder = '';
  let sourceFiles = [];
  const $ = (id) => document.getElementById(id);

  function request(method, ...args) {
    return new Promise((resolve, reject) => {
      const id = nextId++;
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error('操作逾時，請重試。'));
      }, 120000);
      pending.set(id, {resolve, reject, timer});
      window.parent.postMessage({channel: 'prep-request', id, method, args}, '*');
    });
  }
  window.addEventListener('message', (event) => {
    if (event.source !== window.parent || !event.data || event.data.channel !== 'prep-response') return;
    const item = pending.get(event.data.id);
    if (!item) return;
    clearTimeout(item.timer);
    pending.delete(event.data.id);
    item.resolve(event.data.result);
  });

  function status(id, message, error = false) {
    const element = $(id);
    element.textContent = message;
    element.classList.toggle('error', error);
  }
  function selectedColumns() {
    return Array.from($('columnList').querySelectorAll('.column-value')).map((input) => input.value.trim()).filter(Boolean);
  }
  let saveTimer = 0;
  function saveCurrentSettings() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      request('prep_save_settings', $('sourcePath').value.trim(), $('sourcePassword').value, selectedColumns())
        .catch((error) => status('sourceStatus', error.message, true));
    }, 350);
  }
  function makeColumnRow(value = '') {
    const row = document.createElement('div');
    row.className = 'column-row';
    let control;
    if (availableColumns.length) {
      control = document.createElement('select');
      const blank = document.createElement('option');
      blank.value = '';
      blank.textContent = '選擇來源欄位';
      control.append(blank);
      for (const name of availableColumns) {
        if (['Contract No', 'Number', 'Remark', 'Address'].includes(name)) continue;
        const option = document.createElement('option');
        option.value = name;
        option.textContent = name;
        control.append(option);
      }
      if (value && !availableColumns.includes(value)) {
        const missing = document.createElement('option');
        missing.value = value;
        missing.textContent = value + '（目前來源檔缺少）';
        control.append(missing);
      }
    } else {
      control = document.createElement('input');
      control.type = 'text';
      control.placeholder = '來源欄名';
    }
    control.className = 'column-value prep-input';
    control.setAttribute('aria-label', '來源欄位');
    control.value = value;
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'secondary';
    remove.textContent = '移除';
    remove.setAttribute('aria-label', '移除此來源欄位');
    remove.addEventListener('click', () => { row.remove(); saveCurrentSettings(); });
    control.addEventListener('change', saveCurrentSettings);
    if (control.tagName === 'INPUT') control.addEventListener('input', saveCurrentSettings);
    row.append(control, remove);
    $('columnList').append(row);
    if (!value) control.focus();
  }
  function renderColumns(values) {
    $('columnList').replaceChildren();
    for (const value of values) makeColumnRow(value);
  }
  function normalizeContracts(value) {
    return value.replace(/\r\n?/g, '\n')
      .replace(/[\t ,;，；]+/g, '\n')
      .replace(/([A-Za-z]\d{10})(?=[A-Za-z]\d{10})/g, '$1\n')
      .replace(/\n{2,}/g, '\n')
      .replace(/^\n+/, '');
  }
  function syncContracts(normalize = true) {
    const input = $('contracts');
    const before = input.value;
    if (normalize) {
      const normalized = normalizeContracts(before);
      if (normalized !== before) {
        const cursor = input.selectionStart;
        input.value = normalized;
        const next = normalizeContracts(before.slice(0, cursor)).length;
        input.setSelectionRange(next, next);
      }
    }
    const lines = input.value.split('\n');
    const count = new Set(lines.map((line) => line.trim()).filter(Boolean)).size;
    const longest = Math.max(11, ...lines.map((line) => line.length));
    input.style.width = 'calc(' + longest + 'ch + 32px)';
    const style = getComputedStyle(input);
    const chrome = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom) +
      parseFloat(style.borderTopWidth) + parseFloat(style.borderBottomWidth);
    input.style.height = Math.ceil(Math.max(1, lines.length) * parseFloat(style.lineHeight) + chrome) + 'px';
    $('contractCount').textContent = '目前 ' + count + ' 筆';
  }
  function renderResult(data) {
    const headers = data ? data.headers.filter((name) => !HIDDEN_RESULT_HEADERS.has(name)) : DISPLAY_HEADERS;
    const head = document.createElement('tr');
    for (const name of headers) {
      const cell = document.createElement('th');
      cell.textContent = name;
      head.append(cell);
    }
    $('resultHead').replaceChildren(head);
    const body = $('resultBody');
    body.replaceChildren();
    if (!data) {
      const row = document.createElement('tr');
      for (let i = 0; i < headers.length; i++) {
        const cell = document.createElement('td');
        cell.textContent = i === 0 ? '待擷取' : '—';
        row.append(cell);
      }
      body.append(row);
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const record of data.rows) {
      const row = document.createElement('tr');
      for (const name of headers) {
        const cell = document.createElement('td');
        cell.textContent = record[name] == null ? '' : String(record[name]);
        row.append(cell);
      }
      fragment.append(row);
    }
    body.append(fragment);
  }
  function renderSourceFiles(search = '') {
    const list = $('sourceFileList');
    const query = search.trim().toLocaleLowerCase();
    list.replaceChildren();
    const filtered = sourceFiles.filter((name) => name.toLocaleLowerCase().includes(query));
    if (!filtered.length) {
      const empty = document.createElement('div');
      empty.className = 'file-empty';
      empty.textContent = sourceFiles.length ? '沒有符合的檔案。' : '此資料夾沒有 .xlsx 檔案。';
      list.append(empty);
      return;
    }
    for (const filename of filtered) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'file-row';
      const icon = document.createElement('span');
      icon.setAttribute('aria-hidden', 'true');
      icon.textContent = '▤';
      const name = document.createElement('span');
      name.className = 'file-name';
      name.textContent = filename;
      const arrow = document.createElement('span');
      arrow.setAttribute('aria-hidden', 'true');
      arrow.textContent = '›';
      button.append(icon, name, arrow);
      button.addEventListener('click', async () => {
        try {
          const response = await request('prep_select_source', sourceFolder, filename);
          if (!response.ok) return status('sourceStatus', response.error, true);
          const selected = selectedColumns();
          $('sourcePath').value = response.path;
          availableColumns = [];
          renderColumns(selected);
          $('sourceDialog').close();
          status('sourceStatus', '已選取來源檔；只有按「讀取來源欄位」或「擷取資料」才會讀取檔案。');
          saveCurrentSettings();
        } catch (error) {
          status('sourceStatus', error.message, true);
        }
      });
      list.append(button);
    }
  }
  async function inspect() {
    const path = $('sourcePath').value.trim();
    if (!path) return status('sourceStatus', '請先選擇來源 Excel。', true);
    status('sourceStatus', '正在讀取來源欄位…');
    try {
      const response = await request('prep_inspect', path, $('sourcePassword').value, selectedColumns());
      if (!response.ok) return status('sourceStatus', response.error, true);
      const selected = selectedColumns();
      availableColumns = response.columns;
      renderColumns(selected.length ? selected : DEFAULT_COLUMNS);
      status('sourceStatus', '已讀取 ' + response.sheet_count + ' 個工作表；設定已保存。');
    } catch (error) {
      status('sourceStatus', error.message, true);
    }
  }
  $('chooseSource').addEventListener('click', async () => {
    try {
      const response = await request('prep_choose_source');
      if (!response.ok) return status('sourceStatus', response.error, true);
      if (response.cancelled) return;
      sourceFolder = response.folder;
      sourceFiles = response.files;
      $('selectedFolder').value = sourceFolder;
      $('sourceSearch').value = '';
      renderSourceFiles();
      $('sourceDialog').showModal();
      $('sourceSearch').focus();
    } catch (error) {
      status('sourceStatus', error.message, true);
    }
  });
  $('closeSourceDialog').addEventListener('click', () => $('sourceDialog').close());
  $('sourceSearch').addEventListener('input', (event) => renderSourceFiles(event.target.value));
  $('inspectSource').addEventListener('click', inspect);
  $('showPassword').addEventListener('click', () => {
    const input = $('sourcePassword');
    input.type = input.type === 'password' ? 'text' : 'password';
    $('showPassword').textContent = input.type === 'password' ? '顯示密碼' : '隱藏密碼';
  });
  $('addColumn').addEventListener('click', () => makeColumnRow());
  $('sourcePassword').addEventListener('change', saveCurrentSettings);
  $('sourcePassword').addEventListener('input', saveCurrentSettings);
  $('contracts').addEventListener('input', (event) => syncContracts(!event.isComposing));
  $('contracts').addEventListener('compositionend', () => syncContracts());
  $('extract').addEventListener('click', async () => {
    status('extractStatus', '正在擷取…');
    $('extract').disabled = true;
    try {
      const response = await request(
        'prep_extract', $('sourcePath').value.trim(), $('sourcePassword').value,
        selectedColumns(), $('contracts').value
      );
      if (!response.ok) return status('extractStatus', response.error + ' 原有有效結果仍保留。', true);
      result = response;
      renderResult(response);
      $('export').disabled = false;
      const missing = response.not_found.length ? '；未找到：' + response.not_found.join('、') : '';
      status('extractStatus', '找到 ' + response.matched_contracts + ' 個合約，共 ' + response.rows.length + ' 列' + missing);
    } catch (error) {
      status('extractStatus', error.message + ' 原有有效結果仍保留。', true);
    } finally {
      $('extract').disabled = false;
    }
  });
  $('export').addEventListener('click', async () => {
    if (!result) return;
    status('exportStatus', '正在準備 Excel…');
    try {
      const response = await request('prep_export');
      if (!response.ok) return status('exportStatus', response.error, true);
      if (response.cancelled) return status('exportStatus', '已取消匯出。');
      status(
        'exportStatus',
        '已匯出：' + response.path + '。' +
        (response.open_error || '已自動開啟檔案。') +
        ' 可切換到請款作業並匯入該檔案。',
        Boolean(response.open_error)
      );
    } catch (error) {
      status('exportStatus', error.message, true);
    }
  });
  // Shared 1000 ms delayed focus behavior for editable setup fields.
  const AUTO_ADVANCE_MS = 1000;
  let focusTimer = 0;
  let composing = false;
  function editableFields() {
    return Array.from(document.querySelectorAll('.prep-input')).filter((field) =>
      !field.disabled && !field.readOnly && !field.hidden &&
      field.getClientRects().length && field.dataset.noAutoAdvance !== 'true'
    );
  }
  function stopFocusTimer() { clearTimeout(focusTimer); focusTimer = 0; }
  function moveFocus(field, direction) {
    const fields = editableFields();
    const next = fields[fields.indexOf(field) + direction];
    if (!next) return false;
    next.focus();
    if (next.value && typeof next.select === 'function') next.select();
    return true;
  }
  function scheduleFocus(field) {
    stopFocusTimer();
    if (composing || !editableFields().includes(field) || !String(field.value).trim() || !field.checkValidity()) return;
    focusTimer = setTimeout(() => {
      focusTimer = 0;
      if (document.activeElement === field && !composing && String(field.value).trim() && field.checkValidity()) {
        moveFocus(field, 1);
      }
    }, AUTO_ADVANCE_MS);
  }
  document.addEventListener('focusin', stopFocusTimer);
  document.addEventListener('compositionstart', () => { composing = true; stopFocusTimer(); });
  document.addEventListener('compositionend', (event) => { composing = false; scheduleFocus(event.target); });
  document.addEventListener('input', (event) => {
    if (!event.isComposing && !composing) scheduleFocus(event.target);
  });
  document.addEventListener('change', (event) => {
    if (event.target.matches('select.prep-input')) scheduleFocus(event.target);
  });
  document.addEventListener('keydown', (event) => {
    if (!editableFields().includes(event.target) || composing || event.isComposing) return;
    if (event.key === 'Enter' || event.key === 'Tab') {
      stopFocusTimer();
      if (moveFocus(event.target, event.shiftKey ? -1 : 1)) event.preventDefault();
    }
  });

  renderColumns(DEFAULT_COLUMNS);
  renderResult(null);
  syncContracts();
  request('prep_get_settings').then((settings) => {
    if (!settings.ok) return;
    $('sourcePath').value = settings.source_path || '';
    $('sourcePassword').value = settings.password || '';
    renderColumns(settings.columns || DEFAULT_COLUMNS);
    if (settings.source_path) status('sourceStatus', '已帶入上次來源檔；按「讀取來源欄位」或「擷取資料」才會讀取檔案。');
  }).catch((error) => status('sourceStatus', error.message, true));
})();
