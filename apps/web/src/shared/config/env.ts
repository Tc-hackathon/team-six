import type { z } from 'zod';

/** Configuration publique lue depuis les variables Vite (préfixe `VITE_`). */
export function isDemoModeEnabled(): boolean {
  return import.meta.env.VITE_DEMO_MODE === 'true';
}

export function getMailpitUrl(): string {
  const configured: unknown = import.meta.env.VITE_MAILPIT_URL;
  if (typeof configured === 'string' && configured.trim().length > 0) {
    return configured.trim();
  }
  return 'http://localhost:8025';
}

/** Utilisé pour garder `z` strictement typé dans d'autres utilitaires partagés si besoin. */
export type SchemaOutput<T extends z.ZodType> = z.infer<T>;
