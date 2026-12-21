import { useEffect, useId, useRef, useState } from 'react';
import { useNavigate } from 'react-router';

import { ApiError } from '@/shared/api/http';
import { getMailpitUrl } from '@/shared/config/env';
import { ChevronDownIcon, ExternalLinkIcon, MailIcon, SwitchUserIcon } from '@/shared/ui/Icons';

import { type DemoPersona, FALLBACK_DEMO_PERSONAS, ROLE_LABELS, useDemoPersonas } from './api';
import { useAuth } from './authContext';

function getInitials(label: string): string {
  const firstToken = label.split(/\s+/)[0] ?? 'D';
  return firstToken.slice(0, 2).toUpperCase();
}

export interface DemoPersonaSwitcherProps {
  /** Affiche un menu remontant (pour le pied de la sidebar) ou descendant. */
  placement?: 'top' | 'bottom';
  className?: string;
}

export function DemoPersonaSwitcher({ placement = 'top', className }: DemoPersonaSwitcherProps) {
  const { user, isDemoMode, isSwitchingPersona, switchDemoPersona } = useAuth();
  const navigate = useNavigate();
  const [isOpen, setIsOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const menuId = useId();
  const { data: apiPersonas } = useDemoPersonas(isDemoMode);

  useEffect(() => {
    if (!isOpen) return;

    function handlePointerDown(event: MouseEvent) {
      if (
        containerRef.current &&
        event.target instanceof Node &&
        !containerRef.current.contains(event.target)
      ) {
        setIsOpen(false);
      }
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setIsOpen(false);
      }
    }

    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen]);

  // Strictement invisible hors mode démo (`VITE_DEMO_MODE !== 'true'`).
  if (!isDemoMode) {
    return null;
  }

  const personas: readonly DemoPersona[] = apiPersonas ?? FALLBACK_DEMO_PERSONAS;
  const mailpitUrl = getMailpitUrl();

  async function handleSelect(persona: DemoPersona) {
    setErrorMessage(null);
    try {
      const nextUser = await switchDemoPersona(persona.key);
      setIsOpen(false);
      void navigate(nextUser.role === 'candidat' ? '/candidat' : '/', { replace: true });
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.detail
          : 'Impossible de basculer vers ce persona de démo.';
      setErrorMessage(message);
    }
  }

  const rootClasses = ['persona-switcher', className].filter(Boolean).join(' ');
  const menuClasses = [
    'persona-switcher__menu',
    placement === 'top' ? 'persona-switcher__menu--top' : 'persona-switcher__menu--bottom',
  ].join(' ');

  return (
    <div ref={containerRef} className={rootClasses}>
      <button
        type="button"
        className="persona-switcher__trigger"
        aria-expanded={isOpen}
        aria-haspopup="menu"
        aria-controls={isOpen ? menuId : undefined}
        disabled={isSwitchingPersona}
        onClick={() => {
          setErrorMessage(null);
          setIsOpen((prev) => !prev);
        }}
      >
        <SwitchUserIcon size={14} />
        <span className="persona-switcher__trigger-label">
          {isSwitchingPersona ? 'Changement…' : 'Changer de persona (Démo)'}
        </span>
        <ChevronDownIcon size={13} className={isOpen ? 'icon-rotated' : undefined} />
      </button>

      {isOpen ? (
        <div id={menuId} role="menu" aria-label="Personas de démonstration" className={menuClasses}>
          <div className="persona-switcher__heading">Mode démo jury · JWT réel</div>
          {errorMessage ? (
            <div role="alert" className="persona-switcher__error">
              {errorMessage}
            </div>
          ) : null}
          <ul className="persona-switcher__list">
            {personas.map((persona) => {
              const isCurrent = user?.email.toLowerCase() === persona.email.toLowerCase();
              return (
                <li key={persona.key} role="none">
                  <button
                    type="button"
                    role="menuitemradio"
                    aria-checked={isCurrent}
                    disabled={isSwitchingPersona}
                    className={`persona-switcher__item${isCurrent ? ' persona-switcher__item--active' : ''}`}
                    onClick={() => {
                      void handleSelect(persona);
                    }}
                  >
                    <span className="persona-switcher__avatar" aria-hidden="true">
                      {getInitials(persona.label)}
                    </span>
                    <span className="persona-switcher__info">
                      <span className="persona-switcher__name">{persona.label}</span>
                      <span className="persona-switcher__meta">
                        {ROLE_LABELS[persona.role]} · {persona.email}
                      </span>
                    </span>
                    {isCurrent ? (
                      <span className="persona-switcher__current-dot" aria-label="Actif" />
                    ) : null}
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="persona-switcher__footer">
            <a
              href={mailpitUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="persona-switcher__mailpit"
            >
              <MailIcon size={13} />
              <span>Ouvrir Mailpit (emails locaux)</span>
              <ExternalLinkIcon size={12} />
            </a>
          </div>
        </div>
      ) : null}
    </div>
  );
}
