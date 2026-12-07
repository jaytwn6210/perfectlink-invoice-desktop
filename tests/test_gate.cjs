const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync('desktop/index.html', 'utf8');
assert.match(html, /<header class="topbar" inert>/);
assert.match(html, /<main inert>/);
const scripts = [...html.matchAll(/<script(?: [^>]*)?>([\s\S]*?)<\/script>/g)];
const elements = Object.fromEntries(
  ['updateGate', 'updateAction', 'updateClose', 'updateTitle', 'updateMessage',
    'desktopVersion', 'btnUpdate'].map(id => [id, {
      focus() {},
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
  window.setDesktopUpdateStatus({state: name, message: name, version: '1.0.1'});
  assert.equal(main.inert, expectedLocked, name);
  assert.equal(topbar.inert, expectedLocked, name);
  assert.equal(elements.updateGate.hidden, !expectedLocked, name);
}
state('checking', true);
state('available', true);
state('error', true);
state('downloading', true);
state('applying', true);
state('portable', true);
state('current', false);
console.log('Mandatory update gate states OK');
