const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync('desktop/index.html', 'utf8');
assert.match(html, /<header class="topbar" inert>/);
assert.match(html, /<main inert>/);
const scripts = [...html.matchAll(/<script(?: [^>]*)?>([\s\S]*?)<\/script>/g)];
const elements = Object.fromEntries(
  ['updateGate', 'updateAction', 'updateClose', 'updateTitle', 'updateMessage',
    'desktopVersion', 'btnUpdate'].map(id => [id, {focus() {}}])
);
const topbar = {inert: true};
const main = {inert: true};
const document = {
  addEventListener() {},
  querySelector(selector) { return selector === 'main' ? main : topbar; },
  getElementById(id) { return elements[id]; }
};
const window = {};
vm.runInNewContext(scripts.at(-1)[1], {window, document, clearTimeout, setTimeout});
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
