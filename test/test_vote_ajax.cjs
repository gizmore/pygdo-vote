const assert = require('node:assert/strict');
const fs = require('node:fs');
const { join } = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(join(__dirname, '../js/gdo8-vote.js'), 'utf8');

function page(fetch) {
  let submit;
  const csrf = {value: 'one-use'}, other = {value: 'unrelated'};
  const outcome = {textContent: 'Not rated'}, count = {textContent: '0'}, feedback = {textContent: ''};
  const button = {name: 'score', value: '3', disabled: false};
  const form = {
    action: '/downloads.vote.html', dataset: {voteFailed: 'Refresh before retrying'},
    matches: () => true,
    querySelector: () => feedback,
    closest: () => ({querySelector: selector => selector === '[data-vote-count]' ? count : outcome}),
    setAttribute() {}, removeAttribute() {},
  };
  vm.runInNewContext(source, {
    URL, URLSearchParams, fetch,
    FormData: function () { return [['id', '42'], ['csrf', csrf.value]]; },
    document: {
      baseURI: 'https://test.invalid/',
      querySelectorAll: selector => selector === '.gdt-stars' ? [] : [csrf, other],
      addEventListener: (type, handler) => { if (type === 'submit') submit = handler; },
    },
    window: {location: {origin: 'https://test.invalid'}},
  });
  return {csrf, other, outcome, count, feedback, button,
    submit: () => submit({target: form, submitter: button, preventDefault() {}})};
}

test('vote POST carries the clicked score and updates the result and shared token', async () => {
  const state = page(async (url, options) => {
    assert.equal(url.pathname, '/downloads.vote.html');
    assert.equal(options.method, 'POST');
    assert.equal(options.body.toString(), 'id=42&csrf=one-use&score=3');
    assert.equal(options.headers.Accept, 'application/json');
    return {ok: true, headers: new Headers({'Content-Type': 'application/json'}),
      json: async () => ({ok: true, score: 3.6, maximum: 4, votes: 5, csrf: 'rotated', message: 'Vote saved'})};
  });
  await state.submit();
  assert.equal(state.outcome.textContent, '3.6/4.0');
  assert.equal(state.count.textContent, '5');
  assert.equal(state.feedback.textContent, 'Vote saved');
  assert.equal(state.csrf.value, 'rotated');
  assert.equal(state.other.value, 'unrelated');
  assert.equal(state.button.disabled, false);
});

test('HTML error pages do not become inline content or rewrite the score', async () => {
  const state = page(async () => ({ok: false, headers: new Headers({'Content-Type': 'text/html'})}));
  await state.submit();
  assert.equal(state.feedback.textContent, 'Refresh before retrying');
  assert.equal(state.outcome.textContent, 'Not rated');
  assert.equal(state.button.disabled, false);
});
