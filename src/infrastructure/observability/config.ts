import { z } from 'zod';
import { ConfigValidationError } from '../../modules/config/app-config.js';

const boundedInteger = (min: number, max: number, fallback: string) =>
  z.string().regex(/^\d+$/).default(fallback).transform(Number).pipe(z.int().min(min).max(max));
const connectionSchema = z.object({
  LANGFUSE_DEPLOYMENT: z.enum(['dedicated', 'shared']).default('dedicated'),
  LANGFUSE_BASE_URL: z.enum(['http://127.0.0.1:53000', 'http://127.0.0.1:18300']),
  LANGFUSE_PROJECT_ID: z.string().regex(/^[a-zA-Z0-9_-]{1,128}$/).optional(),
  LANGFUSE_PUBLIC_KEY: z.string().regex(/^pk-lf-[a-f0-9-]{36}$/),
  LANGFUSE_SECRET_KEY: z.string().regex(/^sk-lf-(?:[a-f0-9]{64}|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})$/),
}).superRefine((value, ctx) => {
  if (value.LANGFUSE_DEPLOYMENT === 'shared') {
    if (value.LANGFUSE_BASE_URL !== 'http://127.0.0.1:18300') ctx.addIssue({code:'custom',path:['LANGFUSE_BASE_URL'],message:'Shared loopback endpoint required'});
    if (!value.LANGFUSE_PROJECT_ID || value.LANGFUSE_PROJECT_ID === 'khub-local') ctx.addIssue({code:'custom',path:['LANGFUSE_PROJECT_ID'],message:'Dedicated application project required'});
  } else {
    if (value.LANGFUSE_BASE_URL !== 'http://127.0.0.1:53000') ctx.addIssue({code:'custom',path:['LANGFUSE_BASE_URL'],message:'Dedicated loopback endpoint required'});
    if (value.LANGFUSE_PROJECT_ID && value.LANGFUSE_PROJECT_ID !== 'resume-studio-diagnostics') ctx.addIssue({code:'custom',path:['LANGFUSE_PROJECT_ID'],message:'Dedicated diagnostics project required'});
  }
});
const schema = z.object({
  OBSERVABILITY_ENABLED: z.enum(['true', 'false']).default('false'),
  OBSERVABILITY_MAX_QUEUE_SIZE: boundedInteger(8, 512, '128'),
  OBSERVABILITY_EXPORT_TIMEOUT_MS: boundedInteger(100, 5000, '2000'),
});

export type ObservabilityConfig = { enabled: false } | {
  enabled: true; baseUrl: string; publicKey: string; secretKey: string;
  deployment?: 'dedicated' | 'shared'; projectId?: string;
  maxQueueSize: number; exportTimeoutMs: number;
};

export type LangfuseConnection = { baseUrl: string; publicKey: string; secretKey: string;
  deployment?: 'dedicated' | 'shared'; projectId?: string };

export function loadLangfuseConnection(env: NodeJS.ProcessEnv): LangfuseConnection {
  const result = connectionSchema.safeParse(env);
  if (!result.success) throw new ConfigValidationError(
    [...new Set(result.error.issues.map(issue => String(issue.path[0])))].sort(),
  );
  return {baseUrl:result.data.LANGFUSE_BASE_URL, publicKey:result.data.LANGFUSE_PUBLIC_KEY,
    secretKey:result.data.LANGFUSE_SECRET_KEY, deployment:result.data.LANGFUSE_DEPLOYMENT,
    projectId:result.data.LANGFUSE_PROJECT_ID ?? 'resume-studio-diagnostics'};
}

export function loadObservabilityConfig(env: NodeJS.ProcessEnv): ObservabilityConfig {
  if (env.OBSERVABILITY_ENABLED === undefined || env.OBSERVABILITY_ENABLED === 'false') return { enabled: false };
  const result = schema.safeParse(env);
  if (!result.success) throw new ConfigValidationError(
    [...new Set(result.error.issues.map(issue => String(issue.path[0])))].sort(),
  );
  return { enabled: true, ...loadLangfuseConnection(env), maxQueueSize: result.data.OBSERVABILITY_MAX_QUEUE_SIZE,
    exportTimeoutMs: result.data.OBSERVABILITY_EXPORT_TIMEOUT_MS };
}
