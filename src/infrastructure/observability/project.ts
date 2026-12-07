import { z } from 'zod';
import type { LangfuseConnection } from './config.js';

// Project-scoped credentials are the boundary on a shared installation. Never accept
// an organization key (multiple projects), a different project, or a redirect.
export async function assertLangfuseProject(config: LangfuseConnection, signal: AbortSignal): Promise<void> {
  if (config.deployment === 'shared' && !config.projectId) throw new Error('TRACE_PROJECT_REQUIRED');
  const response = await fetch(`${config.baseUrl}/api/public/projects`, {
    redirect:'error', signal,
    headers:{Authorization:`Basic ${Buffer.from(`${config.publicKey}:${config.secretKey}`).toString('base64')}`},
  });
  if (!response.ok) { await response.body?.cancel(); throw new Error('TRACE_PROJECT_UNAVAILABLE'); }
  const reader = response.body?.getReader();
  const chunks:Uint8Array[]=[]; let bytes=0;
  if (reader) try {
    for (;;) {
      const next=await reader.read(); if(next.done)break;
      bytes+=next.value.byteLength;
      if(bytes>16384){await reader.cancel();throw new Error('TRACE_PROJECT_RESPONSE_LIMIT');}
      chunks.push(next.value);
    }
  } finally { reader.releaseLock(); }
  const result=z.object({data:z.array(z.object({id:z.string()})).length(1)})
    .parse(JSON.parse(Buffer.concat(chunks).toString('utf8')) as unknown);
  if(result.data[0]?.id !== (config.projectId ?? 'resume-studio-diagnostics')) throw new Error('TRACE_PROJECT_MISMATCH');
}
