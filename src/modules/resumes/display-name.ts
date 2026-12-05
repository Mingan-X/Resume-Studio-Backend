import { z } from 'zod';

// Display metadata only. Storage always uses a server-generated UUID.
export function resumeDisplayName(filename: string): string | null {
  const raw = z.string().max(4096).parse(filename);
  const basename = raw.replaceAll('\\', '/').split('/').at(-1) ?? '';
  let safe = '';
  for (const character of basename.normalize('NFC').replace(/[\p{Cc}\p{Cf}]/gu, '').trim()) {
    if (safe.length + character.length > 255) break;
    safe += character;
  }
  return safe && safe !== '.' && safe !== '..' ? safe : null;
}
