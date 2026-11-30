import { Inject, Injectable } from '@nestjs/common';
import { z } from 'zod';
import { reportContentSchema, recomputeRequestSchema } from '../../contracts/reports.js';
import { idempotencyKeySchema } from '../../contracts/tasks.js';
import { RequestValidationError } from '../../infrastructure/http/zod-validation.pipe.js';
import { ReportRepository } from '../../infrastructure/reports/report.repository.js';
import { IDENTITY, ownerIdSchema } from '../identity/identity.module.js';
import type { IdentityPort } from '../identity/identity.module.js';
import { requestHash } from '../tasks/request-hash.js';
import { AnalysisInputStateError, IdempotencyConflictError } from '../tasks/task-errors.js';

@Injectable()
export class ReportService {
  constructor(@Inject(IDENTITY) private readonly identity: IdentityPort, private readonly reports: ReportRepository) {}

  private async owner() {
    return ownerIdSchema.parse(await this.identity.getOwnerId());
  }

  async get(id: string) {
    return this.reports.get(await this.owner(), id);
  }

  async list(query: unknown, sourceId?: string) {
    return this.reports.list(await this.owner(), query, sourceId);
  }

  async recompute(id: string, key: unknown, body: unknown) {
    const ownerId = await this.owner();
    const sourceId = z.uuid().parse(id);
    const idempotencyKey = idempotencyKeySchema.parse(key);
    const request = recomputeRequestSchema.parse(body);
    const hash = requestHash({ sourceId, request });

    return this.reports.transaction(async store => {
      const prior = await store.findReplay(ownerId, idempotencyKey);
      if (prior) {
        if (prior.requestHash !== hash) throw new IdempotencyConflictError();
        return prior.report;
      }
      const source = await store.lockSource(ownerId, sourceId);
      if (!source.content.scoreSetId) throw new AnalysisInputStateError();
      let result;
      try {
        result = await store.recalculate(ownerId, source.content.scoreSetId, request.weights);
      } catch (error) {
        if (error instanceof Error && ['SCORING_OVERRIDE_INVALID', 'DIMENSION_REQUIREMENT_WEIGHT_ZERO',
          'PARTICIPATING_DIMENSION_WEIGHT_ZERO'].includes(error.message)) {
          throw new RequestValidationError([{ path: 'weights', code: 'custom' }]);
        }
        throw error;
      }
      const content = reportContentSchema.parse({
        ...source.content, scoreSetId: result.score.id, ranking: result.ranking.content,
      });
      return store.saveRevision(ownerId, source, content, idempotencyKey, hash);
    });
  }
}
