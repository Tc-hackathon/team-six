import { createBrowserRouter } from 'react-router';

import { AppShell } from './AppShell';
import { HomePage } from './HomePage';
import { RouteError } from './RouteError';

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppShell />,
    errorElement: <RouteError />,
    children: [{ index: true, element: <HomePage /> }],
  },
]);
