import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router';

import { type ChatConversationThread, ChatWorkspace } from '@/modules/assistant';
import { ROLE_LABELS, type User, useAuth } from '@/modules/auth';
import { HealthStatus } from '@/modules/health';
import { openPanel, setActiveOffreContext, usePanelState } from '@/shared/panelStore';
import { MenuIcon, PanelLeftIcon, PanelRightIcon } from '@/shared/ui/Icons';

import { type SidebarPanelItem, getRoleWorkspaceConfig } from './navigationConfig';
import { RightPanelHost } from './RightPanelHost';
import { Sidebar } from './Sidebar';

interface AuthenticatedShellProps {
  user: User;
  isDemoMode: boolean;
  onLogout: () => Promise<void>;
}

function AuthenticatedShell({ user, isDemoMode, onLogout }: AuthenticatedShellProps) {
  const { activePanel, activeOffreId, activeOffreTitle } = usePanelState();
  const navigate = useNavigate();

  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [threads, setThreads] = useState<ChatConversationThread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);

  const activeThread = useMemo(
    () => threads.find((thread) => thread.id === activeThreadId) ?? null,
    [threads, activeThreadId],
  );

  const workspace = getRoleWorkspaceConfig(user.role);
  const defaultPanel = workspace.panels[0];

  function handleNewConversation() {
    setActiveThreadId(null);
  }

  function handleCreateThread(nextThread: ChatConversationThread) {
    setThreads((prev) => [nextThread, ...prev]);
    setActiveThreadId(nextThread.id);
  }

  function handleUpdateThread(
    threadId: string,
    updater: (thread: ChatConversationThread) => ChatConversationThread,
  ) {
    setThreads((prev) => prev.map((thread) => (thread.id === threadId ? updater(thread) : thread)));
  }

  async function handleLogoutClick() {
    await onLogout();
    void navigate('/login', { replace: true });
  }

  function handleQuickOpenPanel(panel: SidebarPanelItem, extraPayload?: Record<string, unknown>) {
    openPanel({
      id: panel.id,
      kind: panel.kind,
      title: panel.label,
      subtitle: panel.subtitle,
      payload: extraPayload,
    });
  }

  return (
    <div className="shell-root">
      <Sidebar
        user={user}
        isDemoMode={isDemoMode}
        panels={workspace.panels}
        threads={threads}
        activeThreadId={activeThreadId}
        isCollapsed={isSidebarCollapsed}
        isMobileOpen={isMobileSidebarOpen}
        onToggleCollapse={() => {
          setIsSidebarCollapsed((prev) => !prev);
        }}
        onCloseMobile={() => {
          setIsMobileSidebarOpen(false);
        }}
        onNewConversation={handleNewConversation}
        onSelectThread={(id) => {
          setActiveThreadId(id);
        }}
        onLogout={() => {
          void handleLogoutClick();
        }}
      />

      <div className="shell-main">
        <header className="topbar">
          <div className="topbar__left">
            <button
              type="button"
              className="icon-btn topbar__mobile-menu-btn"
              aria-label="Ouvrir le menu"
              onClick={() => {
                setIsMobileSidebarOpen(true);
              }}
            >
              <MenuIcon size={18} />
            </button>

            {isSidebarCollapsed ? (
              <button
                type="button"
                className="icon-btn topbar__expand-btn"
                aria-label="Afficher la barre latérale"
                title="Afficher la barre latérale"
                onClick={() => {
                  setIsSidebarCollapsed(false);
                }}
              >
                <PanelLeftIcon size={17} />
              </button>
            ) : null}

            <div className="topbar__context">
              <span className="topbar__thread-title">
                {activeThread ? activeThread.title : 'Nouvelle conversation'}
              </span>
              <span className="topbar__role-pill">{ROLE_LABELS[user.role]}</span>
              {activeOffreId !== null ? (
                <span className="topbar__offer-context" data-offre-id={String(activeOffreId)}>
                  <span>
                    Offre #{activeOffreId}
                    {activeOffreTitle ? ` · ${activeOffreTitle}` : ''}
                  </span>
                  <button
                    type="button"
                    className="topbar__offer-clear"
                    aria-label="Retirer l’offre du contexte du chat"
                    onClick={() => {
                      setActiveOffreContext(null);
                    }}
                  >
                    ×
                  </button>
                </span>
              ) : null}
            </div>
          </div>

          <div className="topbar__right">
            <div className="topbar__health">
              <HealthStatus />
            </div>
            {defaultPanel ? (
              <button
                type="button"
                className={`btn btn--ghost btn--sm topbar__panel-toggle${activePanel ? ' topbar__panel-toggle--active' : ''}`}
                aria-pressed={activePanel !== null}
                onClick={() => {
                  handleQuickOpenPanel(defaultPanel);
                }}
              >
                <PanelRightIcon size={15} />
                <span className="topbar__panel-toggle-label">Panneau</span>
              </button>
            ) : null}
          </div>
        </header>

        <ChatWorkspace
          user={user}
          tagline={workspace.tagline}
          composerPlaceholder={workspace.composerPlaceholder}
          panels={workspace.panels}
          samplePrompts={workspace.samplePrompts}
          activeThread={activeThread}
          onCreateThread={handleCreateThread}
          onUpdateThread={handleUpdateThread}
        />
      </div>

      <RightPanelHost />
    </div>
  );
}

/**
 * Shell maître 3 zones (style Claude) — `key={user.id}` réinitialise l'état éphémère
 * instantanément lors d'un changement de persona ou d'utilisateur sans effet de bord.
 */
export function ChatCentricShell() {
  const { user, isDemoMode, logout } = useAuth();
  if (!user) {
    return null;
  }
  return <AuthenticatedShell key={user.id} user={user} isDemoMode={isDemoMode} onLogout={logout} />;
}
