import { type SubmitEvent, useId, useState } from 'react';
import { Link, useNavigate } from 'react-router';

import { ApiError } from '@/shared/api/http';
import { ArrowRightIcon, BrandMarkIcon, BriefcaseIcon } from '@/shared/ui/Icons';

import { useAuth } from './authContext';

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const emailId = useId();
  const passwordId = useId();
  const errorId = useId();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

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
          : 'Connexion impossible. Vérifiez votre connexion et réessayez.';
      setErrorMessage(message);
    } finally {
      setIsSubmitting(false);
    }
  }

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
            Connectez-vous avec votre compte professionnel pour accéder à vos recrutements.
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
              placeholder="prenom.nom@entreprise.com"
              className="field__input"
              value={email}
              onChange={(event) => {
                setEmail(event.target.value);
              }}
              disabled={isSubmitting}
              required
            />
          </div>

          <div className="field">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <label htmlFor={passwordId} className="field__label">
                Mot de passe
              </label>
              <Link
                to="/forgot-password"
                style={{ fontSize: '0.82rem', color: 'var(--accent)', textDecoration: 'none' }}
              >
                Mot de passe oublié ?
              </Link>
            </div>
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
              disabled={isSubmitting}
              required
            />
          </div>

          {errorMessage ? (
            <p id={errorId} role="alert" className="login-form__error">
              {errorMessage}
            </p>
          ) : null}

          <button type="submit" className="btn btn--primary btn--full" disabled={isSubmitting}>
            <span>{isSubmitting ? 'Connexion en cours…' : 'Se connecter'}</span>
            <ArrowRightIcon size={15} />
          </button>
        </form>

        <div
          style={{
            marginTop: '1.25rem',
            paddingTop: '1rem',
            borderTop: '1px solid var(--border-subtle)',
            display: 'flex',
            justifyContent: 'center',
          }}
        >
          <Link
            to="/carrieres"
            className="btn btn--ghost btn--sm"
            style={{ textDecoration: 'none', gap: '0.45rem' }}
          >
            <BriefcaseIcon size={14} />
            <span>Consulter nos offres d&apos;emploi ouvertes</span>
          </Link>
        </div>
      </div>
    </main>
  );
}
