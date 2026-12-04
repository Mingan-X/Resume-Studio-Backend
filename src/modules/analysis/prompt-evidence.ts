import { evidenceRefSchema } from '../../contracts/evidence.js';
import type { ExtractedDocument } from '../../contracts/evidence.js';
import { redactContactText } from '../models/privacy.js';

export const supportedAnalysisPromptVersions: readonly string[] = ['analysis-v1', 'analysis-v2'];

export const preparedEvidenceInstructions = '输入 blocks 中的 sourceRefs 是代码预计算的可引用原文区间。选择支持当前判断的引用并逐字段原样复制，包含 sourceType、sourceVersionId、blockId、start、end、quote；不能自行猜测或修改位置、拼接片段。引用仅证明文本存在，仍需判断它是否支持结论。没有支持证据时按当前Schema返回unknown、null或空数组。';

export function analysisEvidenceBlocks(document: ExtractedDocument, promptVersion: string) {
  return document.blocks.map(block => {
    const text = redactContactText(block.text);
    if (promptVersion !== 'analysis-v2') return { blockId: block.id, text };

    // Redaction preserves UTF-16 offsets. Only unchanged spans can be cited.
    const sourceRefs = [...text.matchAll(/[^█]+/gu)]
      .filter(match => match[0].trim().length > 0)
      .map(match => evidenceRefSchema.parse({
        sourceType: document.sourceType, sourceVersionId: document.sourceVersionId, blockId: block.id,
        start: match.index, end: match.index + match[0].length, quote: match[0],
      }));
    return { blockId: block.id, text, sourceRefs };
  });
}
