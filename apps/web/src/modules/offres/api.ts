import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiGet, apiPost } from '@/shared/api/http';

import {
  type OffreDetailRead,
  type OffreListRead,
  type OffreStatus,
  type ValiderStrategiePayload,
  offreDetailReadSchema,
  offreListReadSchema,
  validerStrategiePayloadSchema,
} from './schemas';

export interface OffresListFilters {
  statut?: OffreStatus | '';
  demandeId?: number | null;
  q?: string;
  limit?: number;
  offset?: number;
}

export const offresKeys = {
  all: ['offres'] as const,
  list: (filters: OffresListFilters) => ['offres', 'list', filters] as const,
  detail: (offreId: number) => ['offres', 'detail', offreId] as const,
};

function buildOffresQueryString(filters: OffresListFilters): string {
  const params = new URLSearchParams();
  if (filters.statut) {
    params.set('statut', filters.statut);
  }
  if (filters.demandeId !== undefined && filters.demandeId !== null) {
    params.set('demande_id', String(filters.demandeId));
  }
  if (filters.q && filters.q.trim().length > 0) {
    params.set('q', filters.q.trim());
  }
  params.set('limit', String(filters.limit ?? 50));
  if (filters.offset && filters.offset > 0) {
    params.set('offset', String(filters.offset));
  }
  const qs = params.toString();
  return qs ? `?${qs}` : '';
}

export function fetchOffres(
  filters: OffresListFilters = {},
  signal?: AbortSignal,
): Promise<OffreListRead> {
  return apiGet(`/offres${buildOffresQueryString(filters)}`, offreListReadSchema, { signal });
}

export function fetchOffreDetail(offreId: number, signal?: AbortSignal): Promise<OffreDetailRead> {
  return apiGet(`/offres/${String(offreId)}`, offreDetailReadSchema, { signal });
}

export function postValiderStrategie(
  offreId: number,
  payload: ValiderStrategiePayload,
): Promise<OffreDetailRead> {
  const validated = validerStrategiePayloadSchema.parse(payload);
  return apiPost(
    `/offres/${String(offreId)}/strategie/valider`,
    {
      decision: validated.decision,
      motif_revision:
        validated.motif_revision && validated.motif_revision.length > 0
          ? validated.motif_revision
          : null,
    },
    offreDetailReadSchema,
  );
}

export function useOffresQuery(filters: OffresListFilters = {}) {
  return useQuery({
    queryKey: offresKeys.list(filters),
    queryFn: ({ signal }) => fetchOffres(filters, signal),
    staleTime: 15_000,
  });
}

export function useOffreDetailQuery(offreId: number | null) {
  return useQuery({
    queryKey: offresKeys.detail(offreId ?? 0),
    queryFn: ({ signal }) => {
      if (offreId === null) {
        return Promise.reject(new Error('Identifiant d’offre manquant.'));
      }
      return fetchOffreDetail(offreId, signal);
    },
    enabled: offreId !== null,
    staleTime: 10_000,
  });
}

export function useValiderStrategieMutation(offreId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ValiderStrategiePayload) => postValiderStrategie(offreId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(offresKeys.detail(updated.id), updated);
      void queryClient.invalidateQueries({ queryKey: offresKeys.all });
      void queryClient.invalidateQueries({ queryKey: ['audit'] });
    },
  });
}
