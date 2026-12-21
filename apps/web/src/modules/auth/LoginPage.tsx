import { type SubmitEvent, useId, useState } from 'react';
import { useNavigate } from 'react-router';

import { ApiError } from '@/shared/api/http';
import { getMailpitUrl } from '@/shared/config/env';
import { ArrowRightIcon, BrandMarkIcon, ExternalLinkIcon, MailIcon } from '@/shared/ui/Icons';

import { type DemoPersona, FALLBACK_DEMO_PERSONAS, ROLE_LABELS, useDemoPersonas } from './api';
import { useAuth } from './authContext';

function getInitials(label: string): string {
  const firstToken = label.split(/\s+/)[0] ?? 'D';
  return firstToken.slice(0, 2).toUpperCase();
}

export function LoginPage() {
  const { login, switchDemoPersona, isDemoMode, isSwitchingPersona } = useAuth();
  const navigate = useNavigate();
  const emailId = useId();
  const passwordId = useId();
  const errorId = useId();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const { data: apiPersonas } = useDemoPersonas(isDemoMode);
  const personas: readonly DemoPersona[] = apiPersonas ?? FALLBACK_DEMO_PERSONAS;
  const mailpitUrl = getMailpitUrl();

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setErrorMessage('Veuillez saisir votre adresse email et votre mot de passe.');
      return;
    }

    setIsSubmitting(true);
    try {
      const user = await login(trimmedEmail, password);
      void navigate(user.role === 'candidat' ? '/candidat' : '/', { replace: true });
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.detail
          : 'Connexion impossible. Vérifiez que l’API est démarrée.';
      setErrorMessage(message);
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleDemoLogin(persona: DemoPersona) {
    setErrorMessage(null);
    try {
      const user = await switchDemoPersona(persona.key);
      void navigate(user.role === 'candidat' ? '/candidat' : '/', { replace: true });
    } catch (error) {
      const message =
        error instanceof ApiError ? error.detail : 'Connexion au persona de démo impossible.';
      setErrorMessage(message);
    }
  }

  const busy = isSubmitting || isSwitchingPersona;

  return (
    <main className="login-page">
      <div className="login-card">
        <div className="login-brand">
          <span className="login-brand__mark">
            <BrandMarkIcon size={20} />
          </span>
          <span className="login-brand__name">Doxa Recrutement</span>
        </div>

        <div className="login-heading">
          <h1 className="login-heading__title">Votre espace de recrutement augmenté</h1>
          <p className="login-heading__subtitle">
            Connectez-vous pour retrouver vos conversations, vos dossiers et vos espaces métier.
          </p>
        </div>

        <form
          className="login-form"
          onSubmit={(event) => {
            void handleSubmit(event);
          }}
          noValidate
          aria-describedby={errorMessage ? errorId : undefined}
        >
          <div className="field">
            <label htmlFor={emailId} className="field__label">
              Adresse email
            </label>
            <input
              id={emailId}
              type="email"
              name="email"
              autoComplete="email"
              placeholder="prenom@doxa.dz"
              className="field__input"
              value={email}
              onChange={(event) => {
                setEmail(event.target.value);
              }}
              disabled={busy}
              required
            />
          </div>

          <div className="field">
            <label htmlFor={passwordId} className="field__label">
              Mot de passe
            </label>
            <input
              id={passwordId}
              type="password"
              name="password"
              autoComplete="current-password"
              placeholder="••••••••••••"
              className="field__input"
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
              }}
              disabled={busy}
              required
            />
          </div>

          {errorMessage ? (
            <p id={errorId} role="alert" className="login-form__error">
              {errorMessage}
            </p>
          ) : null}

          <button type="submit" className="btn btn--primary btn--full" disabled={busy}>
            <span>{isSubmitting ? 'Connexion en cours…' : 'Se connecter'}</span>
            <ArrowRightIcon size={15} />
          </button>
        </form>

        {isDemoMode ? (
          <section className="login-demo" aria-label="Accès rapide mode démonstration">
            <div className="login-demo__divider">
              <span>Accès rapide · Démo</span>
            </div>
            <div className="login-demo__grid">
              {personas.map((persona) => (
                <button
                  key={persona.key}
                  type="button"
                  className="login-demo__btn"
                  disabled={busy}
                  onClick={() => {
                    void handleDemoLogin(persona);
                  }}
                >
                  <span className="login-demo__avatar" aria-hidden="true">
                    {getInitials(persona.label)}
                  </span>
                  <span className="login-demo__text">
                    <span className="login-demo__name">{persona.label.split('—')[0]?.trim()}</span>
                    <span className="login-demo__role">{ROLE_LABELS[persona.role]}</span>
                  </span>
                </button>
              ))}
            </div>
            <a
              href={mailpitUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="login-demo__mailpit"
            >
              <MailIcon size={13} />
              <span>Mailpit — boîte de réception locale</span>
              <ExternalLinkIcon size={12} />
            </a>
          </section>
        ) : null}
      </div>
    </main>
  );
}
