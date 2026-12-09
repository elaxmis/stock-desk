// Sort parsing and filtering for the dashboard tables (dashboard_js/tables.js). Run: node tests/tables_test.mjs
import { createRequire } from 'module'; import assert from 'assert/strict';
const require=createRequire(import.meta.url); const T=require('../dashboard_js/tables.js');
const p=T.parseSortValue;
// numbers with currency, %, commas, crore, K/M/B, rank labels, minus sign
assert.equal(p('€1,234'),1234); assert.equal(p('$1.2B'),1.2e9); assert.equal(p('₹377 cr'),377); assert.equal(p('12.3M'),12.3e6);
assert.equal(p('-3.5%'),-3.5); assert.equal(p('−2.80'),-2.8); assert.equal(p('#4'),4); assert.equal(p('130.87'),130.87); assert.equal(p('$626.0M'),626e6);
// analyst text sorts by its upside %
assert.equal(p('Buy 2.1 · 38 · target $112.00 (+12%)'),12); assert.equal(p('6 · target ₹100 (+95%)'),95); assert.equal(p('Hold 2.9 · 20 · target $90.00 (-8%)'),-8);
assert.equal(typeof p('Buy 2.1 · 38'),'string');   // no target: text, so it sorts after every upside number
// dash and empty are null; text is lower-case
for (const x of ['–','','-','n/a']) assert.equal(p(x),null);
assert.equal(p('NVDA (NVIDIA)'),'nvda (nvidia)');
// '–' last in both directions, numbers numerically (not as text), numbers before text
const rows=['10','9','–','100','abc'].map((t,i)=>({id:i,vals:[p(t)]}));
assert.deepEqual(T.sortRows(rows,0,1).map(r=>r.id),[1,0,3,4,2]);
assert.deepEqual(T.sortRows(rows,0,-1).map(r=>r.id),[3,0,1,4,2]);
// stable: equal keys keep their original (rank) order
const eq=[{id:'a',vals:[1]},{id:'b',vals:[1]},{id:'c',vals:[0]}];
assert.deepEqual(T.sortRows(eq,0,1).map(r=>r.id),['c','a','b']); assert.deepEqual(T.sortRows(eq,0,-1).map(r=>r.id),['a','b','c']);
// filtering: sector, search on ticker + name (case-insensitive), numeric minimum with suffixes; '–' hidden by a minimum
const r={sector:'IT',text:'SNDK (Sandisk) ',minVal:118.6e6}, d={sector:'IT',text:'X',minVal:null};
assert.ok(T.rowMatches(r,{sector:'',q:'',min:''}));
assert.ok(T.rowMatches(r,{sector:'IT',q:'sandisk',min:'5M'}));
assert.ok(!T.rowMatches(r,{sector:'FN',q:'',min:''}));
assert.ok(!T.rowMatches(r,{sector:'',q:'intel',min:''}));
assert.ok(!T.rowMatches(r,{sector:'',q:'',min:'200M'}));
assert.ok(T.rowMatches(r,{sector:'',q:'',min:'118600000'}));
assert.ok(!T.rowMatches(d,{sector:'',q:'',min:'1'})); assert.ok(T.rowMatches(d,{sector:'',q:'',min:'abc'}));
console.log('tables_test ok');
