import type { ExtractedDocument, EvidenceRef } from '../../contracts/evidence.js';
import { redactContactText } from '../models/privacy.js';
import { preparedEvidenceBlocks } from '../models/evidence-input.js';
export { preparedEvidenceInstructions } from '../models/evidence-input.js';

export const supportedAnalysisPromptVersions: readonly string[] = ['analysis-v1', 'analysis-v2', 'analysis-v3', 'analysis-v4'];

export function usesEvidenceSelection(promptVersion: string): boolean {
  return promptVersion === 'analysis-v3' || promptVersion === 'analysis-v4';
}

export function analysisEvidenceBlocks(document: ExtractedDocument, promptVersion: string): {
  blockId: string; text: string; sourceRefs?: EvidenceRef[];
}[] {
  if (promptVersion === 'analysis-v2') return preparedEvidenceBlocks(document);
  return document.blocks.map(block => ({ blockId: block.id, text: redactContactText(block.text) }));
}
