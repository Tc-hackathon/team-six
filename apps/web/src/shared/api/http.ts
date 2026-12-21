import type { z } from 'zod';

/** Erreur levée quand l'API répond hors 2xx ou avec un contenu non conforme au contrat. */
export class ApiError extends Error {
  readonly status: number;
  readonly body: unknown;

  constructor(message: string, status: number, body: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.body = body;
  }
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (text === '') return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new ApiError('Réponse non JSON reçue de l’API.', response.status, text);
  }
}

/**
 * GET sur l'API (préfixe /api, même origine) avec validation du contrat par un schéma zod.
 * `acceptedStatuses` permet de lire le corps d'un statut d'erreur documenté (ex. 503 de /health).
 */
export async function apiGet<T>(
  path: string,
  schema: z.ZodType<T>,
  options: { acceptedStatuses?: readonly number[]; signal?: AbortSignal } = {},
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    headers: { Accept: 'application/json' },
    signal: options.signal,
  });
  const body = await readJson(response);
  const accepted = response.ok || (options.acceptedStatuses ?? []).includes(response.status);
  if (!accepted) {
    throw new ApiError(`L’API a répondu ${String(response.status)}.`, response.status, body);
  }
  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    throw new ApiError('Réponse de l’API non conforme au contrat.', response.status, body);
  }
  return parsed.data;
}
