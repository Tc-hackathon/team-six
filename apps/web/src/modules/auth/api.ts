import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { apiGet, apiPost, apiPostNoContent } from '@/shared/api/http';

export const userRoleSchema = z.enum([
  'manager',
  'drh',
  'recruteur',
  'evaluateur_interne',
  'evaluateur',
  'candidat',
  'admin',
]);

export type UserRole = z.infer<typeof userRoleSchema>;

export const userReadSchema = z.object({
  id: z.number().int(),
  email: z.string(),
  nom: z.string(),
  prenom: z.string(),
  role: userRoleSchema,
  department_id: z.number().int().nullable(),
  actif: z.boolean(),
  created_at: z.string(),
});

export type User = z.infer<typeof userReadSchema>;

export const tokenResponseSchema = z.object({
  access_token: z.string().min(1),
  token_type: z.literal('bearer'),
  expires_in: z.number().int().positive(),
  user: userReadSchema,
});

export type TokenResponse = z.infer<typeof tokenResponseSchema>;

export const demoPersonaKeySchema = z.enum([
  'nassim',
  'samira',
  'ines',
  'evaluateur_interne',
  'mehdi',
  'sarah',
]);

export type DemoPersonaKey = z.infer<typeof demoPersonaKeySchema>;

export const demoPersonaReadSchema = z.object({
  key: demoPersonaKeySchema,
  email: z.string(),
  role: userRoleSchema,
  label: z.string(),
});

export type DemoPersona = z.infer<typeof demoPersonaReadSchema>;

export const demoPersonasListSchema = z.array(demoPersonaReadSchema);

export const ROLE_LABELS: Readonly<Record<UserRole, string>> = {
  manager: 'Manager',
  drh: 'DRH',
  recruteur: 'Recruteur',
  evaluateur_interne: 'Évaluateur interne',
  evaluateur: 'Évaluateur opérationnel',
  candidat: 'Candidat',
  admin: 'Administrateur',
};

/** Liste statique de secours pour le rendu si /api/auth/demo-personas n'est pas joignable avant login. */
export const FALLBACK_DEMO_PERSONAS: readonly DemoPersona[] = [
  {
    key: 'nassim',
    email: 'nassim@doxa.dz',
    role: 'manager',
    label: 'Nassim — Responsable Commercial',
  },
  {
    key: 'samira',
    email: 'samira@doxa.dz',
    role: 'drh',
    label: 'Samira — Directrice RH',
  },
  {
    key: 'ines',
    email: 'ines@doxa.dz',
    role: 'recruteur',
    label: 'Inès — Recruteuse interne',
  },
  {
    key: 'evaluateur_interne',
    email: 'eval.interne@doxa.dz',
    role: 'evaluateur_interne',
    label: 'Évaluateur interne — Coordinateur',
  },
  {
    key: 'mehdi',
    email: 'mehdi@doxa.dz',
    role: 'evaluateur',
    label: 'Mehdi — Évaluateur opérationnel',
  },
  {
    key: 'sarah',
    email: 'sarah@example.com',
    role: 'candidat',
    label: 'Sarah — Candidate',
  },
];

export function loginWithPassword(email: string, password: string): Promise<TokenResponse> {
  return apiPost(
    '/auth/login',
    { email: email.trim().toLowerCase(), password },
    tokenResponseSchema,
    { skipAuth: true, skipRefresh: true },
  );
}

export function refreshSession(signal?: AbortSignal): Promise<TokenResponse> {
  return apiPost('/auth/refresh', undefined, tokenResponseSchema, {
    skipAuth: true,
    skipRefresh: true,
    signal,
  });
}

export function logoutSession(): Promise<void> {
  return apiPostNoContent('/auth/logout', undefined, {
    skipAuth: true,
    skipRefresh: true,
  });
}

export function fetchCurrentUser(signal?: AbortSignal): Promise<User> {
  return apiGet('/auth/me', userReadSchema, { signal });
}

export function fetchDemoPersonas(signal?: AbortSignal): Promise<DemoPersona[]> {
  return apiGet('/auth/demo-personas', demoPersonasListSchema, {
    skipAuth: true,
    skipRefresh: true,
    signal,
  });
}

export function loginWithDemoPersona(persona: DemoPersonaKey): Promise<TokenResponse> {
  return apiPost('/auth/demo-login', { persona }, tokenResponseSchema, {
    skipAuth: true,
    skipRefresh: true,
  });
}

export function useDemoPersonas(enabled: boolean) {
  return useQuery({
    queryKey: ['auth', 'demo-personas'],
    queryFn: ({ signal }) => fetchDemoPersonas(signal),
    enabled,
    staleTime: 5 * 60_000,
    retry: false,
  });
}
