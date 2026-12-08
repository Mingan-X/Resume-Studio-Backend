import assert from 'node:assert/strict';
import { test } from 'node:test';
import { resumeDisplayName } from '../src/modules/resumes/display-name.js';

await test('display names remove paths and control characters without becoming storage identities', () => {
  assert.equal(resumeDisplayName('C:\\private\\合成简历.pdf'), '合成简历.pdf');
  assert.equal(resumeDisplayName('../../简历\u202e\n.pdf'), '简历.pdf');
  assert.equal(resumeDisplayName('  简历.docx  '), '简历.docx');
  assert.equal(resumeDisplayName('..'), null);
  assert.equal(resumeDisplayName('folder/'), null);
  assert.equal(Array.from(resumeDisplayName('😀'.repeat(300))!).length, 127);
});
