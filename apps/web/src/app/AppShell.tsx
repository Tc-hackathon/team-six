import { Outlet } from 'react-router';

export function AppShell() {
  return (
    <div className="shell">
      <header className="shell__header">Doxa Recrutement</header>
      <main className="page">
        <Outlet />
      </main>
    </div>
  );
}
