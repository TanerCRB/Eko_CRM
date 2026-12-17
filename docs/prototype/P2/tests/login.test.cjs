const { test } = require('node:test');
const assert = require('node:assert/strict');
const { createDemoLogin, demo } = require('../src/login.js');

test('a direct link waits for both steps, then returns to the requested view', () => {
  const flow = createDemoLogin();
  assert.equal(flow.route('customers'), 'login');
  assert.equal(flow.verify(demo.code), false);
  assert.equal(flow.identify(demo.email, 'wrong'), false);
  assert.equal(flow.verify(demo.code), false);
  assert.equal(flow.identify('  ' + demo.email.toUpperCase(), demo.password), true);
  assert.equal(flow.verify('000000'), false);
  assert.equal(flow.route('customers'), 'login');
  assert.equal(flow.verify(demo.code), true);
  assert.equal(flow.route('customers'), 'customers');
  assert.equal(flow.route(''), 'today');
});

test('returning to login and signing out clear the previous step, including for browser history', () => {
  const flow = createDemoLogin();
  flow.identify(demo.email, demo.password);
  flow.reset();
  assert.equal(flow.verify(demo.code), false);
  assert.equal(flow.identify('someone@example.invalid', demo.password), false);
  flow.identify(demo.email, demo.password);
  flow.verify(demo.code);
  assert.equal(flow.route('visits'), 'visits');
  flow.reset();
  assert.equal(flow.route('visits'), 'login');
  assert.equal(flow.verify(demo.code), false);
  assert.equal(createDemoLogin().route('today'), 'login');
});
