import assert from 'node:assert/strict';
import { test } from 'node:test';
import { linuxResidentBytes } from '../src/infrastructure/parsing/isolation.js';

await test('Linux parser monitor distinguishes an exited zombie from unreadable live memory',()=>{
  assert.equal(linuxResidentBytes('Name:\tnode\nState:\tR (running)\nVmRSS:\t1234 kB\n'),1234*1024);
  assert.equal(linuxResidentBytes('Name:\tnode\nState:\tZ (zombie)\n'),null);
  assert.equal(linuxResidentBytes('Name:\tnode\nState:\tX (dead)\n'),null);
  assert.throws(()=>linuxResidentBytes('Name:\tnode\nState:\tS (sleeping)\n'),/PARSER_RESOURCE_MONITOR_FAILED/);
  assert.throws(()=>linuxResidentBytes('malformed status'),/PARSER_RESOURCE_MONITOR_FAILED/);
});
