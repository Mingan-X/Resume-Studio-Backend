import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { test } from 'node:test';
import { rankScores } from '../src/modules/scoring/rank.js';
import { calculateScore } from '../src/modules/scoring/score.js';
import { reportPresentation } from '../src/modules/reports/presentation.js';
import { scoringPolicy } from './support/scoring-inputs.js';
import { jobDraft } from './support/job-inputs.js';
import { requestHash } from '../src/modules/tasks/request-hash.js';

await test('S3.1 report presentation uses persisted top order, preserves null/zero and leaves score snapshots unchanged', () => {
  const draft=jobDraft(randomUUID()), requirement=draft.requirements[0]!, policy=scoringPolicy();
  const score=calculateScore({jobVersionId:draft.id,requirements:[requirement],executions:[{jobVersionId:draft.id,requirementId:requirement.stableId,ordinal:0,status:'DONE',errorCode:null,
    judgment:{jobVersionId:draft.id,requirementId:requirement.stableId,verdict:'unknown',method:'model',reason:'合成缺失证据',evidenceRefs:[]}}],
    weights:{dimensionWeights:policy.dimensionWeights,requirementWeights:[{requirementId:requirement.stableId,weight:1}]}},policy);
  const second=randomUUID(),third=randomUUID();
  const ranking=rankScores([score]);
  ranking.results=[{...score,eligibility:'eligible',total:12.3,coverage:0,upperBound:100},
    {...score,jobVersionId:second,eligibility:'eligible',total:99.99,coverage:50,upperBound:99.99},
    {...score,jobVersionId:third,total:null,coverage:null,upperBound:null}];
  ranking.top10=[second,draft.id];ranking.pending=[third];
  const hash=requestHash(ranking),output=reportPresentation(ranking);
  assert.deepEqual(output.results.map(item=>item.recommendationRank),[2,1,null]);
  assert.deepEqual(output.results.map(item=>item.totalText),['12.30','99.99',null]);
  assert.equal(output.results[0]?.coverageText,'0.00');assert.equal(output.results[0]?.upperBoundText,'100.00');
  assert.equal(output.results[0]?.contributions[0]?.contributionText,'0.00');
  assert.equal(requestHash(ranking),hash);assert.deepEqual(reportPresentation(null),{results:[]});
});
