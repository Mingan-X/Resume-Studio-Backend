import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { test } from 'node:test';
import { z } from 'zod';
import { MatchingService } from '../src/modules/analysis/matching.service.js';
import { AnalysisModelCaller } from '../src/modules/analysis/model-caller.js';
import { ModelExecutor } from '../src/modules/models/model-executor.js';
import { candidateSetSchema } from '../src/contracts/candidates.js';
import { jobVersionSchema } from '../src/contracts/jobs.js';
import { matchPlanSchema, requirementExecutionSchema, storedJudgmentSchema } from '../src/contracts/matching.js';
import { parsedResumeSchema } from '../src/contracts/parsed-resume.js';
import { extractedDocument, validateEvidence } from '../src/modules/resumes/evidence.js';
import { requestHash } from '../src/modules/tasks/request-hash.js';
import type { MatchingRepository } from '../src/infrastructure/tasks/matching.repository.js';
import { realAnalysisClaim } from './support/analysis-inputs.js';
import { jobDraft } from './support/job-inputs.js';

async function runCase(promptVersion: string, invalidId = false) {
  const claim = realAnalysisClaim(); claim.snapshot.promptVersion = promptVersion;
  const document = extractedDocument(claim.snapshot.resumeVersionId, claim.snapshot.resumeFileHash, {
    parserVersion: 'test-v1', warnings: [], blocks: [
      { text: '掌握TypeScript。联系 synthetic@example.test', location: { kind: 'PDF', page: 1, bounds: null } },
      { text: '编写自动化测试并维护持续集成。', location: { kind: 'PDF', page: 3, bounds: null } },
    ],
  });
  const block = document.blocks[1]!;
  const ref = { sourceType: 'RESUME', sourceVersionId: document.sourceVersionId, blockId: block.id,
    start: 0, end: block.text.length, quote: block.text };
  // The real failure was caused by a source absent from all extracted fields.
  const parsed = parsedResumeSchema.parse({ schemaVersion: 1, resumeVersionId: document.sourceVersionId,
    education: [], work: [], projects: [], skills: [] });
  const draft = jobDraft(claim.ownerId), template = draft.requirements[0]!;
  const job = jobVersionSchema.parse({ ...draft, status: 'PUBLISHED', indexStatus: 'READY', contentHash: 'a'.repeat(64),
    publishedAt: new Date().toISOString(), hardRequirementsConfirmed: true, weightsConfirmed: true,
    requirements: [
      { ...template, stableId: 'ci', description: '编写自动化测试并维护持续集成', priority: 3 },
      { ...template, stableId: 'missing', description: '负责Kubernetes生产集群', priority: 2 },
      { ...template, stableId: 'months', description: '开发经历至少24个月', priority: 1,
        threshold: { operator: 'gte', value: 24, unit: 'employment_months' } },
    ],
  });
  const content = { schemaVersion: 1, ownerId: claim.ownerId, taskId: claim.message.taskId,
    query: { schemaVersion: 1, corpusVersion: claim.snapshot.jobCorpusVersionId, skills: [], summary: '', city: null },
    recall: { schemaVersion: 1, corpusVersion: claim.snapshot.jobCorpusVersionId, corpusHash: claim.snapshot.corpusHash,
      config: claim.snapshot.recall, embeddingVersion: claim.snapshot.embeddingVersion,
      indexSpec: { ...claim.snapshot.indexTarget, ownerId: claim.ownerId },
      candidates: [{ jobId: job.jobId, jobVersionId: job.id, rank: 1, rrfScore: 1,
        sources: [{ source: 'keyword', rank: 1 }] }], degraded: false, degradationReason: null },
  };
  const set = candidateSetSchema.parse({ id: randomUUID(), content, contentHash: requestHash(content), createdAt: new Date().toISOString() });
  let plan: Awaited<ReturnType<MatchingRepository['load']>> = null, calls = 0;
  const matching: Pick<MatchingRepository, 'load' | 'prepare' | 'completeBatch' | 'failBatch'> = {
    load: async () => plan,
    prepare: async (_claim, raw) => {
      const content = matchPlanSchema.parse(raw);
      plan = { id: randomUUID(), content, executions: content.requirements.map(item => requirementExecutionSchema.parse({
        jobVersionId: item.jobVersionId, requirementId: item.requirementId, ordinal: item.ordinal,
        status: 'PENDING', judgment: null, errorCode: null,
      })) };
      return plan;
    },
    completeBatch: async (_claim, _planId, raw) => {
      assert.ok(plan);
      for (const judgment of z.array(storedJudgmentSchema).parse(raw)) {
        const index = plan.executions.findIndex(item => item.requirementId === judgment.requirementId);
        plan.executions[index] = requirementExecutionSchema.parse({ ...plan.executions[index], status: 'DONE', judgment });
      }
    },
    failBatch: async (_claim, _planId, _jobId, rawIds, code) => {
      assert.ok(plan);
      const ids = z.array(z.string()).parse(rawIds);
      plan.executions = plan.executions.map(item => item.status === 'PENDING' && ids.includes(item.requirementId)
        ? requirementExecutionSchema.parse({ ...item, status: 'FAILED', errorCode: code }) : item);
    },
  };
  const executor = new ModelExecutor({ modelConfigVersion: claim.snapshot.modelConfigVersion, invoke: async request => {
    calls++;
    const raw: unknown = JSON.parse(String(request.messages[1]!.content));
    const data = z.object({ parsed: parsedResumeSchema.optional(), sourceVersionId: z.uuid(),
      requirements: z.array(z.object({ requirementId: z.string(), description: z.string() })),
      sources: z.array(z.object({ sourceRefId: z.string(), text: z.string() })).optional() }).parse(raw);
    assert.equal(data.sourceVersionId, document.sourceVersionId);
    assert.deepEqual(data.requirements.map(item => item.requirementId), ['ci', 'missing']);
    assert.doesNotMatch(JSON.stringify(raw), /synthetic@example/);
    if (promptVersion === 'analysis-v4') assert.equal(data.parsed, undefined);
    else assert.deepEqual(data.parsed, parsed);
    const selected = promptVersion === 'analysis-v3' || promptVersion === 'analysis-v4';
    if (selected) assert.ok(data.sources?.some(source => source.sourceRefId === 'source-1-0' && source.text === block.text));
    return { output: { judgments: [
      { requirementId: 'ci', verdict: 'met', reason: '原文明示测试和持续集成',
        ...(selected ? { evidenceRefIds: [invalidId ? 'source-99-99' : 'source-1-0'] } : { evidenceRefs: [ref] }) },
      { requirementId: 'missing', verdict: 'unknown', reason: '没有集群维护证据',
        ...(selected ? { evidenceRefIds: [] } : { evidenceRefs: [] }) },
    ] }, usage: null };
  } }, { singleTimeoutMs: 1000, totalTimeoutMs: 4000, maxAttempts: 2, maxRetries: 0, maxTokens: 200000,
    maxCostMicros: 1000, currency: 'CNY', inputTokenReservation: 20000, maxOutputTokens: 1000,
    costReservationMicros: 10, retryBaseMs: 1, retryCapMs: 2, maxConcurrent: 1 });
  const service = new MatchingService({ load: async () => set }, { findVersion: async () => job },
    { document: async (owner, version) => { assert.equal(owner, claim.ownerId); assert.equal(version, document.sourceVersionId); return document; } },
    matching, new AnalysisModelCaller(executor));
  const result = await service.match(claim, { id: randomUUID(), content: parsed }, { reserve: async () => {} }, new AbortController().signal);
  assert.equal(result.executions.length, 3);
  const ci = result.executions.find(item => item.requirementId === 'ci')!;
  const missing = result.executions.find(item => item.requirementId === 'missing')!;
  const months = result.executions.find(item => item.requirementId === 'months')!;
  assert.equal(months.status, 'DONE'); if (months.status === 'DONE') {
    assert.equal(months.judgment.verdict, 'unknown'); assert.equal(months.judgment.method, 'rule');
  }
  if (invalidId) { assert.equal(ci.status, 'FAILED'); assert.equal(ci.errorCode, 'OUTPUT_INVALID'); assert.equal(calls, 2); }
  else {
    assert.equal(ci.status, 'DONE'); assert.equal(missing.status, 'DONE'); assert.equal(calls, 1);
    if (ci.status === 'DONE' && missing.status === 'DONE') {
      assert.equal(ci.judgment.verdict, 'met'); assert.equal(ci.judgment.evidenceRefs[0]?.blockId, block.id);
      validateEvidence(claim.ownerId, claim.ownerId, document, ci.judgment.evidenceRefs[0]);
      assert.equal(missing.judgment.verdict, 'unknown'); assert.deepEqual(missing.judgment.evidenceRefs, []);
    }
  }
}

for (const version of ['analysis-v1', 'analysis-v2', 'analysis-v3', 'analysis-v4']) {
  await test(`MATCH ${version} preserves document evidence omitted by extraction, missing evidence and code thresholds`, () => runCase(version));
}
await test('MATCH v4 rejects foreign evidence IDs after one bounded repair without committing semantic judgments', () => runCase('analysis-v4', true));
