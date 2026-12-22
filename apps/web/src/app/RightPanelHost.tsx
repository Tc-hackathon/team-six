import {
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  useEffect,
  useRef,
} from 'react';

import { AnalyticsDashboardPanel } from '@/modules/analytics';
import { AuditTimelinePanel } from '@/modules/audit';
import { AccountSecurityPanel, AdminUsersPanel } from '@/modules/auth';
import { CandidaturesPanel, SynthesisPanel } from '@/modules/candidatures';
import { DrhDecisionsPanel } from '@/modules/decisions';
import {
  DrhReviewPanel,
  ManagerDecisionsPanel,
  ManagerDemandeDrawer,
  ManagerDemandesPanel,
} from '@/modules/demandes';
import { DocumentViewerDrawer, parseDocumentViewerPayload } from '@/modules/documents';
import {
  AvailabilityWithdrawalPanel,
  EvaluatorDirectoryPanel,
  InternalEvaluatorPlanningPanel,
  OperationalInterviewsPanel,
} from '@/modules/entretiens';
import { EvaluationGridDrawer } from '@/modules/evaluations';
import {
  type CanalDiffusion,
  DrhStrategyReviewPanel,
  RecruiterOffersPanel,
  type StrategyPrefill,
} from '@/modules/offres';
import {
  PANEL_MAX_WIDTH,
  PANEL_MIN_WIDTH,
  type PanelDescriptor,
  closePanel,
  setPanelWidth,
  usePanelState,
} from '@/shared/panelStore';
import { CloseIcon, PanelRightIcon } from '@/shared/ui/Icons';
import { EmptyState } from '@/shared/ui/StateViews';
import { StatusBadge } from '@/shared/ui/StatusBadge';

import { getPanelMetaByKind } from './navigationConfig';

function readNumericPayload(
  payload: Readonly<Record<string, unknown>> | undefined,
  keys: readonly string[],
): number | null {
  if (!payload) return null;
  for (const key of keys) {
    const raw = payload[key];
    if (typeof raw === 'number' && Number.isInteger(raw) && raw > 0) {
      return raw;
    }
    if (typeof raw === 'string') {
      const parsed = Number(raw);
      if (Number.isInteger(parsed) && parsed > 0) {
        return parsed;
      }
    }
  }
  return null;
}

function readStrategyPrefill(
  payload: Readonly<Record<string, unknown>> | undefined,
): StrategyPrefill | null {
  if (!payload) return null;
  const rawCanaux = payload.canaux;
  const allowedCanaux: ReadonlySet<string> = new Set([
    'DIFFUSION_INTERNE',
    'PLATEFORME_EMPLOI',
    'RESEAUX_PROFESSIONNELS',
    'CABINET_SPECIALISE',
  ]);
  const canaux = Array.isArray(rawCanaux)
    ? rawCanaux.filter(
        (item): item is CanalDiffusion => typeof item === 'string' && allowedCanaux.has(item),
      )
    : undefined;
  const justification =
    typeof payload.justification === 'string' ? payload.justification : undefined;
  const cabinetNom =
    typeof payload.cabinet_nom_ou_type === 'string' ? payload.cabinet_nom_ou_type : undefined;
  const motifPenurie =
    typeof payload.motif_penurie === 'string' ? payload.motif_penurie : undefined;
  const delaiBudget =
    typeof payload.delai_budget_indicatif === 'string' ? payload.delai_budget_indicatif : undefined;
  const cabinetId = readNumericPayload(payload, ['cabinet_id', 'cabinetId']);

  if (
    !canaux?.length &&
    !justification &&
    !cabinetNom &&
    !motifPenurie &&
    !delaiBudget &&
    cabinetId === null
  ) {
    return null;
  }

  return {
    canaux,
    justification,
    cabinet_id: cabinetId,
    cabinet_nom_ou_type: cabinetNom,
    motif_penurie: motifPenurie,
    delai_budget_indicatif: delaiBudget,
  };
}

function formatPayloadValue(value: unknown): string {
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  if (value === null || value === undefined) return '—';
  try {
    return JSON.stringify(value);
  } catch {
    return 'Valeur complexe';
  }
}

function readStringPayloadValue(
  payload: Readonly<Record<string, unknown>> | undefined,
  key: string,
): string | null {
  const raw = payload?.[key];
  return typeof raw === 'string' && raw.trim().length > 0 ? raw.trim() : null;
}

function readStringArrayPayload(
  payload: Readonly<Record<string, unknown>> | undefined,
  key: string,
): string[] {
  const raw = payload?.[key];
  if (!Array.isArray(raw)) return [];
  return raw.filter((item): item is string => typeof item === 'string' && item.trim().length > 0);
}

function renderSpecializedPanel(panel: PanelDescriptor) {
  switch (panel.kind) {
    case 'manager-demandes':
    case 'demande-detail':
      return <ManagerDemandesPanel key={panel.id} initialPayload={panel.payload} />;
    case 'manager-nouvelle-demande':
      return <ManagerDemandeDrawer key={panel.id} initialPayload={panel.payload} />;
    case 'manager-decisions':
      return <ManagerDecisionsPanel key={panel.id} initialPayload={panel.payload} />;
    case 'drh-demandes':
      return (
        <DrhReviewPanel
          key={panel.id}
          initialDemandeId={readNumericPayload(panel.payload, ['demande_id', 'demandeId'])}
        />
      );
    case 'drh-strategies':
      return (
        <DrhStrategyReviewPanel
          key={panel.id}
          initialOffreId={readNumericPayload(panel.payload, ['offre_id', 'offreId'])}
        />
      );
    case 'drh-decisions':
      return (
        <DrhDecisionsPanel
          key={panel.id}
          initialOffreId={readNumericPayload(panel.payload, ['offre_id', 'offreId'])}
          a8Summary={readStringPayloadValue(panel.payload, 'a8_summary')}
          a8Points={readStringArrayPayload(panel.payload, 'a8_points')}
        />
      );
    case 'drh-audit':
      return (
        <AuditTimelinePanel
          key={panel.id}
          initialDemandeId={readNumericPayload(panel.payload, ['demande_id', 'demandeId'])}
          initialOffreId={readNumericPayload(panel.payload, ['offre_id', 'offreId'])}
        />
      );
    case 'recruteur-offres':
    case 'offre-detail':
      return (
        <RecruiterOffersPanel
          key={panel.id}
          initialOffreId={readNumericPayload(panel.payload, ['offre_id', 'offreId'])}
          prefillStrategy={readStrategyPrefill(panel.payload)}
        />
      );
    case 'recruteur-candidatures':
      return (
        <CandidaturesPanel
          key={panel.id}
          initialOffreId={readNumericPayload(panel.payload, ['offre_id', 'offreId'])}
        />
      );
    case 'recruteur-synthese':
      return (
        <SynthesisPanel
          key={panel.id}
          initialOffreId={readNumericPayload(panel.payload, ['offre_id', 'offreId'])}
        />
      );
    case 'eval-interne-planning':
      return (
        <InternalEvaluatorPlanningPanel
          key={panel.id}
          initialOffreId={readNumericPayload(panel.payload, ['offre_id', 'offreId'])}
        />
      );
    case 'eval-interne-affectations':
      return <EvaluatorDirectoryPanel key={panel.id} />;
    case 'eval-ope-entretiens':
      return (
        <OperationalInterviewsPanel
          key={panel.id}
          initialEntretienId={readNumericPayload(panel.payload, ['entretien_id', 'entretienId'])}
        />
      );
    case 'eval-ope-disponibilites':
      return <AvailabilityWithdrawalPanel key={panel.id} />;
    case 'evaluation-grille':
      return (
        <EvaluationGridDrawer
          key={panel.id}
          entretienId={readNumericPayload(panel.payload, ['entretien_id', 'entretienId'])}
          candidatureId={readNumericPayload(panel.payload, ['candidature_id', 'candidatureId'])}
        />
      );
    case 'admin-users':
      return <AdminUsersPanel key={panel.id} />;
    case 'account-security':
      return <AccountSecurityPanel key={panel.id} />;
    case 'analytics-dashboard':
      return <AnalyticsDashboardPanel key={panel.id} />;
    case 'document-viewer': {
      const parsed = parseDocumentViewerPayload(panel.payload);
      return (
        <DocumentViewerDrawer
          key={panel.id}
          documentId={parsed.documentId}
          candidatureId={parsed.candidatureId}
          filename={parsed.filename}
          citation={parsed.citation}
        />
      );
    }
    default:
      return null;
  }
}

export function RightPanelHost() {
  const { activePanel, width } = usePanelState();
  const dragStateRef = useRef<{ startX: number; startWidth: number } | null>(null);

  useEffect(() => {
    if (!activePanel) return;

    function handleKeyDown(event: KeyboardEvent | globalThis.KeyboardEvent) {
      if (event.key === 'Escape') {
        closePanel();
      }
    }

    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [activePanel]);

  useEffect(() => {
    function handlePointerMove(event: PointerEvent) {
      const drag = dragStateRef.current;
      if (!drag) return;
      const delta = drag.startX - event.clientX;
      setPanelWidth(drag.startWidth + delta);
    }

    function handlePointerUp() {
      dragStateRef.current = null;
      document.body.classList.remove('is-resizing-panel');
    }

    window.addEventListener('pointermove', handlePointerMove);
    window.addEventListener('pointerup', handlePointerUp);
    window.addEventListener('pointercancel', handlePointerUp);
    return () => {
      window.removeEventListener('pointermove', handlePointerMove);
      window.removeEventListener('pointerup', handlePointerUp);
      window.removeEventListener('pointercancel', handlePointerUp);
      document.body.classList.remove('is-resizing-panel');
    };
  }, []);

  if (!activePanel) {
    return null;
  }

  const meta = getPanelMetaByKind(activePanel.kind);
  const PanelIcon = meta?.icon ?? PanelRightIcon;
  const specializedContent = renderSpecializedPanel(activePanel);
  const payloadEntries = activePanel.payload ? Object.entries(activePanel.payload) : [];

  function handleResizeStart(event: ReactPointerEvent<HTMLDivElement>) {
    event.preventDefault();
    dragStateRef.current = { startX: event.clientX, startWidth: width };
    document.body.classList.add('is-resizing-panel');
  }

  function handleResizeKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'ArrowLeft') {
      event.preventDefault();
      setPanelWidth(width + 24);
    } else if (event.key === 'ArrowRight') {
      event.preventDefault();
      setPanelWidth(width - 24);
    }
  }

  return (
    <aside
      className="right-panel"
      style={{ '--panel-width': `${String(width)}px` } as React.CSSProperties}
      role="complementary"
      aria-label={activePanel.title}
    >
      <div
        className="right-panel__resizer"
        role="separator"
        aria-orientation="vertical"
        aria-label="Redimensionner le panneau latéral"
        aria-valuemin={PANEL_MIN_WIDTH}
        aria-valuemax={PANEL_MAX_WIDTH}
        aria-valuenow={width}
        tabIndex={0}
        onPointerDown={handleResizeStart}
        onKeyDown={handleResizeKeyDown}
      />

      <header className="right-panel__header">
        <div className="right-panel__heading">
          <span className="right-panel__icon" aria-hidden="true">
            <PanelIcon size={17} />
          </span>
          <div className="right-panel__titles">
            <h2 className="right-panel__title">{activePanel.title}</h2>
            {activePanel.subtitle ? (
              <p className="right-panel__subtitle">{activePanel.subtitle}</p>
            ) : meta?.subtitle ? (
              <p className="right-panel__subtitle">{meta.subtitle}</p>
            ) : null}
          </div>
        </div>
        <button
          type="button"
          className="icon-btn"
          aria-label="Fermer le panneau"
          title="Fermer le panneau (Échap)"
          onClick={closePanel}
        >
          <CloseIcon size={18} />
        </button>
      </header>

      <div className="right-panel__body">
        {specializedContent ? (
          specializedContent
        ) : (
          <>
            {payloadEntries.length > 0 ? (
              <section className="panel-context-card" aria-label="Contexte transmis">
                <h3 className="panel-context-card__title">Contexte sélectionné</h3>
                <dl className="panel-context-card__list">
                  {payloadEntries.map(([key, value]) => (
                    <div key={key} className="panel-context-card__row">
                      <dt>{key}</dt>
                      <dd>
                        {key === 'statut' && typeof value === 'string' ? (
                          <StatusBadge status={value} />
                        ) : (
                          formatPayloadValue(value)
                        )}
                      </dd>
                    </div>
                  ))}
                </dl>
              </section>
            ) : null}

            <EmptyState
              icon={<PanelIcon size={20} />}
              title={meta?.label ?? activePanel.title}
              description={
                meta?.description ??
                'Ce panneau latéral est prêt à accueillir son module métier (formulaires, tableaux, planning, CV ou grilles).'
              }
              action={
                meta ? (
                  <span className="panel-slot-badge">Emplacement réservé · {meta.ownerTag}</span>
                ) : undefined
              }
            />
          </>
        )}
      </div>
    </aside>
  );
}
