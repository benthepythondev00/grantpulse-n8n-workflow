import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'grantpulse-grant-monitor.json'), 'utf8')
);
const codeNode = workflow.nodes.find((item) => item.name === 'Keep new grants and build digest');
assert.ok(codeNode, 'workflow must contain the Code node');
const code = codeNode.parameters.jsCode;
const httpNode = workflow.nodes.find((item) => item.name === 'Run GrantPulse search');
assert.ok(httpNode, 'workflow must contain the HTTP Request node');

const settings = {
  q: 'education',
  eligibility: 'nonprofit-501c3',
  category: '',
  agency: '',
  closingWithinDays: 60,
  minCeiling: 0,
  sort: 'close_date',
  limit: 25,
  minAgencyMedian: 0,
  apiKey: '',
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

// Verify the HTTP node builds a clean query string from the Set node fields.
const urlTemplate = httpNode.parameters.url;
assert.ok(urlTemplate.startsWith('={{') && urlTemplate.endsWith('}}'), 'URL must be an expression');
const buildUrl = new Function('$json', `return (${urlTemplate.slice(3, -2)});`);
assert.equal(
  buildUrl(settings),
  'https://grants.listingrail.com/api/grants?q=education&eligibility=nonprofit-501c3&closing_within_days=60&sort=close_date&limit=25'
);
const richUrl = buildUrl({
  ...settings,
  q: '',
  category: 'science-technology-grants',
  agency: 'National Institutes of Health',
  closingWithinDays: 0,
  minCeiling: 100000,
  sort: 'ceiling_desc',
  limit: 50,
});
assert.equal(
  richUrl,
  'https://grants.listingrail.com/api/grants?eligibility=nonprofit-501c3&category=science-technology-grants&agency=National%20Institutes%20of%20Health&min_ceiling=100000&sort=ceiling_desc&limit=50'
);

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set search settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

const grantA = {
  id: '359782',
  opp_number: 'HR001125S0011',
  title: 'TTO Office Wide (OW) BAA 2025',
  agency_name: 'DARPA - Tactical Technology Office',
  agency_slug: 'darpa-tactical-technology-office',
  category_name: 'Cross-Agency Federal Grants',
  eligibility_tags: ['higher-ed', 'nonprofit-501c3', 'state-local-gov'],
  award_ceiling: null,
  award_floor: null,
  estimated_funding: null,
  agency_historical_median: 620000.0,
  close_date: '2026-12-22',
  days_until_close: 6,
  closing_soon: true,
  cost_sharing: false,
  cfda_list: ['12.910'],
  synopsis: 'Federal funding opportunity.',
  official_url: 'https://www.grants.gov/search-results-detail/359782',
  updated_at: '2026-12-15T23:11:27+00:00',
};
const grantB = {
  ...grantA,
  id: '361169',
  opp_number: 'USDA-NIFA-AFRI-011596',
  title: 'Agriculture and Food Research Initiative Competitive Grants Program',
  agency_name: 'National Institute of Food and Agriculture',
  agency_slug: 'national-institute-of-food-and-agriculture',
  category_name: 'Science, Technology & R&D',
  eligibility_tags: ['higher-ed', 'nonprofit-501c3'],
  award_ceiling: null,
  agency_historical_median: 280000.0,
  close_date: '2026-12-31',
  days_until_close: 15,
  closing_soon: true,
  cfda_list: ['10.310'],
  official_url: 'https://www.grants.gov/search-results-detail/361169',
};
const grantC = {
  ...grantA,
  id: '357018',
  opp_number: 'RFA-OD-24-001',
  title: 'Academic-Industrial Partnerships (AIP)',
  agency_name: 'National Institutes of Health',
  agency_slug: 'national-institutes-of-health',
  category_name: 'Health & Medical Research',
  eligibility_tags: ['healthcare', 'higher-ed', 'nonprofit-501c3'],
  award_ceiling: 500000,
  agency_historical_median: 485000.0,
  close_date: '2027-01-07',
  days_until_close: 22,
  cost_sharing: true,
  cfda_list: ['93.310'],
  official_url: 'https://www.grants.gov/search-results-detail/357018',
};
const lowMedianGrant = {
  ...grantA,
  id: '362303',
  title: 'Aquatic Invasive Species Grants',
  days_until_close: 10,
  agency_historical_median: 50000.0,
  close_date: '2026-12-26',
};

// First run: API wrapper response with three grants, sorted by days to close.
const state = {};
let out = runCode([{ total: 3, limit: 25, offset: 0, items: [grantC, grantA, grantB] }], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 3);
assert.equal(out[0].json.subject, 'GrantPulse monitor: 3 new grants');
assert.equal(out[0].json.query.eligibility, 'nonprofit-501c3');
assert.deepEqual(out[0].json.grants.map((g) => g.grant_id), ['359782', '361169', '357018']);
const first = out[0].json.grants[0];
assert.equal(first.title, 'TTO Office Wide (OW) BAA 2025');
assert.equal(first.eligibility_text, 'higher-ed, nonprofit-501c3, state-local-gov');
assert.equal(first.cfda_text, '12.910');
assert.equal(first.agency_historical_median, 620000);
assert.equal(first.closing_soon, true);
assert.equal(first.cost_sharing, false);
assert.ok(out[0].json.digest.includes('GrantPulse grants: 3 new grants (q education | eligibility nonprofit-501c3 | closing within 60 days | sort close_date)'));
assert.ok(out[0].json.digest.includes('1. TTO Office Wide (OW) BAA 2025\nDARPA - Tactical Technology Office | closes 2026-12-22 (6 days left) | agency median $620,000 | eligible: higher-ed, nonprofit-501c3, state-local-gov'));
assert.ok(out[0].json.digest.includes('3. Academic-Industrial Partnerships (AIP)\nNational Institutes of Health | closes 2027-01-07 (22 days left) | agency median $485,000 | ceiling $500,000 | eligible: healthcare, higher-ed, nonprofit-501c3'));
assert.ok(out[0].json.digest.includes('https://www.grants.gov/search-results-detail/359782'));
assert.ok(out[0].json.digest.includes('Powered by GrantPulse: https://grants.listingrail.com'));
assert.ok(state.grantpulseSeen['359782'] && state.grantpulseSeen['361169'] && state.grantpulseSeen['357018']);

// Second run with the same rows returns no items, so Slack and Sheets are skipped.
assert.deepEqual(runCode([{ total: 3, items: [grantA, grantB, grantC] }], state), []);

// A new grant is returned alone with a singular subject.
const newGrant = { ...grantA, id: '99999999', title: 'New climate resilience grant', days_until_close: 9 };
out = runCode([{ total: 2, items: [grantA, newGrant] }], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.subject, 'GrantPulse monitor: 1 new grant');
assert.ok(out[0].json.digest.includes('GrantPulse grants: 1 new grant'));

// Empty responses and malformed rows are ignored.
assert.deepEqual(runCode([{ total: 0, items: [] }], {}), []);
assert.deepEqual(runCode([{ total: 0 }], {}), []);
assert.deepEqual(runCode([{}, null, 'bad'], {}), []);

// A single array item or bare grant object is unwrapped.
out = runCode([[{ ...grantA, id: '77777777' }]], {});
assert.equal(out[0].json.count, 1);
out = runCode([{ ...grantA, id: '66666666' }], {});
assert.equal(out[0].json.count, 1);

// Missing fields fall back to sensible defaults.
out = runCode([{ id: '55555555', eligibility_tags: [], agency_historical_median: null }], {});
assert.equal(out[0].json.grants[0].title, 'Untitled grant');
assert.equal(out[0].json.grants[0].agency_name, 'Unknown agency');
assert.equal(out[0].json.grants[0].eligibility_text, '');

// minAgencyMedian drops low or missing medians and does not mark them as seen.
const medianState = {};
out = runCode([{ items: [grantA, lowMedianGrant, { ...grantB, agency_historical_median: null }] }], medianState, {
  ...settings,
  minAgencyMedian: 300000,
});
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.grants[0].grant_id, '359782');
assert.ok(medianState.grantpulseSeen['359782']);
assert.ok(!medianState.grantpulseSeen['362303']);
assert.ok(!medianState.grantpulseSeen['361169']);

// Seen IDs older than 30 days are pruned and may alert again.
const oldState = {
  grantpulseSeen: {
    '359782': Date.now() - 40 * 24 * 60 * 60 * 1000,
    stale: Date.now() - 40 * 24 * 60 * 60 * 1000,
  },
};
out = runCode([{ items: [grantA] }], oldState);
assert.equal(out[0].json.count, 1);
assert.ok(!('stale' in oldState.grantpulseSeen));
assert.ok(oldState.grantpulseSeen['359782'] > Date.now() - 60 * 1000);

// Query scope includes category, agency and minimum ceiling when set.
out = runCode([{ items: [{ ...grantA, id: '44444444' }] }], {}, {
  ...settings,
  q: '',
  category: 'health-grants',
  agency: 'NIH',
  closingWithinDays: 0,
  minCeiling: 100000,
  minAgencyMedian: 200000,
  sort: 'newest',
});
assert.ok(out[0].json.digest.includes('(eligibility nonprofit-501c3 | category health-grants | agency NIH | min ceiling $100,000 | min agency median $200,000 | sort newest)'));

console.log('workflow code harness: all checks passed');
