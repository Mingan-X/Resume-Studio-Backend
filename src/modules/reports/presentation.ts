import type { ReportContent } from '../../contracts/reports.js';
import { reportPresentationSchema } from '../../contracts/reports.js';

// Format already-rounded snapshot values only; never recalculate scores or mutate stored reports.
export function reportPresentation(ranking: ReportContent['ranking']) {
  const ranks = new Map(ranking?.top10.map((id, index) => [id, index + 1]) ?? []);
  const text = (value: number | null) => value === null ? null : value.toFixed(2);
  return reportPresentationSchema.parse({ results: ranking?.results.map(result => ({
    jobVersionId: result.jobVersionId, recommendationRank: ranks.get(result.jobVersionId) ?? null,
    totalText: text(result.total), coverageText: text(result.coverage), upperBoundText: text(result.upperBound),
    contributions: result.contributions.map(item => ({ requirementId: item.requirementId, contributionText: item.contribution.toFixed(2) })),
  })) ?? [] });
}
