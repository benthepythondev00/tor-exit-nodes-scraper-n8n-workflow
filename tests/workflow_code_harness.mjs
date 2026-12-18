import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'tor-exit-node-watch.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.type === 'n8n-nodes-base.code');
assert.ok(node, 'workflow must contain the Code node');
assert.equal(node.name, 'Compare exit node snapshot');
const code = node.parameters.jsCode;

const realRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);
const first = realRows.find((row) => row.ip_address === '171.25.193.25');
const second = realRows.find((row) => row.ip_address === '80.67.167.81');

const settings = {
  maxResults: 10,
  cidrFilter: '',
  watchIps: '',
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

// First run: every returned exit is new, sorted by IPv4 and stored in workflow static data.
const state = {};
let out = runCode([realRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.removed_count, 0);
assert.equal(out[0].json.watchlist_hit_count, 0);
assert.equal(out[0].json.subject, 'Tor exit node update: 5 new');
assert.equal(out[0].json.maxResults, 10);
assert.equal(out[0].json.capped, false);
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.equal(out[0].json.changes.length, 5);
assert.equal(out[0].json.changes[0].ip_address, '80.67.167.81');
assert.equal(out[0].json.changes[0].change_type, 'new');
assert.equal(out[0].json.changes[0].source, 'Tor Project Exit List');
assert.equal(out[0].json.changes[0].watchlisted, false);
assert.ok(out[0].json.digest.includes('80.67.167.81 (new)'));
assert.ok(out[0].json.digest.includes('source Tor Project Exit List'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/tor-exit-nodes-scraper'));
assert.equal(Object.keys(state.torExitNodesSeen).length, 5);
assert.equal(state.torExitNodesSeen['171.25.193.25'].source, 'Tor Project Exit List');
assert.ok(state.torExitNodesSeen['171.25.193.25'].first_seen);
assert.ok(state.torExitNodesSeen['171.25.193.25'].last_seen);

// Second run with the same rows returns no items, so Slack and Sheets are skipped.
assert.deepEqual(runCode([realRows], state), []);
assert.equal(Object.keys(state.torExitNodesSeen).length, 5);

// A new IP appears: only that IP is reported.
const newExit = {
  ip_address: '203.0.113.10',
  source: 'Tor Project Exit List',
  scraped_at: '2026-12-19T08:00:00+00:00',
};
out = runCode([[...realRows, newExit]], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.new_count, 1);
assert.equal(out[0].json.subject, 'Tor exit node update: 1 new');
assert.equal(out[0].json.changes[0].ip_address, '203.0.113.10');
assert.ok(out[0].json.digest.includes('203.0.113.10 (new)'));

// Removed exits are reported on a complete result and reported as new if they return later.
const removalState = {};
assert.equal(runCode([[first, second]], removalState)[0].json.count, 2);
out = runCode([[first]], removalState);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.removed_count, 1);
assert.equal(out[0].json.subject, 'Tor exit node update: 1 removed');
assert.equal(out[0].json.changes[0].change_type, 'removed');
assert.equal(out[0].json.changes[0].ip_address, '80.67.167.81');
assert.ok(out[0].json.digest.includes('80.67.167.81 (removed)'));
assert.ok(!('80.67.167.81' in removalState.torExitNodesSeen));
out = runCode([[first, second]], removalState);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.changes[0].ip_address, '80.67.167.81');
assert.equal(out[0].json.changes[0].change_type, 'new');

// A capped run (rows == maxResults) and an empty run never report removals.
const cappedState = {};
runCode([[first, second]], cappedState);
assert.deepEqual(runCode([[first]], cappedState, { ...settings, maxResults: 1 }), []);
assert.ok('80.67.167.81' in cappedState.torExitNodesSeen);
assert.deepEqual(runCode([[]], cappedState), []);
assert.ok('80.67.167.81' in cappedState.torExitNodesSeen);

// Empty-result markers and malformed rows are ignored.
const markerState = {};
assert.deepEqual(runCode([[{ status: 'no_results' }]], markerState), []);
assert.deepEqual(runCode([[{ ip_address: '', source: 'x' }, { ip_address: '999.1.1.1', source: 'x' }]], markerState), []);
assert.deepEqual(markerState.torExitNodesSeen || {}, {});

// CIDR and prefix filters apply before dedupe and keep filtered rows in state.
const filterState = {};
out = runCode([realRows], filterState, { ...settings, cidrFilter: '192.42.' });
assert.equal(out[0].json.count, 2);
assert.deepEqual(
  out[0].json.changes.map((row) => row.ip_address),
  ['192.42.116.44', '192.42.116.99']
);
assert.deepEqual(Object.keys(filterState.torExitNodesSeen).sort(), ['192.42.116.44', '192.42.116.99']);
const filterSafe = {};
runCode([realRows], filterSafe);
assert.deepEqual(runCode([realRows], filterSafe, { ...settings, cidrFilter: '171.25.193.0/24' }), []);
assert.equal(Object.keys(filterSafe.torExitNodesSeen).length, 5);
out = runCode([realRows], {}, { ...settings, cidrFilter: '0.0.0.0/0' });
assert.equal(out[0].json.count, 5);
out = runCode([realRows], {}, { ...settings, cidrFilter: '80.67.167.81' });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.changes[0].ip_address, '80.67.167.81');
assert.throws(() => runCode([realRows], {}, { ...settings, cidrFilter: '185.220.101.0/33' }), /cidrFilter/);

// Watchlist hits are reported even when nothing changed, and mark matching rows.
const watchState = {};
out = runCode([realRows], watchState, { ...settings, watchIps: '171.25.193.25, 8.8.8.8' });
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.watchlist_hit_count, 1);
assert.equal(out[0].json.subject, 'Tor exit node update: 5 new');
assert.deepEqual(out[0].json.watchlist_hits, ['171.25.193.25']);
assert.equal(out[0].json.changes.find((row) => row.ip_address === '171.25.193.25').watchlisted, true);
assert.equal(out[0].json.changes.find((row) => row.ip_address === '80.67.167.81').watchlisted, false);
assert.ok(out[0].json.digest.includes('WATCHLIST HIT'));
assert.ok(out[0].json.digest.includes('Watchlist hits (1): 171.25.193.25'));
out = runCode([realRows], watchState, { ...settings, watchIps: '171.25.193.25, 8.8.8.8' });
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 0);
assert.equal(out[0].json.watchlist_hit_count, 1);
assert.equal(out[0].json.subject, 'Tor exit node watchlist hit: 1 active');
assert.deepEqual(out[0].json.changes, []);
assert.ok(out[0].json.digest.includes('Watchlist hits (1): 171.25.193.25'));
assert.throws(() => runCode([realRows], {}, { ...settings, watchIps: '8.8.8' }), /watchIps/);

// Mixed changes report accurate counts in the subject with new rows before removed rows.
const mixedState = {};
runCode([[first, second]], mixedState);
out = runCode([[first, newExit]], mixedState, { ...settings, maxResults: 10 });
assert.equal(out[0].json.count, 2);
assert.equal(out[0].json.new_count, 1);
assert.equal(out[0].json.removed_count, 1);
assert.equal(out[0].json.subject, 'Tor exit node update: 1 new, 1 removed');
assert.deepEqual(out[0].json.changes.map((row) => row.change_type), ['new', 'removed']);

console.log('workflow code harness: all checks passed');
