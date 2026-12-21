import { type KeyboardEvent, type SubmitEvent, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router';

import { ROLE_LABELS, type User, useAuth } from '@/modules/auth';
import { HealthStatus } from '@/modules/health';
import {
  clearPendingChatPrompt,
  openPanel,
  setActiveOffreContext,
  usePanelState,
} from '@/shared/panelStore';
import {
  ArrowRightIcon,
  BrandMarkIcon,
  MenuIcon,
  PanelLeftIcon,
  PanelRightIcon,
  SendIcon,
} from '@/shared/ui/Icons';

import { type SidebarPanelItem, getRoleWorkspaceConfig } from './navigationConfig';
import { RightPanelHost } from './RightPanelHost';
import { type ConversationThreadSummary, Sidebar } from './Sidebar';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  createdAtLabel: string;
  suggestedPanel?: SidebarPanelItem;
}

interface ConversationThread extends ConversationThreadSummary {
  messages: ChatMessage[];
}

let idSequence = 0;

function nextClientId(prefix: string): string {
  idSequence += 1;
  return `${prefix}-${String(idSequence)}`;
}

function nowTimeLabel(): string {
  return new Date().toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
}

function buildThreadTitle(prompt: string): string {
  const cleaned = prompt.trim().replace(/\s+/g, ' ');
  return cleaned.length > 42 ? `${cleaned.slice(0, 42)}…` : cleaned;
}

interface AuthenticatedShellProps {
  user: User;
  isDemoMode: boolean;
  onLogout: () => Promise<void>;
}

function AuthenticatedShell({ user, isDemoMode, onLogout }: AuthenticatedShellProps) {
  const { activePanel, activeOffreId, activeOffreTitle, pendingChatPrompt } = usePanelState();
  const navigate = useNavigate();

  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState(false);
  const [threads, setThreads] = useState<ConversationThread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [draft, setDraft] = useState('');
  const [lastAppliedPrompt, setLastAppliedPrompt] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  if (pendingChatPrompt !== null && pendingChatPrompt !== lastAppliedPrompt) {
    setLastAppliedPrompt(pendingChatPrompt);
    setDraft(pendingChatPrompt);
  }

  useEffect(() => {
    if (pendingChatPrompt !== null) {
      clearPendingChatPrompt();
    }
  }, [pendingChatPrompt]);

  const activeThread = useMemo(
    () => threads.find((thread) => thread.id === activeThreadId) ?? null,
    [threads, activeThreadId],
  );

  useEffect(() => {
    const endNode = messagesEndRef.current;
    if (
      activeThread &&
      activeThread.messages.length > 0 &&
      typeof endNode?.scrollIntoView === 'function'
    ) {
      endNode.scrollIntoView({ behavior: 'smooth' });
    }
  }, [activeThread]);

  const workspace = getRoleWorkspaceConfig(user.role);
  const defaultPanel = workspace.panels[0];

  function handleNewConversation() {
    setActiveThreadId(null);
    setDraft('');
  }

  function submitMessage(rawText: string) {
    const text = rawText.trim();
    if (!text) return;

    const timestamp = nowTimeLabel();
    const userMessage: ChatMessage = {
      id: nextClientId('msg-u'),
      role: 'user',
      content: text,
      createdAtLabel: timestamp,
    };
    const matchedPanel =
      workspace.panels.find((panel) =>
        text.toLowerCase().includes(panel.label.toLowerCase().split(' ')[0] ?? ''),
      ) ?? defaultPanel;
    const assistantMessage: ChatMessage = {
      id: nextClientId('msg-a'),
      role: 'assistant',
      content: matchedPanel
        ? `Votre message est enregistré dans le shell Chat-Centric (connexion temps réel prévue en FE-08). Vous pouvez ouvrir « ${matchedPanel.label} » dans le panneau latéral droit dès maintenant.`
        : 'Votre message est enregistré dans le shell Chat-Centric (connexion temps réel prévue en FE-08).',
      createdAtLabel: timestamp,
      suggestedPanel: matchedPanel,
    };

    if (activeThread) {
      setThreads((prev) =>
        prev.map((thread) =>
          thread.id === activeThread.id
            ? {
                ...thread,
                updatedAtLabel: timestamp,
                messages: [...thread.messages, userMessage, assistantMessage],
              }
            : thread,
        ),
      );
    } else {
      const nextThread: ConversationThread = {
        id: nextClientId('thread'),
        title: buildThreadTitle(text),
        updatedAtLabel: timestamp,
        messages: [userMessage, assistantMessage],
      };
      setThreads((prev) => [nextThread, ...prev]);
      setActiveThreadId(nextThread.id);
    }

    setDraft('');
  }

  function handleFormSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    submitMessage(draft);
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      submitMessage(draft);
    }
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

        <main className="chat-workspace" aria-label="Espace de travail conversationnel">
          <div className="chat-workspace__scroll">
            <div className="chat-workspace__inner">
              {!activeThread || activeThread.messages.length === 0 ? (
                <section className="chat-welcome" aria-label="Accueil assistant Doxa">
                  <span className="chat-welcome__mark" aria-hidden="true">
                    <BrandMarkIcon size={24} />
                  </span>
                  <h1 className="chat-welcome__title">Bonjour, {user.prenom}</h1>
                  <p className="chat-welcome__subtitle">{workspace.tagline}</p>

                  <div className="chat-quick-grid" aria-label="Raccourcis d’espaces">
                    {workspace.panels.map((panel) => {
                      const Icon = panel.icon;
                      return (
                        <button
                          key={panel.id}
                          type="button"
                          className="chat-quick-card"
                          onClick={() => {
                            handleQuickOpenPanel(panel, { origine: 'carte_chat' });
                          }}
                        >
                          <span className="chat-quick-card__icon">
                            <Icon size={16} />
                          </span>
                          <span className="chat-quick-card__body">
                            <span className="chat-quick-card__title">{panel.label}</span>
                            <span className="chat-quick-card__subtitle">{panel.subtitle}</span>
                          </span>
                          <ArrowRightIcon size={14} className="chat-quick-card__arrow" />
                        </button>
                      );
                    })}
                  </div>

                  <div className="chat-prompts">
                    <p className="chat-prompts__label">Suggestions de départ</p>
                    <div className="chat-prompts__list">
                      {workspace.samplePrompts.map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          className="chat-prompt-chip"
                          onClick={() => {
                            submitMessage(prompt);
                          }}
                        >
                          {prompt}
                        </button>
                      ))}
                    </div>
                  </div>
                </section>
              ) : (
                <div className="chat-messages" role="log" aria-live="polite">
                  {activeThread.messages.map((message) => (
                    <article
                      key={message.id}
                      className={`chat-message chat-message--${message.role}`}
                    >
                      <div className="chat-message__meta">
                        <span>{message.role === 'user' ? user.prenom : 'Assistant Doxa'}</span>
                        <time>{message.createdAtLabel}</time>
                      </div>
                      <p className="chat-message__content">{message.content}</p>
                      {message.suggestedPanel ? (
                        <div className="chat-message__actions">
                          <button
                            type="button"
                            className="chat-action-card"
                            onClick={() => {
                              if (message.suggestedPanel) {
                                handleQuickOpenPanel(message.suggestedPanel, {
                                  origine: 'carte_assistant',
                                  conversation: activeThread.title,
                                });
                              }
                            }}
                          >
                            <PanelRightIcon size={15} />
                            <span>Ouvrir « {message.suggestedPanel.label} »</span>
                            <ArrowRightIcon size={13} />
                          </button>
                        </div>
                      ) : null}
                    </article>
                  ))}
                  <div ref={messagesEndRef} />
                </div>
              )}
            </div>
          </div>

          <div className="chat-composer-wrap">
            <form className="chat-composer" onSubmit={handleFormSubmit}>
              <label htmlFor="chat-composer-input" className="sr-only">
                Message à l’assistant Doxa
              </label>
              <textarea
                id="chat-composer-input"
                rows={2}
                className="chat-composer__input"
                placeholder={workspace.composerPlaceholder}
                value={draft}
                onChange={(event) => {
                  setDraft(event.target.value);
                }}
                onKeyDown={handleComposerKeyDown}
              />
              <div className="chat-composer__bar">
                <span className="chat-composer__hint">
                  Entrée pour envoyer · Maj + Entrée pour une ligne
                </span>
                <button
                  type="submit"
                  className="chat-composer__send"
                  aria-label="Envoyer le message"
                  disabled={draft.trim().length === 0}
                >
                  <SendIcon size={15} />
                </button>
              </div>
            </form>
            <p className="chat-composer__disclaimer">
              Espace unifié FE-01 — la génération structurée (`ui_blocks[]`) se branche ici en
              FE-08.
            </p>
          </div>
        </main>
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
