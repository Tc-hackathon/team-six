import { Navigate, createBrowserRouter } from 'react-router';

import { RouteError } from './RouteError';
import { CandidateGate, GuestGate, SessionGate } from './RouteGuards';

export const router = createBrowserRouter([
  {
    path: '/login',
    element: <GuestGate />,
    errorElement: <RouteError />,
  },
  {
    path: '/candidat',
    element: <CandidateGate />,
    errorElement: <RouteError />,
  },
  {
    path: '/',
    element: <SessionGate />,
    errorElement: <RouteError />,
  },
  {
    path: '*',
    element: <Navigate to="/" replace />,
    errorElement: <RouteError />,
  },
]);
