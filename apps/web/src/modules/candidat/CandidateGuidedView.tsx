import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router';

import { DemoPersonaSwitcher, ROLE_LABELS, useAuth } from '@/modules/auth';
import { ApiError } from '@/shared/api/http';
import { getMailpitUrl } from '@/shared/config/env';
import {
  BrandMarkIcon,
  BriefcaseIcon,
  CalendarIcon,
  ChevronDownIcon,
  ExternalLinkIcon,
  LogOutIcon,
  MailIcon,
} from '@/shared/ui/Icons';
import { EmptyState, ErrorState, LoadingState } from '@/shared/ui/StateViews';
import { StatusBadge } from '@/shared/ui/StatusBadge';

import { CandidateInterviewCard } from './CandidateInterviewCard';
import { useMyCandidaturesQuery, useMyEntretiensQuery, useMyNotificationsQuery } from './api';
import {
  CANDIDATE_STATUS_DISPLAY,
  type EntretienRead,
  type MeCandidatureRead,
  NOTIFICATION_EVENT_LABELS,
  type NotificationRead,
} from './schemas';

function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return new Intl.DateTimeFormat('fr-FR', {
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  }).format(parsed);
}

function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return new Intl.DateTimeFormat('fr-FR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(parsed);
}

/**
 * Tente d'extraire un titre d'offre lisible depuis les e-mails reçus par le candidat
 * lorsque `MeCandidatureRead.offre_titre` n'est pas renseigné par le backend.
 */
function inferOfferTitleFromEmails(
  candidature: MeCandidatureRead,
  notifications: readonly NotificationRead[],
): string {
  if (candidature.offre_titre && candidature.offre_titre.trim().length > 0) {
    return candidature.offre_titre.trim();
  }
  const idHint = `#${String(candidature.offre_id)}`;
  for (const notif of notifications) {
    if (notif.body_text.includes(idHint) || notif.subject.includes(idHint)) {
      const dashMatch = /—\s*(.+)$/.exec(notif.subject);
      if (dashMatch?.[1]) {
        return dashMatch[1].trim();
      }
    }
  }
  return `Offre #${String(candidature.offre_id)}`;
}

export function CandidateGuidedView() {
  const { user, isDemoMode, logout } = useAuth();
  const navigate = useNavigate();
  const mailpitUrl = getMailpitUrl();
  const [expandedEmailId, setExpandedEmailId] = useState<number | null>(null);

  const candidaturesQuery = useMyCandidaturesQuery(true);
  const entretiensQuery = useMyEntretiensQuery(true);
  const notificationsQuery = useMyNotificationsQuery(true);

  const candidatures = useMemo(() => candidaturesQuery.data?.items ?? [], [candidaturesQuery.data]);
  const notifications = useMemo(
    () => notificationsQuery.data?.items ?? [],
    [notificationsQuery.data],
  );

  const entretiensByCandidature = useMemo(() => {
    const map = new Map<number, EntretienRead[]>();
    for (const item of entretiensQuery.data?.items ?? []) {
      const existing = map.get(item.candidature_id) ?? [];
      existing.push(item);
      map.set(item.candidature_id, existing);
    }
    return map;
  }, [entretiensQuery.data]);

  const pendingActionCount = useMemo(
    () =>
      (entretiensQuery.data?.items ?? []).filter(
        (item) =>
          (item.statut === 'PROPOSE' || item.statut === 'REPROGRAMME') &&
          item.proposed_slots.some((slot) => slot.statut === 'PROPOSE'),
      ).length,
    [entretiensQuery.data],
  );

  async function handleLogout() {
    await logout();
    void navigate('/login', { replace: true });
  }

  return (
    <div className="candidate-portal">
      <header className="candidate-portal__header">
        <div className="candidate-portal__brand">
          <span className="sidebar__brand-mark">
            <BrandMarkIcon size={17} />
          </span>
          <span>DoxaHire · Espace Candidat</span>
        </div>

        <div className="candidate-portal__actions">
          {isDemoMode ? (
            <>
              <DemoPersonaSwitcher placement="bottom" />
              <a
                href={mailpitUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn--ghost btn--sm"
              >
                <MailIcon size={14} />
                <span>Mailpit</span>
                <ExternalLinkIcon size={12} />
              </a>
            </>
          ) : null}
          <button
            type="button"
            className="btn btn--secondary btn--sm"
            onClick={() => {
              void handleLogout();
            }}
          >
            <LogOutIcon size={14} />
            <span>Déconnexion</span>
          </button>
        </div>
      </header>

      <main className="cand-feed-container">
        <section className="cand-welcome-card" aria-label="Présentation de l’espace candidat">
          <p className="candidate-portal__eyebrow">{ROLE_LABELS.candidat}</p>
          <h1 className="cand-welcome-card__title">
            Bonjour {user?.prenom ?? ''}, suivez vos candidatures en toute clarté
          </h1>
          <p className="cand-welcome-card__subtitle">
            Chaque candidature évolue indépendamment. Vous recevez un e-mail à chaque changement
            d’étape, même en cas de non-sélection.
          </p>

          <div className="cand-summary-pills">
            <span className="cand-summary-pill">
              <BriefcaseIcon size={13} />
              <span>
                <strong>{candidatures.length}</strong> candidature
                {candidatures.length > 1 ? 's' : ''} suivie{candidatures.length > 1 ? 's' : ''}
              </span>
            </span>
            {pendingActionCount > 0 ? (
              <span className="cand-summary-pill cand-summary-pill--accent">
                <CalendarIcon size={13} />
                <span>
                  <strong>{pendingActionCount}</strong> créneau
                  {pendingActionCount > 1 ? 'x' : ''} à confirmer
                </span>
              </span>
            ) : null}
            <span className="cand-summary-pill">
              <MailIcon size={13} />
              <span>
                <strong>{notifications.length}</strong> e-mail{notifications.length > 1 ? 's' : ''}{' '}
                reçu{notifications.length > 1 ? 's' : ''}
              </span>
            </span>
          </div>
        </section>

        <section className="cand-section" aria-labelledby="cand-applications-heading">
          <div className="cand-section__header">
            <h2 id="cand-applications-heading">Mes candidatures</h2>
            <p className="cand-muted">
              Suivi indépendant par offre — cliquez sur un créneau proposé pour le confirmer.
            </p>
          </div>

          {candidaturesQuery.isPending ? (
            <LoadingState label="Chargement de vos candidatures…" compact />
          ) : candidaturesQuery.isError ? (
            <ErrorState
              title="Impossible de charger vos candidatures"
              message={
                candidaturesQuery.error instanceof ApiError
                  ? candidaturesQuery.error.detail
                  : 'Une erreur est survenue lors du chargement de votre dossier.'
              }
              onRetry={() => {
                void candidaturesQuery.refetch();
              }}
            />
          ) : candidatures.length === 0 ? (
            <EmptyState
              icon={<BriefcaseIcon size={20} />}
              title="Aucune candidature enregistrée"
              description="Vos candidatures déposées chez Doxa apparaîtront automatiquement ici."
            />
          ) : (
            <div className="cand-applications-list">
              {candidatures.map((cand) => {
                const statusMeta = CANDIDATE_STATUS_DISPLAY[cand.statut];
                const offerTitle = inferOfferTitleFromEmails(cand, notifications);
                const linkedEntretiens = entretiensByCandidature.get(cand.id) ?? [];

                return (
                  <article
                    key={cand.id}
                    className="cand-application-card"
                    aria-label={`Candidature ${offerTitle}`}
                  >
                    <header className="cand-application-card__head">
                      <div>
                        <p className="cand-application-card__ref">
                          Candidature #{cand.id} · Déposée le {formatShortDate(cand.recue_le)}
                        </p>
                        <h3 className="cand-application-card__title">{offerTitle}</h3>
                      </div>
                      <StatusBadge
                        status={cand.statut}
                        label={statusMeta.label}
                        tone={statusMeta.tone}
                      />
                    </header>

                    <p className="cand-application-card__desc">{statusMeta.description}</p>

                    <div className="cand-application-card__meta">
                      <span>
                        Dernière mise à jour : {formatShortDate(cand.derniere_mise_a_jour)}
                      </span>
                      {cand.pieces_manquantes.length > 0 ? (
                        <span className="cand-missing-pill">
                          Pièce(s) attendue(s) : {cand.pieces_manquantes.join(', ')}
                        </span>
                      ) : null}
                    </div>

                    {linkedEntretiens.length > 0 ? (
                      <div className="cand-application-card__interviews">
                        {linkedEntretiens.map((entretien) => (
                          <CandidateInterviewCard
                            key={entretien.id}
                            entretien={entretien}
                            offreTitre={offerTitle}
                          />
                        ))}
                      </div>
                    ) : null}
                  </article>
                );
              })}
            </div>
          )}
        </section>

        <section className="cand-section" aria-labelledby="cand-emails-heading">
          <div className="cand-section__header">
            <h2 id="cand-emails-heading">Historique des e-mails reçus</h2>
            <p className="cand-muted">
              Tous les messages envoyés par DoxaHire concernant vos candidatures et entretiens.
            </p>
          </div>

          {notificationsQuery.isPending ? (
            <LoadingState label="Chargement de vos e-mails…" compact />
          ) : notificationsQuery.isError ? (
            <ErrorState
              title="Historique des e-mails indisponible"
              message={
                notificationsQuery.error instanceof ApiError
                  ? notificationsQuery.error.detail
                  : 'Impossible de charger vos e-mails reçus.'
              }
              onRetry={() => {
                void notificationsQuery.refetch();
              }}
            />
          ) : notifications.length === 0 ? (
            <EmptyState
              icon={<MailIcon size={20} />}
              title="Aucun e-mail reçu pour le moment"
              description="Chaque convocation, confirmation de créneau ou décision vous sera envoyée par e-mail et archivée ici."
            />
          ) : (
            <ul className="cand-email-list" aria-label="E-mails reçus">
              {notifications.map((email) => {
                const isOpen = expandedEmailId === email.id;
                const eventLabel = NOTIFICATION_EVENT_LABELS[email.event_type] ?? 'Notification';
                return (
                  <li key={email.id} className="cand-email-item">
                    <button
                      type="button"
                      className="cand-email-item__toggle"
                      aria-expanded={isOpen}
                      onClick={() => {
                        setExpandedEmailId(isOpen ? null : email.id);
                      }}
                    >
                      <span className="cand-email-item__left">
                        <span className="cand-email-item__tag">{eventLabel}</span>
                        <strong className="cand-email-item__subject">{email.subject}</strong>
                      </span>
                      <span className="cand-email-item__right">
                        <time dateTime={email.sent_at ?? email.created_at}>
                          {formatDateTime(email.sent_at ?? email.created_at)}
                        </time>
                        <ChevronDownIcon
                          size={14}
                          className={isOpen ? 'cand-chevron is-open' : 'cand-chevron'}
                        />
                      </span>
                    </button>

                    {isOpen ? (
                      <div className="cand-email-item__body">
                        <p className="cand-email-item__recipient">
                          Destinataire : {email.recipient_email}
                        </p>
                        <pre className="cand-email-item__text">{email.body_text}</pre>
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}
