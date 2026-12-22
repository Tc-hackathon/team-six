import { type SyntheticEvent, useMemo, useState } from 'react';

import { ApiError } from '@/shared/api/http';
import { CheckCircleIcon, ClipboardCheckIcon } from '@/shared/ui/Icons';
import { EmptyState, ErrorState, LoadingState } from '@/shared/ui/StateViews';
import { StatusBadge } from '@/shared/ui/StatusBadge';

import { CriteriaOrderer } from './CriteriaOrderer';
import { useDemandeDetail, useDemandes, useUpdateDemandeGrilleMutation } from './api';
import {
  type EditableCriterion,
  computeAutoWeights,
  computeWeightsTotal,
  formatWeightPercent,
} from './schemas';

export interface ManagerEvaluationGridBuilderProps {
  initialDemandeId?: number | null;
}

export function ManagerEvaluationGridBuilder({
  initialDemandeId = null,
}: ManagerEvaluationGridBuilderProps) {
  const listQuery = useDemandes();
  const nonRefused = useMemo(
    () => (listQuery.data?.items ?? []).filter((item) => !item.est_refusee),
    [listQuery.data],
  );

  const [selectedDemandeId, setSelectedDemandeId] = useState<number | null>(initialDemandeId);

  const resolvedDemandeId = useMemo(() => {
    if (selectedDemandeId !== null && nonRefused.some((item) => item.id === selectedDemandeId)) {
      return selectedDemandeId;
    }
    const validated = nonRefused.find((item) => item.statut === 'OFFRE_EN_PREPARATION');
    return validated?.id ?? nonRefused[0]?.id ?? null;
  }, [nonRefused, selectedDemandeId]);

  const detailQuery = useDemandeDetail(resolvedDemandeId);
  const updateGrilleMutation = useUpdateDemandeGrilleMutation();

  const currentVersion = useMemo(() => {
    const detail = detailQuery.data;
    if (!detail || detail.versions.length === 0) return null;
    return (
      detail.versions.find((v) => v.numero === detail.version_courante) ??
      detail.versions[detail.versions.length - 1] ??
      null
    );
  }, [detailQuery.data]);

  const [hydratedKey, setHydratedKey] = useState<string | null>(null);
  const [criteria, setCriteria] = useState<EditableCriterion[]>([]);
  const [weightMode, setWeightMode] = useState<'auto' | 'manual'>('auto');
  const [motif, setMotif] = useState("Définition de la grille d'évaluation unique du poste");
  const [formError, setFormError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const expectedKey = currentVersion
    ? `${String(currentVersion.demande_id)}:${String(currentVersion.id)}`
    : null;
  if (currentVersion && expectedKey && hydratedKey !== expectedKey) {
    setHydratedKey(expectedKey);
    const sorted = [...currentVersion.criteres].sort((a, b) => a.rang - b.rang);
    setCriteria(
      sorted.map((crit, index) => ({
        clientId: `crit-${String(crit.id)}-${String(index)}`,
        libelle: crit.libelle,
        competence_id: crit.competence_id,
        categorie: crit.categorie,
        mode_verification: crit.mode_verification,
        description: crit.description ?? '',
        manualWeight: crit.poids,
      })),
    );
    setWeightMode('manual');
    setFormError(null);
  }

  if (listQuery.isPending) {
    return <LoadingState label="Chargement de vos postes et grilles d’évaluation…" compact />;
  }

  if (listQuery.isError) {
    return (
      <ErrorState
        title="Impossible de charger vos postes"
        message={
          listQuery.error instanceof ApiError
            ? listQuery.error.detail
            : 'Erreur lors du chargement de vos demandes de recrutement.'
        }
        onRetry={() => {
          void listQuery.refetch();
        }}
      />
    );
  }

  if (nonRefused.length === 0 || resolvedDemandeId === null) {
    return (
      <EmptyState
        icon={<ClipboardCheckIcon size={20} />}
        title="Aucun poste actif trouvé"
        description="Créez d’abord une demande de recrutement afin de définir la grille d’évaluation unique associée au poste."
      />
    );
  }

  function handleSubmit(event: SyntheticEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (resolvedDemandeId === null) return;
    setFormError(null);
    setSuccessMsg(null);

    if (criteria.length === 0) {
      setFormError('Ajoutez au moins un critère d’évaluation pour ce poste.');
      return;
    }

    const hasIndispensable = criteria.some((item) => item.categorie === 'INDISPENSABLE');
    if (!hasIndispensable) {
      setFormError('Au moins un critère INDISPENSABLE est obligatoire (RG-01).');
      return;
    }

    const autoWeights = computeAutoWeights(criteria.length);
    if (weightMode === 'manual') {
      const total = computeWeightsTotal(criteria.map((c) => c.manualWeight));
      if (Math.round(total * 100) !== 10000) {
        setFormError(
          `La somme des pondérations manuelles doit égaler exactement 100 % (actuellement ${formatWeightPercent(total)}).`,
        );
        return;
      }
    }

    const payloadCriteres = criteria.map((item, idx) => ({
      libelle: item.libelle.trim(),
      competence_id: item.competence_id,
      categorie: item.categorie,
      rang: idx + 1,
      poids: weightMode === 'manual' ? item.manualWeight : (autoWeights[idx] ?? null),
      mode_verification: item.mode_verification,
      description: (item.description ?? '').trim() || null,
    }));

    updateGrilleMutation.mutate(
      {
        demandeId: resolvedDemandeId,
        criteres: payloadCriteres,
        motif_modification:
          motif.trim().length >= 3
            ? motif.trim()
            : "Définition de la grille d'évaluation unique du poste",
      },
      {
        onSuccess: (updated) => {
          setSuccessMsg(
            `Grille d’évaluation unique enregistrée (version v${String(updated.version_courante)}) et synchronisée avec tous les évaluateurs opérationnels de ce poste.`,
          );
        },
        onError: (err) => {
          setFormError(
            err instanceof ApiError
              ? err.detail
              : 'Impossible d’enregistrer la grille d’évaluation.',
          );
        },
      },
    );
  }

  return (
    <section
      className="drh-detail-card"
      aria-label="Création et gestion de la grille d’évaluation unique du poste"
    >
      <header className="drh-detail-card__header">
        <div>
          <div className="drh-detail-card__eyebrow">
            <span>Grille d’évaluation unique · Manager</span>
            {detailQuery.data ? (
              <span className="drh-version-pill">v{detailQuery.data.version_courante}</span>
            ) : null}
          </div>
          <h3 className="drh-detail-card__title">
            {currentVersion?.intitule ?? `Demande #${String(resolvedDemandeId)}`}
          </h3>
        </div>
        {detailQuery.data ? <StatusBadge status={detailQuery.data.statut} /> : null}
      </header>

      <div className="drh-callout drh-callout--neutral">
        <p className="drh-callout__text" style={{ margin: 0 }}>
          Cette grille est <strong>unique pour ce poste</strong> : tous les candidats seront évalués
          sur exactement ces mêmes critères pondérés, reçus automatiquement par les évaluateurs
          opérationnels lors de leurs entretiens.
        </p>
      </div>

      {nonRefused.length > 1 ? (
        <div className="drh-field">
          <label className="drh-field-label" htmlFor="mgr-grid-demande-select">
            Poste concerné
          </label>
          <select
            id="mgr-grid-demande-select"
            className="drh-select"
            value={resolvedDemandeId}
            onChange={(event) => {
              setSelectedDemandeId(Number(event.target.value));
              setSuccessMsg(null);
              setFormError(null);
            }}
          >
            {nonRefused.map((item) => (
              <option key={item.id} value={item.id}>
                #{item.id} — {item.intitule_courant} ({item.statut_libelle})
              </option>
            ))}
          </select>
        </div>
      ) : null}

      {detailQuery.isPending ? (
        <LoadingState label="Chargement des critères du poste…" compact />
      ) : detailQuery.isError ? (
        <ErrorState
          title="Impossible de charger les critères du poste"
          message={
            detailQuery.error instanceof ApiError
              ? detailQuery.error.detail
              : 'Erreur de chargement.'
          }
          onRetry={() => {
            void detailQuery.refetch();
          }}
        />
      ) : (
        <form className="drh-decision-form" onSubmit={handleSubmit} noValidate>
          <CriteriaOrderer
            criteria={criteria}
            weightMode={weightMode}
            onChangeCriteria={(next) => {
              setCriteria(next);
              setFormError(null);
              setSuccessMsg(null);
            }}
            onChangeWeightMode={setWeightMode}
            error={formError}
            disabled={updateGrilleMutation.isPending}
          />

          <div className="drh-field">
            <label className="drh-field-label" htmlFor="mgr-grid-motif">
              Motif de mise à jour (traçabilité versionnée)
            </label>
            <input
              id="mgr-grid-motif"
              type="text"
              className="drh-input"
              value={motif}
              onChange={(event) => {
                setMotif(event.target.value);
              }}
              disabled={updateGrilleMutation.isPending}
            />
          </div>

          {successMsg ? (
            <div className="drh-banner drh-banner--success" role="status">
              <CheckCircleIcon size={15} />
              <span>{successMsg}</span>
            </div>
          ) : null}

          <div className="drh-form-actions">
            <button
              type="submit"
              className="btn btn--primary"
              disabled={updateGrilleMutation.isPending}
            >
              {updateGrilleMutation.isPending
                ? 'Enregistrement…'
                : 'Enregistrer la grille d’évaluation du poste'}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
