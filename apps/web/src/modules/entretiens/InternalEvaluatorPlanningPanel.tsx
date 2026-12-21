import { useMemo, useState } from 'react';

import { ApiError } from '@/shared/api/http';
import { prefillChatPrompt } from '@/shared/panelStore';
import { AlertTriangleIcon, CalendarIcon, ClockIcon, MessageIcon } from '@/shared/ui/Icons';
import { EmptyState, ErrorState, LoadingState } from '@/shared/ui/StateViews';
import { StatusBadge } from '@/shared/ui/StatusBadge';

import { useDisponibilitesQuery, useEntretiensQuery } from './api';
import {
  type AvailabilitySlotRead,
  ENTRETIEN_MODALITE_LABELS,
  ENTRETIEN_TYPE_LABELS,
  type EntretienRead,
  type StatutEntretien,
} from './schemas';

function formatSlotRange(debutIso: string, finIso: string): string {
  const start = new Date(debutIso);
  const end = new Date(finIso);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) {
    return `${debutIso} – ${finIso}`;
  }
  const day = new Intl.DateTimeFormat('fr-FR', {
    weekday: 'short',
    day: '2-digit',
    month: 'short',
  }).format(start);
  const t1 = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit' }).format(start);
  const t2 = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit' }).format(end);
  return `${day} · ${t1}–${t2}`;
}

function intervalsOverlap(aStart: string, aEnd: string, bStart: string, bEnd: string): boolean {
  const s1 = new Date(aStart).getTime();
  const e1 = new Date(aEnd).getTime();
  const s2 = new Date(bStart).getTime();
  const e2 = new Date(bEnd).getTime();
  return s1 < e2 && s2 < e1;
}

function detectFlags(
  item: EntretienRead,
  allItems: readonly EntretienRead[],
  unavailabilities: readonly AvailabilitySlotRead[],
): { hasConflict: boolean; hasWithdrawal: boolean } {
  if (item.statut === 'ANNULE') {
    return { hasConflict: false, hasWithdrawal: false };
  }
  const activeEvaluatorIds = new Set(
    item.assignments.filter((a) => a.status !== 'REVOQUEE').map((a) => a.evaluator_id),
  );
  const hasRevokedAssignment = item.assignments.some((a) => a.status === 'REVOQUEE');

  const hasConflict = allItems.some((other) => {
    if (other.id === item.id || other.statut === 'ANNULE') return false;
    const sharesEvaluator = other.assignments.some(
      (a) => a.status !== 'REVOQUEE' && activeEvaluatorIds.has(a.evaluator_id),
    );
    return sharesEvaluator && intervalsOverlap(item.debut, item.fin, other.debut, other.fin);
  });

  const overlapsUnavailability = unavailabilities.some(
    (slot) =>
      !slot.disponible &&
      activeEvaluatorIds.has(slot.user_id) &&
      intervalsOverlap(item.debut, item.fin, slot.debut, slot.fin),
  );

  return {
    hasConflict,
    hasWithdrawal:
      overlapsUnavailability || (hasRevokedAssignment && item.statut === 'REPORT_A_TRAITER'),
  };
}

export interface InternalEvaluatorPlanningPanelProps {
  initialOffreId?: number | null;
}

export function InternalEvaluatorPlanningPanel({
  initialOffreId = null,
}: InternalEvaluatorPlanningPanelProps) {
  const [statutFilter, setStatutFilter] = useState<StatutEntretien | ''>('');
  const [chatNotice, setChatNotice] = useState<string | null>(null);

  const entretiensQuery = useEntretiensQuery({
    offreId: initialOffreId,
    statut: statutFilter,
    limit: 50,
  });
  const unavailQuery = useDisponibilitesQuery({ disponible: false, limit: 100 });

  const items = useMemo(() => entretiensQuery.data?.items ?? [], [entretiensQuery.data]);
  const unavailabilities = useMemo(() => unavailQuery.data?.items ?? [], [unavailQuery.data]);

  const enriched = useMemo(() => {
    const priority: Readonly<Record<StatutEntretien, number>> = {
      REPORT_A_TRAITER: 0,
      PROPOSE: 1,
      REPROGRAMME: 2,
      CONFIRME: 3,
      REALISE: 4,
      ANNULE: 5,
    };
    return [...items]
      .sort((a, b) => priority[a.statut] - priority[b.statut])
      .map((item) => ({
        item,
        ...detectFlags(item, items, unavailabilities),
      }));
  }, [items, unavailabilities]);

  const reportCount = enriched.filter((entry) => entry.item.statut === 'REPORT_A_TRAITER').length;
  const confirmedCount = enriched.filter((entry) => entry.item.statut === 'CONFIRME').length;
  const alertCount = enriched.filter((entry) => entry.hasConflict || entry.hasWithdrawal).length;

  function handleReplanInChat(item: EntretienRead, reason: string) {
    const prompt = `Replanifier l’entretien #${String(item.id)} (candidature #${String(item.candidature_id)}, statut ${item.statut}) — ${reason}. Propose de nouvelles plages Option B sans conflit.`;
    prefillChatPrompt(prompt);
    setChatNotice(`Instruction pré-remplie dans le chat pour l’entretien #${String(item.id)}.`);
  }

  return (
    <div className="drh-panel">
      <div className="drh-panel__intro">
        <div className="drh-kpi-strip">
          <span className="drh-kpi-pill">
            <strong>{confirmedCount}</strong> confirmé{confirmedCount > 1 ? 's' : ''}
          </span>
          {reportCount > 0 ? (
            <span className="drh-kpi-pill rec-kpi-pill--warning">
              <AlertTriangleIcon size={12} />
              <strong>{reportCount}</strong> report{reportCount > 1 ? 's' : ''} à traiter
            </span>
          ) : null}
          {alertCount > 0 ? (
            <span className="drh-kpi-pill eval-kpi-pill--danger">
              <strong>{alertCount}</strong> conflit / désistement
            </span>
          ) : null}
        </div>

        <div className="drh-filter-field">
          <label htmlFor="eval-planning-statut">Filtrer par statut</label>
          <select
            id="eval-planning-statut"
            className="drh-select"
            value={statutFilter}
            onChange={(event) => {
              setStatutFilter(event.target.value as StatutEntretien | '');
            }}
          >
            <option value="">Tous les entretiens</option>
            <option value="REPORT_A_TRAITER">Report à traiter</option>
            <option value="PROPOSE">Créneau proposé</option>
            <option value="CONFIRME">Confirmé</option>
            <option value="REPROGRAMME">Reprogrammé</option>
            <option value="REALISE">Réalisé</option>
            <option value="ANNULE">Annulé</option>
          </select>
        </div>
      </div>

      {chatNotice ? (
        <div className="drh-banner drh-banner--success" role="status">
          <MessageIcon size={15} />
          <span>{chatNotice}</span>
        </div>
      ) : null}

      {entretiensQuery.isPending ? (
        <LoadingState label="Chargement du planning unifié…" compact />
      ) : entretiensQuery.isError ? (
        <ErrorState
          title="Impossible de charger le planning"
          message={
            entretiensQuery.error instanceof ApiError
              ? entretiensQuery.error.detail
              : 'Erreur lors du chargement des entretiens.'
          }
          onRetry={() => {
            void entretiensQuery.refetch();
          }}
        />
      ) : enriched.length === 0 ? (
        <EmptyState
          icon={<CalendarIcon size={20} />}
          title="Aucun entretien planifié"
          description="Les créneaux confirmés, plages proposées et demandes de report apparaîtront ici."
        />
      ) : (
        <ul className="drh-list" aria-label="Planning unifié des entretiens">
          {enriched.map(({ item, hasConflict, hasWithdrawal }) => {
            const activeSlotsCount = item.proposed_slots.filter(
              (s) => s.statut === 'PROPOSE',
            ).length;
            const needsAction = item.statut === 'REPORT_A_TRAITER' || hasConflict || hasWithdrawal;
            const reason = hasWithdrawal
              ? 'désistement évaluateur détecté'
              : hasConflict
                ? 'conflit horaire détecté'
                : item.statut === 'REPORT_A_TRAITER'
                  ? 'report demandé par le candidat'
                  : 'ajustement de créneau';

            return (
              <li
                key={item.id}
                className={`eval-plan-card${needsAction ? ' eval-plan-card--alert' : ''}`}
              >
                <div className="drh-list-card__top">
                  <div>
                    <div className="drh-detail-card__eyebrow">
                      <span>Entretien #{item.id}</span>
                      <span>Candidature #{item.candidature_id}</span>
                      {item.offre_id ? <span>Offre #{item.offre_id}</span> : null}
                    </div>
                    <strong className="drh-list-card__title">
                      {ENTRETIEN_TYPE_LABELS[item.type]} · {formatSlotRange(item.debut, item.fin)}
                    </strong>
                  </div>
                  <StatusBadge status={item.statut} />
                </div>

                <div className="eval-badges-row">
                  <span className="drh-chip">
                    <ClockIcon size={12} /> {item.duree_minutes} min ·{' '}
                    {ENTRETIEN_MODALITE_LABELS[item.modalite]}
                  </span>
                  {activeSlotsCount > 0 ? (
                    <span className="drh-version-pill">
                      {activeSlotsCount} plage{activeSlotsCount > 1 ? 's' : ''} Option B
                    </span>
                  ) : null}
                  {hasConflict ? (
                    <span className="eval-flag-pill eval-flag-pill--danger">Conflit</span>
                  ) : null}
                  {hasWithdrawal ? (
                    <span className="eval-flag-pill eval-flag-pill--danger">Désistement</span>
                  ) : null}
                </div>

                {item.commentaire_candidat ? (
                  <p className="eval-note-quote">Note candidat : « {item.commentaire_candidat} »</p>
                ) : null}

                {item.statut !== 'ANNULE' && item.statut !== 'REALISE' ? (
                  <div className="eval-card-actions">
                    <button
                      type="button"
                      className={
                        needsAction ? 'btn btn--warning btn--sm' : 'btn btn--secondary btn--sm'
                      }
                      onClick={() => {
                        handleReplanInChat(item, reason);
                      }}
                    >
                      <MessageIcon size={13} />
                      <span>Replanifier dans le chat</span>
                    </button>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
