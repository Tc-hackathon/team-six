import {
  type KeyboardEvent,
  type PointerEvent as ReactPointerEvent,
  useEffect,
  useRef,
} from 'react';

import { AuditTimelinePanel } from '@/modules/audit';
import { DrhDecisionsPanel } from '@/modules/decisions';
import {
  DrhReviewPanel,
  ManagerDecisionsPanel,
  ManagerDemandeDrawer,
  ManagerDemandesPanel,
} from '@/modules/demandes';
import { DocumentViewerDrawer, parseDocumentViewerPayload } from '@/modules/documents';
import { DrhStrategyReviewPanel } from '@/modules/offres';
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
