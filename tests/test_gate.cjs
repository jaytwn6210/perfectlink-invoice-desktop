const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync('desktop/index.html', 'utf8');
assert.match(html, /<header class="topbar" inert>/);
assert.match(html, /<main inert>/);
const scripts = [...html.matchAll(/<script(?: [^>]*)?>([\s\S]*?)<\/script>/g)];
const elements = Object.fromEntries(
  ['updateGate', 'updateAction', 'updateClose', 'updateTitle', 'updateMessage',
    'desktopVersion', 'latestVersion', 'btnUpdate', 'updateProgress', 'updatePhase', 'updatePercent',
    'updateFill', 'updateBar', 'updateBytes', 'updateSpeed', 'updateEta',
    'workflowTabs', 'prepView'].map(id => [id, {
      focus() {},
      style: {},
      dataset: {},
      setAttribute(name, value) { this[name] = value; },
      addEventListener(name, handler) { if (name === 'click') this.click = handler; }
    }])
);
const topbar = {inert: true};
const main = {inert: true};
const document = {
  addEventListener() {},
  querySelector(selector) { return selector === 'main' ? main : topbar; },
  getElementById(id) { return elements[id]; }
};
let updateCalls = 0;
let closeCalls = 0;
let checkCalls = 0;
const windowEvents = {};
const window = {
  addEventListener(name, handler) { windowEvents[name] = handler; },
  pywebview: {api: {
    update_or_retry() { updateCalls++; },
    close_app() { closeCalls++; },
    check_updates() { checkCalls++; }
  }}
};
vm.runInNewContext(scripts.at(-1)[1], {window, document, clearTimeout, setTimeout});
assert.equal(typeof windowEvents.pywebviewready, 'function');
windowEvents.pywebviewready();
elements.updateAction.click();
elements.updateClose.click();
elements.btnUpdate.click();
assert.equal(updateCalls, 1, '立即更新應呼叫 Python API');
assert.equal(closeCalls, 1);
assert.equal(checkCalls, 1);
function state(name, expectedLocked) {
  window.setDesktopUpdateStatus({state: name, message: name, version: '1.0.2', latest_version: name === 'available' ? '1.0.3' : name === 'current' ? '1.0.2' : null});
  assert.equal(main.inert, expectedLocked, name);
  assert.equal(topbar.inert, expectedLocked, name);
  assert.equal(elements.workflowTabs.inert, expectedLocked, name);
  assert.equal(elements.prepView.inert, expectedLocked, name);
  assert.equal(elements.updateGate.hidden, !expectedLocked, name);
}
state('checking', true);
state('available', true);
assert.equal(elements.latestVersion.textContent, '最新版本：v1.0.3');
state('error', true);
state('downloading', true);
assert.equal(elements.updateProgress.hidden, false);
assert.equal(elements.updateAction.hidden, true);
window.setDesktopDownloadProgress({downloaded_bytes: 5242880, total_bytes: 10485760, speed_bps: 1048576, eta_seconds: 5});
assert.equal(elements.updatePercent.textContent, '50.0%');
assert.equal(elements.updateFill.style.width, '50%');
assert.equal(elements.updateBytes.textContent, '5.0 MiB／10.0 MiB');
assert.equal(elements.updateSpeed.textContent, '1.0 MiB/秒');
assert.equal(elements.updateEta.textContent, '5 秒');
window.setDesktopDownloadProgress({downloaded_bytes: 10485759, total_bytes: 10485760, speed_bps: 1048576, eta_seconds: 1});
assert.equal(elements.updatePercent.textContent, '99.9%');
state('verifying', true);
assert.equal(elements.updateProgress.hidden, false);
assert.equal(elements.updatePhase.textContent, '正在驗證檔案');
state('applying', true);
assert.equal(elements.updatePhase.textContent, '正在安裝更新');
state('portable', true);
state('current', false);
assert.equal(elements.latestVersion.textContent, '最新版本：v1.0.2');
assert.equal(elements.updateProgress.hidden, true);
console.log('Mandatory update gate states OK');
