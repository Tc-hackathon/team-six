import { z } from 'zod';

export const offreStatusSchema = z.enum([
  'OFFRE_EN_PREPARATION',
  'STRATEGIE_A_VALIDER',
  'REVISION_STRATEGIE_DEMANDEE',
  'OUVERTE_PRESELECTION',
  'EN_EVALUATION',
  'EN_SYNTHESE',
  'EN_DECISION_FINALE',
  'DESACCORD_A_ARBITRER',
  'CLOTUREE_RETENUE',
  'CLOTUREE_SANS_SUITE',
]);
export type OffreStatus = z.infer<typeof offreStatusSchema>;

export const canalDiffusionSchema = z.enum([
  'DIFFUSION_INTERNE',
  'PLATEFORME_EMPLOI',
  'RESEAUX_PROFESSIONNELS',
  'CABINET_SPECIALISE',
]);
export type CanalDiffusion = z.infer<typeof canalDiffusionSchema>;

export const strategieStatusSchema = z.enum(['PROPOSEE', 'VALIDEE', 'REVISION_STRATEGIE_DEMANDEE']);
export type StrategieStatus = z.infer<typeof strategieStatusSchema>;

export const typePieceRequiseSchema = z.enum(['cv', 'lettre', 'diplome', 'certificat', 'autre']);
export type TypePieceRequise = z.infer<typeof typePieceRequiseSchema>;

export const strategieValidationDecisionSchema = z.enum(['VALIDER', 'REVISION_STRATEGIE_DEMANDEE']);
export type StrategieValidationDecision = z.infer<typeof strategieValidationDecisionSchema>;

export const offreVersionReadSchema = z.object({
  id: z.number().int(),
  offre_id: z.number().int(),
  numero: z.number().int(),
  fiche_version_id: z.number().int(),
  intitule: z.string(),
  missions: z.string(),
  lieu: z.string(),
  qualifications: z.string(),
  conditions: z.string(),
  pieces_requises: z.array(typePieceRequiseSchema),
  motif_modification: z.string().nullable(),
  author_id: z.number().int(),
  created_at: z.string(),
});
export type OffreVersionRead = z.infer<typeof offreVersionReadSchema>;

export const diffusionStrategyReadSchema = z.object({
  id: z.number().int(),
  offre_id: z.number().int(),
  canaux: z.array(canalDiffusionSchema),
  justification: z.string(),
  cabinet_id: z.number().int().nullable(),
  cabinet_nom_ou_type: z.string().nullable(),
  motif_penurie: z.string().nullable(),
  delai_budget_indicatif: z.string().nullable(),
  statut: strategieStatusSchema,
  motif_revision: z.string().nullable(),
  proposee_par: z.number().int(),
  validee_par: z.number().int().nullable(),
  validee_le: z.string().nullable(),
  created_at: z.string(),
});
export type DiffusionStrategyRead = z.infer<typeof diffusionStrategyReadSchema>;

export const offreSummaryReadSchema = z.object({
  id: z.number().int(),
  demande_id: z.number().int(),
  department_id: z.number().int().nullable(),
  recruteur_id: z.number().int(),
  fiche_version_id: z.number().int(),
  statut: offreStatusSchema,
  statut_libelle: z.string(),
  version_courante: z.number().int(),
  intitule_courant: z.string(),
  lieu_courant: z.string(),
  canaux_courants: z.array(canalDiffusionSchema),
  strategie_statut: strategieStatusSchema.nullable(),
  created_at: z.string(),
});
export type OffreSummaryRead = z.infer<typeof offreSummaryReadSchema>;

export const offreListReadSchema = z.object({
  items: z.array(offreSummaryReadSchema),
  total: z.number().int(),
  limit: z.number().int(),
  offset: z.number().int(),
  counts_by_status: z.record(z.string(), z.number().int()),
});
export type OffreListRead = z.infer<typeof offreListReadSchema>;

export const offreDetailReadSchema = z.object({
  id: z.number().int(),
  demande_id: z.number().int(),
  department_id: z.number().int().nullable(),
  recruteur_id: z.number().int(),
  fiche_version_id: z.number().int(),
  statut: offreStatusSchema,
  statut_libelle: z.string(),
  version_courante: z.number().int(),
  created_at: z.string(),
  current_version: offreVersionReadSchema,
  versions: z.array(offreVersionReadSchema),
  strategie_courante: diffusionStrategyReadSchema.nullable(),
  strategies: z.array(diffusionStrategyReadSchema),
});
export type OffreDetailRead = z.infer<typeof offreDetailReadSchema>;

export const validerStrategiePayloadSchema = z
  .object({
    decision: strategieValidationDecisionSchema,
    motif_revision: z.string().trim().max(2000).nullable().optional(),
  })
  .superRefine((value, ctx) => {
    if (
      value.decision === 'REVISION_STRATEGIE_DEMANDEE' &&
      (!value.motif_revision || value.motif_revision.trim().length < 3)
    ) {
      ctx.addIssue({
        code: 'custom',
        path: ['motif_revision'],
        message: 'Le motif de révision est obligatoire (au moins 3 caractères).',
      });
    }
  });
export type ValiderStrategiePayload = z.infer<typeof validerStrategiePayloadSchema>;

export const CANAL_DIFFUSION_LABELS: Readonly<Record<CanalDiffusion, string>> = {
  DIFFUSION_INTERNE: 'Diffusion interne',
  PLATEFORME_EMPLOI: 'Plateforme d’emploi',
  RESEAUX_PROFESSIONNELS: 'Réseaux professionnels',
  CABINET_SPECIALISE: 'Cabinet spécialisé',
};

export const PIECE_REQUISE_LABELS: Readonly<Record<TypePieceRequise, string>> = {
  cv: 'CV',
  lettre: 'Lettre de motivation',
  diplome: 'Diplôme',
  certificat: 'Certificat',
  autre: 'Autre pièce',
};
