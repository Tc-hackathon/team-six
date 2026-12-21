import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { resetHttpAuthState } from '@/shared/api/http';
import { openPanel, resetPanel, usePanelState } from '@/shared/panelStore';

import { AuthProvider } from './AuthProvider';
import { DemoPersonaSwitcher } from './DemoPersonaSwitcher';

function PanelProbe() {
  const { activePanel } = usePanelState();
  return <span data-testid="panel-probe">{activePanel ? activePanel.id : 'closed'}</span>;
}

function renderWithAuth() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  queryClient.setQueryData(['stale-domain-data'], { secret: 'ancien-persona' });

  const ui = render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider skipInitialRefresh>
        <MemoryRouter initialEntries={['/']}>
          <Routes>
            <Route
              path="/"
              element={
                <>
                  <PanelProbe />
                  <DemoPersonaSwitcher />
                </>
              }
            />
            <Route path="/candidat" element={<p>Portail candidat</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
  return { ...ui, queryClient };
}

describe('DemoPersonaSwitcher', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    resetPanel();
    resetHttpAuthState();
  });

  it('est totalement masqué quand VITE_DEMO_MODE n’est pas true', () => {
    vi.stubEnv('VITE_DEMO_MODE', 'false');
    renderWithAuth();
    expect(screen.queryByRole('button', { name: /Changer de persona/i })).not.toBeInTheDocument();
  });

  it('bascule de persona via demo-login, réinitialise le panneau et vide le cache Query', async () => {
    vi.stubEnv('VITE_DEMO_MODE', 'true');
    openPanel({ id: 'drh-audit', kind: 'drh-audit', title: 'Journal d’audit' });

    const fetchMock = vi.fn((url: string) => {
      if (url === '/api/auth/demo-personas') {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                key: 'sarah',
                email: 'sarah@example.com',
                role: 'candidat',
                label: 'Sarah — Candidate',
              },
            ]),
            { status: 200 },
          ),
        );
      }
      if (url === '/api/auth/demo-login') {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              access_token: 'jwt-sarah',
              token_type: 'bearer',
              expires_in: 900,
              user: {
                id: 6,
                email: 'sarah@example.com',
                nom: 'Candidate',
                prenom: 'Sarah',
                role: 'candidat',
                department_id: null,
                actif: true,
                created_at: '2026-12-01T10:00:00Z',
              },
            }),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 404 }));
    });
    vi.stubGlobal('fetch', fetchMock);

    const { queryClient } = renderWithAuth();
    expect(screen.getByTestId('panel-probe')).toHaveTextContent('drh-audit');

    fireEvent.click(screen.getByRole('button', { name: /Changer de persona \(Démo\)/i }));
    const mailpitLink = await screen.findByRole('link', { name: /Ouvrir Mailpit/i });
    expect(mailpitLink).toHaveAttribute('href', 'http://localhost:8025');

    fireEvent.click(await screen.findByRole('menuitemradio', { name: /Sarah — Candidate/i }));

    await waitFor(() => {
      expect(screen.getByText('Portail candidat')).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/auth/demo-login',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ persona: 'sarah' }),
      }),
    );
    expect(queryClient.getQueryData(['stale-domain-data'])).toBeUndefined();
  });
});
