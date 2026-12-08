import { randomUUID } from 'node:crypto';
import { Inject, Injectable } from '@nestjs/common';
import { z } from 'zod';
import { DatabaseService } from '../database/database.service.js';
import type { TransactionDatabase } from '../database/transaction-port.js';
import { ScoringRepository } from '../tasks/scoring.repository.js';
import { reportResponse, reportSummary } from './report-snapshot.js';
import { reportListSchema, pageQuerySchema } from '../../contracts/reports.js';
import type { ReportContent } from '../../contracts/reports.js';
import type { Prisma } from '../../generated/prisma/client.js';
import { realAnalysisInputSchema } from '../../contracts/tasks.js';
import { requestHash } from '../../modules/tasks/request-hash.js';
import { TaskNotFoundError } from '../../modules/tasks/task-errors.js';
import { RequestValidationError } from '../http/zod-validation.pipe.js';

const cursorSchema=z.object({createdAt:z.iso.datetime(),id:z.uuid()}).strict();
export function decodePage(raw:unknown){const query=pageQuerySchema.parse(raw);let cursor:z.infer<typeof cursorSchema>|undefined;
 if(query.cursor)try{cursor=cursorSchema.parse(JSON.parse(Buffer.from(query.cursor,'base64url').toString('utf8')) as unknown);}catch{throw new RequestValidationError();}
 return {limit:query.limit,cursor};}
export function nextPage(rows:{id:string;createdAt:Date}[],limit:number){const last=rows.slice(0,limit).at(-1);return rows.length>limit&&last?Buffer.from(JSON.stringify({id:last.id,createdAt:last.createdAt.toISOString()})).toString('base64url'):null;}
@Injectable()
export class ReportRepository {
 constructor(@Inject(DatabaseService)private readonly database:TransactionDatabase){}
 async get(owner:string,id:string){const ownerId=z.uuid().parse(owner),reportId=z.uuid().parse(id);return this.database.client.$transaction(async tx=>{
  const row=await tx.analysisReport.findFirst({where:{ownerId,id:reportId}});if(!row)throw new TaskNotFoundError();return reportResponse(row);
 });}
 async list(owner:string,raw:unknown,sourceId?:string){const ownerId=z.uuid().parse(owner),{limit,cursor}=decodePage(raw);return this.database.client.$transaction(async tx=>{
  const source=sourceId?await tx.analysisReport.findFirst({where:{ownerId,id:z.uuid().parse(sourceId)}}):null;
  if(sourceId&&!source)throw new TaskNotFoundError();
  const rows=await tx.analysisReport.findMany({where:{ownerId,...(source?{taskId:source.taskId}:{}),...(cursor?{OR:[{createdAt:{lt:new Date(cursor.createdAt)}},{createdAt:new Date(cursor.createdAt),id:{lt:cursor.id}}]}:{})},orderBy:[{createdAt:'desc'},{id:'desc'}],take:limit+1});
  return reportListSchema.parse({items:rows.slice(0,limit).map(reportSummary),nextCursor:nextPage(rows,limit)});
 });}

  transaction<T>(work: (store: ReportRevisionStore) => Promise<T>): Promise<T> {
    return this.database.client.$transaction(tx => work(new ReportRevisionStore(tx, new ScoringRepository(this.database))));
  }
}

class ReportRevisionStore {
  constructor(private readonly tx: Prisma.TransactionClient, private readonly scores: ScoringRepository) {}

  async findReplay(ownerId: string, idempotencyKey: string) {
    await this.tx.$queryRaw`SELECT pg_advisory_xact_lock(hashtextextended(${JSON.stringify([ownerId, idempotencyKey])},31))::text`;
    const row = await this.tx.reportRecomputeRequest.findUnique({
      where: { ownerId_idempotencyKey: { ownerId, idempotencyKey } }, include: { report: true },
    });
    return row && { requestHash: row.requestHash, report: reportResponse(row.report) };
  }

  async lockSource(ownerId: string, id: string) {
    const source = await this.tx.analysisReport.findFirst({ where: { ownerId, id } });
    if (!source) throw new TaskNotFoundError();
    await this.tx.$queryRaw`SELECT id FROM analysis_task WHERE owner_id=${ownerId}::uuid AND id=${source.taskId}::uuid FOR UPDATE`;
    return { ...reportResponse(source), inputSnapshot: realAnalysisInputSchema.parse(source.inputSnapshot) };
  }

  recalculate(ownerId: string, scoreSetId: string, weights: unknown) {
    return this.scores.recomputeWithin(this.tx, ownerId, scoreSetId, weights);
  }

  async saveRevision(ownerId: string, source: Awaited<ReturnType<ReportRevisionStore['lockSource']>>,
    content: ReportContent, idempotencyKey: string, hash: string) {
    const last = await this.tx.analysisReport.findFirstOrThrow({
      where: { ownerId, taskId: source.taskId }, orderBy: { revision: 'desc' }, select: { revision: true },
    });
    const reportId = randomUUID();
    const row = await this.tx.analysisReport.create({ data: {
      id: reportId, ownerId, taskId: source.taskId, revision: last.revision + 1,
      rootReportId: source.rootReportId, sourceReportId: source.id,
      operationKey: requestHash({ ownerId, idempotencyKey, hash }), inputSnapshot: source.inputSnapshot,
      content, contentHash: requestHash(content),
    } });
    await this.tx.reportRecomputeRequest.create({ data: { ownerId, idempotencyKey, requestHash: hash, reportId } });
    return reportResponse(row);
  }
}
