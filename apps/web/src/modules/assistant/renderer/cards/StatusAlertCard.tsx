import {
  AlertTriangleIcon,
  ArrowRightIcon,
  HelpCircleIcon,
  ShieldIcon,
  XCircleIcon,
} from '@/shared/ui/Icons';

import type { StatusAlertCardProps, StatusAlertCode } from '../../schemas';

const CODE_LABELS: Readonly<Record<StatusAlertCode, string>> = {
  NOT_FOUND: 'Information introuvable',
  MISSING_PARAMETER: 'Information requise',
  FORBIDDEN: 'Accès non autorisé',
  ESCALATED: 'Escalade humaine',
  CLARIFICATION_REQUIRED: 'Précision requise',
  ERROR: 'Incident technique',
};

const PARAMETER_LABELS: Readonly<Record<string, string>> = {
  offre_id: 'Offre concernée',
  demande_id: 'Demande de recrutement',
  entretien_id: 'Entretien concerné',
  candidature_id: 'Dossier candidat',
  motif: 'Motif',
};

function AlertIcon({
  code,
  severity,
}: {
  code: StatusAlertCode;
  severity: 'info' | 'warning' | 'error';
}) {
  if (code === 'FORBIDDEN') return <ShieldIcon size={15} />;
  if (code === 'CLARIFICATION_REQUIRED' || code === 'MISSING_PARAMETER') {
    return <HelpCircleIcon size={15} />;
  }
  if (severity === 'error' || code === 'ERROR') return <XCircleIcon size={15} />;
  return <AlertTriangleIcon size={15} />;
}

export interface StatusAlertCardViewProps {
  props: StatusAlertCardProps;
  onSelectPrompt?: (prompt: string) => void;
}

export function StatusAlertCard({ props, onSelectPrompt }: StatusAlertCardViewProps) {
  const toneClass =
    props.code === 'FORBIDDEN' || props.severity === 'error'
      ? 'ai-card--alert-error'
      : props.severity === 'info'
        ? 'ai-card--alert-info'
        : 'ai-card--alert-warning';

  return (
    <section
      className={`ai-card ai-card--alert ${toneClass}`}
      role={props.severity === 'error' ? 'alert' : 'status'}
      data-alert-code={props.code}
    >
      <header className="ai-card__header">
        <div className="ai-card__title-group">
          <span className="ai-card__icon" aria-hidden="true">
            <AlertIcon code={props.code} severity={props.severity} />
          </span>
          <div>
            <p className="ai-card__eyebrow">
              <span>{CODE_LABELS[props.code]}</span>
            </p>
            <h3 className="ai-card__title">{props.title}</h3>
          </div>
        </div>
      </header>

      <p className="ai-card__summary">{props.reason}</p>

      {props.missing_parameters.length > 0 ? (
        <div className="ai-chip-row" aria-label="Informations attendues">
          {props.missing_parameters.map((param) => (
            <span key={param} className="ai-chip ai-chip--warning">
              {PARAMETER_LABELS[param] ?? param}
            </span>
          ))}
        </div>
      ) : null}

      {props.clarification_choices.length > 0 ? (
        <div className="ai-alert__choices" aria-label="Choix proposés">
          {props.clarification_choices.map((choice) => (
            <button
              key={choice}
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => {
                onSelectPrompt?.(choice);
              }}
            >
              <span>{choice}</span>
              <ArrowRightIcon size={13} />
            </button>
          ))}
        </div>
      ) : null}

      {props.recommended_actions.length > 0 ? (
        <ul className="ai-alert__actions-list">
          {props.recommended_actions.map((action, idx) => (
            <li key={`rec-${String(idx)}`}>{action}</li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
