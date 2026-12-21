import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiDelete, apiGet, apiPost } from '@/shared/api/http';

import {
  type AvailabilitySlotCreatePayload,
  type AvailabilitySlotListRead,
  type AvailabilitySlotRead,
  type DesistementCreatePayload,
  type DesistementResponse,
  type EntretienListRead,
  type EntretienRead,
  type EvaluatorListRead,
  type StatutEntretien,
  availabilitySlotCreateSchema,
  availabilitySlotListReadSchema,
  availabilitySlotReadSchema,
  desistementCreateSchema,
  desistementResponseSchema,
  entretienListReadSchema,
  entretienReadSchema,
  evaluatorListReadSchema,
} from './schemas';

export interface EntretiensFilters {
  offreId?: number | null;
  evaluateurId?: number | null;
  statut?: StatutEntretien | '';
  limit?: number;
}

export interface DisponibilitesFilters {
  userId?: number | null;
  disponible?: boolean | null;
  limit?: number;
}

export interface EvaluatorsDirectoryFilters {
  competenceId?: number | null;
  niveauMin?: number;
}

export const entretiensKeys = {
  all: ['entretiens'] as const,
  list: (filters: EntretiensFilters) => ['entretiens', 'list', filters] as const,
  detail: (entretienId: number) => ['entretiens', 'detail', entretienId] as const,
  disponibilites: (filters: DisponibilitesFilters) => ['disponibilites', filters] as const,
  evaluateurs: (filters: EvaluatorsDirectoryFilters) =>
    ['organisation', 'evaluateurs', filters] as const,
};

function buildEntretiensQuery(filters: EntretiensFilters): string {
  const params = new URLSearchParams();
  if (filters.offreId !== undefined && filters.offreId !== null) {
    params.set('offre_id', String(filters.offreId));
  }
  if (filters.evaluateurId !== undefined && filters.evaluateurId !== null) {
    params.set('evaluateur_id', String(filters.evaluateurId));
  }
  if (filters.statut) {
    params.set('statut', filters.statut);
  }
  params.set('limit', String(filters.limit ?? 50));
  return `?${params.toString()}`;
}

function buildDisponibilitesQuery(filters: DisponibilitesFilters): string {
  const params = new URLSearchParams();
  if (filters.userId !== undefined && filters.userId !== null) {
    params.set('user_id', String(filters.userId));
  }
  if (filters.disponible !== undefined && filters.disponible !== null) {
    params.set('disponible', String(filters.disponible));
  }
  params.set('limit', String(filters.limit ?? 50));
  return `?${params.toString()}`;
}

function buildEvaluateursQuery(filters: EvaluatorsDirectoryFilters): string {
  const params = new URLSearchParams();
  if (filters.competenceId !== undefined && filters.competenceId !== null) {
    params.set('competence_id', String(filters.competenceId));
  }
  params.set('niveau_min', String(filters.niveauMin ?? 4));
  params.set('limit', '100');
  return `?${params.toString()}`;
}

export function fetchEntretiens(
  filters: EntretiensFilters = {},
  signal?: AbortSignal,
): Promise<EntretienListRead> {
  return apiGet(`/entretiens${buildEntretiensQuery(filters)}`, entretienListReadSchema, { signal });
}

export function fetchEntretienDetail(
  entretienId: number,
  signal?: AbortSignal,
): Promise<EntretienRead> {
  return apiGet(`/entretiens/${String(entretienId)}`, entretienReadSchema, { signal });
}

export function fetchDisponibilites(
  filters: DisponibilitesFilters = {},
  signal?: AbortSignal,
): Promise<AvailabilitySlotListRead> {
  return apiGet(
    `/disponibilites${buildDisponibilitesQuery(filters)}`,
    availabilitySlotListReadSchema,
    { signal },
  );
}

export function postDisponibilite(
  payload: AvailabilitySlotCreatePayload,
): Promise<AvailabilitySlotRead> {
  const validated = availabilitySlotCreateSchema.parse(payload);
  return apiPost(
    '/disponibilites',
    {
      debut: new Date(validated.debut).toISOString(),
      fin: new Date(validated.fin).toISOString(),
      disponible: validated.disponible,
    },
    availabilitySlotReadSchema,
  );
}

export function deleteDisponibilite(slotId: number): Promise<void> {
  return apiDelete(`/disponibilites/${String(slotId)}`);
}

export function postDesistement(payload: DesistementCreatePayload): Promise<DesistementResponse> {
  const validated = desistementCreateSchema.parse(payload);
  return apiPost(
    '/entretiens/desistement',
    {
      debut: new Date(validated.debut).toISOString(),
      fin: new Date(validated.fin).toISOString(),
      motif: validated.motif,
      via_ia: false,
    },
    desistementResponseSchema,
  );
}

export function fetchEvaluateursDirectory(
  filters: EvaluatorsDirectoryFilters = {},
  signal?: AbortSignal,
): Promise<EvaluatorListRead> {
  return apiGet(
    `/organisation/evaluateurs${buildEvaluateursQuery(filters)}`,
    evaluatorListReadSchema,
    { signal },
  );
}

export function useEntretiensQuery(filters: EntretiensFilters = {}) {
  return useQuery({
    queryKey: entretiensKeys.list(filters),
    queryFn: ({ signal }) => fetchEntretiens(filters, signal),
    staleTime: 10_000,
  });
}

export function useEntretienDetailQuery(entretienId: number | null) {
  return useQuery({
    queryKey: entretiensKeys.detail(entretienId ?? 0),
    queryFn: ({ signal }) => {
      if (entretienId === null) {
        return Promise.reject(new Error('Identifiant d’entretien manquant.'));
      }
      return fetchEntretienDetail(entretienId, signal);
    },
    enabled: entretienId !== null,
    staleTime: 10_000,
  });
}

export function useDisponibilitesQuery(filters: DisponibilitesFilters = {}) {
  return useQuery({
    queryKey: entretiensKeys.disponibilites(filters),
    queryFn: ({ signal }) => fetchDisponibilites(filters, signal),
    staleTime: 10_000,
  });
}

export function useCreateDisponibiliteMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: AvailabilitySlotCreatePayload) => postDisponibilite(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['disponibilites'] });
    },
  });
}

export function useDeleteDisponibiliteMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (slotId: number) => deleteDisponibilite(slotId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['disponibilites'] });
    },
  });
}

export function useDesistementMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: DesistementCreatePayload) => postDesistement(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['disponibilites'] });
      void queryClient.invalidateQueries({ queryKey: entretiensKeys.all });
    },
  });
}

export function useEvaluateursDirectoryQuery(filters: EvaluatorsDirectoryFilters = {}) {
  return useQuery({
    queryKey: entretiensKeys.evaluateurs(filters),
    queryFn: ({ signal }) => fetchEvaluateursDirectory(filters, signal),
    staleTime: 30_000,
  });
}
