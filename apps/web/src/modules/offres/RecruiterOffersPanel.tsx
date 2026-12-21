import { useMemo, useState } from 'react';

import { ApiError } from '@/shared/api/http';
import { setActiveOffreContext, usePanelState } from '@/shared/panelStore';
import { AlertTriangleIcon, BriefcaseIcon } from '@/shared/ui/Icons';
import { EmptyState, ErrorState, LoadingState } from '@/shared/ui/StateViews';
import { StatusBadge } from '@/shared/ui/StatusBadge';

import { OfferAndStrategyDrawer, type StrategyPrefill } from './OfferAndStrategyDrawer';
import { useOffresQuery } from './api';
import type { OffreStatus, OffreSummaryRead } from './schemas';

export interface RecruiterOffersPanelProps {
  initialOffreId?: number | null;
  prefillStrategy?: StrategyPrefill | null;
}

export function RecruiterOffersPanel({
  initialOffreId = null,
  prefillStrategy = null,
}: RecruiterOffersPanelProps) {
  const { activeOffreId } = usePanelState();
  const [statutFilter, setStatutFilter] = useState<OffreStatus | ''>('');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedId, setSelectedId] = useState<number | null>(initialOffreId ?? activeOffreId);

  const listQuery = useOffresQuery({
    statut: statutFilter,
    q: searchQuery,
    limit: 50,
  });

  const sortedItems = useMemo(() => {
    const items = listQuery.data?.items ?? [];
    const priority = (status: OffreStatus): number => {
      if (status === 'REVISION_STRATEGIE_DEMANDEE') return 0;
      if (status === 'OFFRE_EN_PREPARATION') return 1;
      if (status === 'OUVERTE_PRESELECTION') return 2;
      if (status === 'EN_SYNTHESE') return 3;
      if (status === 'STRATEGIE_A_VALIDER') return 4;
      return 5;
    };
    return [...items].sort((a, b) => priority(a.statut) - priority(b.statut));
  }, [listQuery.data]);

  const resolvedSelectedId = useMemo(() => {
    if (selectedId !== null && sortedItems.some((item) => item.id === selectedId)) {
      return selectedId;
    }
    return sortedItems[0]?.id ?? null;
  }, [selectedId, sortedItems]);

  const counts = listQuery.data?.counts_by_status ?? {};
  const revisionCount = counts.REVISION_STRATEGIE_DEMANDEE ?? 0;
  const openCount = counts.OUVERTE_PRESELECTION ?? 0;
  const synthCount = counts.EN_SYNTHESE ?? 0;

  function handleSelectOffer(offre: OffreSummaryRead) {
    setSelectedId(offre.id);
    setActiveOffreContext(offre.id, offre.intitule_courant);
  }

  return (
    <div className="drh-panel">
      <div className="drh-panel__intro">
        <div className="drh-kpi-strip">
          <span className="drh-kpi-pill">
            <strong>{listQuery.data?.total ?? 0}</strong> offre
            {(listQuery.data?.total ?? 0) > 1 ? 's' : ''}
          </span>
          {revisionCount > 0 ? (
            <span className="drh-kpi-pill rec-kpi-pill--warning">
              <AlertTriangleIcon size={12} />
              <strong>{revisionCount}</strong> révision{revisionCount > 1 ? 's' : ''} demandée
              {revisionCount > 1 ? 's' : ''}
            </span>
          ) : null}
          <span className="drh-kpi-pill">
            <strong>{openCount}</strong> en présélection
          </span>
          <span className="drh-kpi-pill">
            <strong>{synthCount}</strong> en synthèse
          </span>
        </div>

        <div className="drh-filters">
          <div className="drh-filter-field">
            <label htmlFor="rec-offres-search">Rechercher</label>
            <input
              id="rec-offres-search"
              type="search"
              className="drh-input"
              placeholder="Intitulé ou lieu…"
              value={searchQuery}
              onChange={(event) => {
                setSearchQuery(event.target.value);
              }}
            />
          </div>

          <div className="drh-filter-field">
            <label htmlFor="rec-offres-statut">Statut</label>
            <select
              id="rec-offres-statut"
              className="drh-select"
              value={statutFilter}
              onChange={(event) => {
                setStatutFilter(event.target.value as OffreStatus | '');
              }}
            >
              <option value="">Tous les statuts</option>
              <option value="REVISION_STRATEGIE_DEMANDEE">Révision stratégie demandée</option>
              <option value="OFFRE_EN_PREPARATION">Offre en préparation</option>
              <option value="STRATEGIE_A_VALIDER">Stratégie à valider</option>
              <option value="OUVERTE_PRESELECTION">Ouverte · présélection</option>
              <option value="EN_EVALUATION">En évaluation</option>
              <option value="EN_SYNTHESE">En synthèse</option>
              <option value="EN_DECISION_FINALE">En décision finale</option>
              <option value="CLOTUREE_RETENUE">Clôturée · retenue</option>
            </select>
          </div>
        </div>
      </div>

      {listQuery.isPending ? (
        <LoadingState label="Chargement de vos recrutements…" compact />
      ) : listQuery.isError ? (
        <ErrorState
          title="Impossible de charger vos offres"
          message={
            listQuery.error instanceof ApiError
              ? listQuery.error.detail
              : 'Erreur lors de la récupération des offres.'
          }
          onRetry={() => {
            void listQuery.refetch();
          }}
        />
      ) : sortedItems.length === 0 ? (
        <EmptyState
          icon={<BriefcaseIcon size={20} />}
          title="Aucune offre dans ce filtre"
          description="Modifiez vos filtres ou attendez la validation d’une demande par la DRH."
        />
      ) : (
        <>
          <ul className="drh-list" aria-label="Mes recrutements actifs">
            {sortedItems.map((offre) => {
              const isSelected = offre.id === resolvedSelectedId;
              const isChatContext = activeOffreId === offre.id;
              return (
                <li key={offre.id}>
                  <button
                    type="button"
                    className={`drh-list-card${isSelected ? ' is-selected' : ''}`}
                    aria-pressed={isSelected}
                    onClick={() => {
                      handleSelectOffer(offre);
                    }}
                  >
                    <div className="drh-list-card__top">
                      <span className="drh-list-card__title">{offre.intitule_courant}</span>
                      <StatusBadge status={offre.statut} />
                    </div>
                    <div className="drh-list-card__meta">
                      <span>Offre #{offre.id}</span>
                      <span>{offre.lieu_courant}</span>
                      <span className="drh-version-pill">v{offre.version_courante}</span>
                      {offre.statut === 'REVISION_STRATEGIE_DEMANDEE' ? (
                        <span className="drh-cabinet-pill">Action requise</span>
                      ) : null}
                      {isChatContext ? (
                        <span className="rec-chat-ctx-pill">Contexte chat actif</span>
                      ) : null}
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>

          {resolvedSelectedId !== null ? (
            <OfferAndStrategyDrawer
              key={resolvedSelectedId}
              offreId={resolvedSelectedId}
              prefillStrategy={initialOffreId === resolvedSelectedId ? prefillStrategy : null}
            />
          ) : null}
        </>
      )}
    </div>
  );
}
