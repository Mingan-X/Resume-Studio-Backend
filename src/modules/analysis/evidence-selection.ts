import { z } from 'zod';
import { parsedResumeSchema } from '../../contracts/parsed-resume.js';
import { profileJudgmentSchema, profileModelOutputSchema } from '../../contracts/profile.js';
import { matchModelOutputSchema } from '../../contracts/matching.js';
import type { ExtractedDocument, EvidenceRef } from '../../contracts/evidence.js';
import { preparedEvidenceBlocks } from '../models/evidence-input.js';
import { ModelFailure } from '../models/model.port.js';

const ids = z.array(z.string().regex(/^source-\d+-\d+$/)).max(100);
export const resumeSelectionSchema = parsedResumeSchema.extend({
  education: z.array(parsedResumeSchema.shape.education.element.omit({sourceRefs:true}).extend({sourceRefIds:ids.min(1)})).max(100),
  work: z.array(parsedResumeSchema.shape.work.element.omit({sourceRefs:true}).extend({sourceRefIds:ids.min(1)})).max(100),
  projects: z.array(parsedResumeSchema.shape.projects.element.omit({sourceRefs:true}).extend({sourceRefIds:ids.min(1)})).max(100),
  skills: z.array(parsedResumeSchema.shape.skills.element.omit({sourceRefs:true}).extend({sourceRefIds:ids.min(1)})).max(200),
});
export const profileSelectionSchema = z.object({
  judgments:z.array(z.object(profileJudgmentSchema.shape).omit({evidenceRefs:true}).extend({evidenceRefIds:ids})).length(6),
}).strict();
export const matchSelectionSchema = z.object({
  judgments:z.array(z.object(matchModelOutputSchema.shape.judgments.element.shape).omit({evidenceRefs:true}).extend({evidenceRefIds:ids})).min(1).max(10),
}).strict();

export const evidenceSelectionInstructions = '输入 sources 提供证据编号及原文。只选择支持判断的编号，逐字复制到 sourceRefIds 或 evidenceRefIds，不输出字符位置或原文引用对象。没有支持证据时使用空数组并按Schema表达unknown。代码负责根据编号还原并校验原文。';

export function evidenceSelection(document: ExtractedDocument) {
  const blocks = preparedEvidenceBlocks(document);
  const references = new Map<string, EvidenceRef>();
  for (const [blockIndex, block] of blocks.entries()) {
    for (const [refIndex, ref] of block.sourceRefs.entries()) references.set(`source-${blockIndex}-${refIndex}`, ref);
  }
  const resolve = (selected: string[]) => selected.map(id => {
    const ref = references.get(id);
    if (!ref) throw new ModelFailure('OUTPUT_INVALID');
    return ref;
  });
  return {
    data: {
      blocks: blocks.map(({blockId,text})=>({blockId,text})),
      sources: [...references].map(([sourceRefId,ref])=>({sourceRefId,text:ref.quote})),
    },
    resume(raw: unknown) {
      const value = resumeSelectionSchema.parse(raw);
      const restore = <T extends {sourceRefIds:string[]}>(item:T) => {
        const {sourceRefIds,...fields}=item;
        return {...fields,sourceRefs:resolve(sourceRefIds)};
      };
      return parsedResumeSchema.parse({...value,education:value.education.map(restore),work:value.work.map(restore),
        projects:value.projects.map(restore),skills:value.skills.map(restore)});
    },
    profile(raw: unknown) {
      const value = profileSelectionSchema.parse(raw);
      return profileModelOutputSchema.parse({judgments:value.judgments.map(({evidenceRefIds,...fields})=>({
        ...fields,evidenceRefs:resolve(evidenceRefIds),
      }))});
    },
    match(raw: unknown) {
      const value = matchSelectionSchema.parse(raw);
      return matchModelOutputSchema.parse({judgments:value.judgments.map(({evidenceRefIds,...fields})=>({
        ...fields,evidenceRefs:resolve(evidenceRefIds),
      }))});
    },
  };
}
