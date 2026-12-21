import { isRouteErrorResponse, useRouteError } from 'react-router';

/** Frontière d'erreur de l'interface : toute erreur de rendu ou de route aboutit ici. */
export function RouteError() {
  const error = useRouteError();
  const notFound = isRouteErrorResponse(error) && error.status === 404;

  if (!notFound) {
    console.error(error);
  }

  return (
    <main className="page">
      <h1>{notFound ? 'Page introuvable' : 'Une erreur est survenue'}</h1>
      <p>
        <a href="/">Revenir à l’accueil</a>
      </p>
    </main>
  );
}
