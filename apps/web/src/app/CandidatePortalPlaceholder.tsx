import { useNavigate } from 'react-router';

import { DemoPersonaSwitcher, ROLE_LABELS, useAuth } from '@/modules/auth';
import { getMailpitUrl } from '@/shared/config/env';
import { BrandMarkIcon, ExternalLinkIcon, LogOutIcon, MailIcon } from '@/shared/ui/Icons';
import { EmptyState } from '@/shared/ui/StateViews';
import { StatusBadge } from '@/shared/ui/StatusBadge';

/**
 * Espace léger dédié au rôle `candidat` (aucun LLM).
 * Sert de point d'accueil en attendant le montage complet de {FE-04}.
 */
export function CandidatePortalPlaceholder() {
  const { user, isDemoMode, logout } = useAuth();
  const navigate = useNavigate();
  const mailpitUrl = getMailpitUrl();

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
          <span>Doxa · Espace Candidat</span>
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

      <main className="candidate-portal__main">
        <div className="candidate-portal__card">
          <p className="candidate-portal__eyebrow">{ROLE_LABELS.candidat}</p>
          <h1 className="candidate-portal__title">
            Bonjour {user?.prenom ?? ''}, bienvenue sur votre suivi de candidature
          </h1>
          <p className="candidate-portal__subtitle">
            Cet espace léger (sans assistant IA) vous permettra de suivre vos candidatures et de
            confirmer ou reprogrammer vos créneaux d’entretien.
          </p>

          <div className="candidate-portal__badges" aria-label="Statuts de démonstration">
            <StatusBadge status="ENTRETIEN_PLANIFIE" />
            <StatusBadge status="REPORT_A_TRAITER" />
          </div>

          <EmptyState
            title="Portail candidat léger (FE-04)"
            description="Les fonctionnalités de confirmation de créneau Option B et le suivi multi-candidatures se monteront directement ici."
          />
        </div>
      </main>
    </div>
  );
}
