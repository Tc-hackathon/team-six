import {
  type ComponentType,
  type KeyboardEvent,
  type SubmitEvent,
  useEffect,
  useRef,
  useState,
} from 'react';

import type { User } from '@/modules/auth';
import { ApiError } from '@/shared/api/http';
import {
  type PanelKind,
  clearPendingChatPrompt,
  openPanel,
  setActiveOffreContext,
  usePanelState,
} from '@/shared/panelStore';
import {
  AlertTriangleIcon,
  ArrowRightIcon,
  BrandMarkIcon,
  PanelRightIcon,
  RefreshIcon,
  SendIcon,
  SparklesIcon,
  ThumbsDownIcon,
  ThumbsUpIcon,
} from '@/shared/ui/Icons';
import { StatusBadge } from '@/shared/ui/StatusBadge';

import { useAssistantChatMutation, useAssistantFeedbackMutation } from './api';
import { A1GrillMeCard } from './cards/A1GrillMeCard';
import { A8SynthesisCard } from './cards/A8SynthesisCard';
import { openPanelFromDirective } from './panelBridge';
import { JsonUiRenderer } from './renderer/JsonUiRenderer';
import {
  type ActionApprovalResponse,
  type AssistantCode,
  type AssistantStatus,
  type OpenPanelDirective,
  type RunLogEntry,
} from './schemas';

export interface WorkspacePanelShortcut {
  id: string;
  kind: PanelKind;
  label: string;
  subtitle: string;
  icon: ComponentType<{ size?: number; className?: string }>;
}

export interface ChatTurnMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  createdAtLabel: string;
  assistant?: AssistantCode;
  status?: AssistantStatus;
  runId?: string;
  conversationId?: number;
  uiBlocks?: readonly unknown[];
  openPanel?: OpenPanelDirective | null;
  runLog?: readonly RunLogEntry[];
}

export interface ChatConversationThread {
  id: string;
  backendConversationId: number | null;
  title: string;
  updatedAtLabel: string;
  messages: ChatTurnMessage[];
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
  return cleaned.length > 44 ? `${cleaned.slice(0, 44)}…` : cleaned;
}

function readOptionalPositiveInt(
  payload: Readonly<Record<string, unknown>> | undefined,
  keys: readonly string[],
): number | undefined {
  if (!payload) return undefined;
  for (const key of keys) {
    const raw = payload[key];
    if (typeof raw === 'number' && Number.isInteger(raw) && raw > 0) {
      return raw;
    }
    if (typeof raw === 'string') {
      const parsed = Number(raw);
      if (Number.isInteger(parsed) && parsed > 0) {
        return parsed;
      }
    }
  }
  return undefined;
}

interface MessageFeedbackControlsProps {
  conversationId: number;
  runId?: string;
}

function MessageFeedbackControls({ conversationId, runId }: MessageFeedbackControlsProps) {
  const feedbackMutation = useAssistantFeedbackMutation();
  const [submittedRating, setSubmittedRating] = useState<-1 | 1 | null>(null);
  const [showCorrectionForm, setShowCorrectionForm] = useState(false);
  const [correction, setCorrection] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  function submitRating(rating: -1 | 1, correctionText?: string) {
    setErrorMsg(null);
    feedbackMutation.mutate(
      {
        conversation_id: conversationId,
        run_id: runId ?? null,
        rating,
        correction: correctionText?.trim() || null,
      },
      {
        onSuccess: () => {
          setSubmittedRating(rating);
          setShowCorrectionForm(false);
        },
        onError: (err) => {
          setErrorMsg(
            err instanceof ApiError ? err.detail : 'Impossible d’enregistrer votre retour.',
          );
        },
      },
    );
  }

  return (
    <div className="ai-feedback">
      <div className="ai-feedback__row">
        <button
          type="button"
          className={`ai-feedback__btn${submittedRating === 1 ? ' is-active' : ''}`}
          aria-label="Réponse utile"
          aria-pressed={submittedRating === 1}
          disabled={feedbackMutation.isPending || submittedRating !== null}
          onClick={() => {
            submitRating(1);
          }}
        >
          <ThumbsUpIcon size={13} />
          <span>Utile</span>
        </button>
        <button
          type="button"
          className={`ai-feedback__btn${submittedRating === -1 ? ' is-active-negative' : ''}`}
          aria-label="Réponse à améliorer"
          aria-pressed={submittedRating === -1}
          disabled={feedbackMutation.isPending || submittedRating !== null}
          onClick={() => {
            setShowCorrectionForm((prev) => !prev);
          }}
        >
          <ThumbsDownIcon size={13} />
          <span>À améliorer</span>
        </button>
        {submittedRating !== null ? (
          <span className="ai-feedback__saved" role="status">
            {submittedRating === 1
              ? 'Merci pour votre retour.'
              : 'Retour enregistré dans ia_feedback.'}
          </span>
        ) : null}
      </div>

      {showCorrectionForm && submittedRating === null ? (
        <div className="ai-feedback__correction">
          <label className="sr-only" htmlFor={`feedback-note-${runId ?? String(conversationId)}`}>
            Précision ou correction souhaitée
          </label>
          <input
            id={`feedback-note-${runId ?? String(conversationId)}`}
            type="text"
            className="ai-approval__input"
            placeholder="Que faudrait-il corriger ? (optionnel)"
            value={correction}
            disabled={feedbackMutation.isPending}
            onChange={(event) => {
              setCorrection(event.target.value);
            }}
          />
          <button
            type="button"
            className="btn btn--secondary btn--sm"
            disabled={feedbackMutation.isPending}
            onClick={() => {
              submitRating(-1, correction);
            }}
          >
            {feedbackMutation.isPending ? 'Envoi…' : 'Envoyer le retour'}
          </button>
        </div>
      ) : null}

      {errorMsg ? (
        <p className="ai-card__error" role="alert">
          {errorMsg}
        </p>
      ) : null}
    </div>
  );
}

export interface ChatWorkspaceProps {
  user: User;
  tagline: string;
  composerPlaceholder: string;
  panels: readonly WorkspacePanelShortcut[];
  samplePrompts: readonly string[];
  activeThread: ChatConversationThread | null;
  onCreateThread: (thread: ChatConversationThread) => void;
  onUpdateThread: (
    threadId: string,
    updater: (thread: ChatConversationThread) => ChatConversationThread,
  ) => void;
}

export function ChatWorkspace({
  user,
  tagline,
  composerPlaceholder,
  panels,
  samplePrompts,
  activeThread,
  onCreateThread,
  onUpdateThread,
}: ChatWorkspaceProps) {
  const { activePanel, activeOffreId, activeOffreTitle, pendingChatPrompt } = usePanelState();
  const chatMutation = useAssistantChatMutation();

  const [draft, setDraft] = useState('');
  const [lastAppliedPrompt, setLastAppliedPrompt] = useState<string | null>(null);
  const [lastFailedPrompt, setLastFailedPrompt] = useState<string | null>(null);
  const [networkError, setNetworkError] = useState<string | null>(null);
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

  useEffect(() => {
    const endNode = messagesEndRef.current;
    if (
      activeThread &&
      activeThread.messages.length > 0 &&
      typeof endNode?.scrollIntoView === 'function'
    ) {
      endNode.scrollIntoView({ behavior: 'smooth' });
    }
  }, [activeThread, chatMutation.isPending]);

  function handleQuickOpenPanel(panel: WorkspacePanelShortcut) {
    openPanel({
      id: panel.id,
      kind: panel.kind,
      title: panel.label,
      subtitle: panel.subtitle,
      payload: { origine: 'carte_chat' },
    });
  }

  function submitMessage(rawText: string) {
    const text = rawText.trim();
    if (!text || chatMutation.isPending) return;

    setNetworkError(null);
    setLastFailedPrompt(null);

    const timestamp = nowTimeLabel();
    const userMessage: ChatTurnMessage = {
      id: nextClientId('msg-u'),
      role: 'user',
      content: text,
      createdAtLabel: timestamp,
    };

    let targetThreadId: string;
    const existingConversationId = activeThread?.backendConversationId ?? null;

    if (activeThread) {
      targetThreadId = activeThread.id;
      onUpdateThread(activeThread.id, (thread) => ({
        ...thread,
        updatedAtLabel: timestamp,
        messages: [...thread.messages, userMessage],
      }));
    } else {
      targetThreadId = nextClientId('thread');
      onCreateThread({
        id: targetThreadId,
        backendConversationId: null,
        title: buildThreadTitle(text),
        updatedAtLabel: timestamp,
        messages: [userMessage],
      });
    }

    setDraft('');

    const payload = {
      message: text,
      conversation_id: existingConversationId ?? undefined,
      ecran: activePanel?.kind ?? 'chat',
      offre_id: activeOffreId ?? undefined,
      candidature_id: readOptionalPositiveInt(activePanel?.payload, [
        'candidature_id',
        'candidatureId',
      ]),
      entretien_id: readOptionalPositiveInt(activePanel?.payload, ['entretien_id', 'entretienId']),
    };

    chatMutation.mutate(payload, {
      onSuccess: (response) => {
        const replyTime = nowTimeLabel();
        const assistantMessage: ChatTurnMessage = {
          id: nextClientId('msg-a'),
          role: 'assistant',
          content: response.message,
          createdAtLabel: replyTime,
          assistant: response.assistant,
          status: response.status,
          runId: response.run_id,
          conversationId: response.conversation_id,
          uiBlocks: response.ui_blocks,
          openPanel: response.open_panel ?? null,
          runLog: response.run_log,
        };

        onUpdateThread(targetThreadId, (thread) => ({
          ...thread,
          backendConversationId: response.conversation_id,
          updatedAtLabel: replyTime,
          messages: [...thread.messages, assistantMessage],
        }));

        // Si le routeur A0 renvoie une directive explicite d'ouverture de panneau
        // sans carte interactive principale bloquante, ouvrir le tiroir latéral droit.
        const hasInteractiveCards = response.ui_blocks.some((raw) => {
          if (typeof raw !== 'object' || raw === null || !('type' in raw)) return false;
          return (raw as { type?: unknown }).type !== 'run_log_drawer';
        });
        if (response.open_panel && response.status === 'OK' && !hasInteractiveCards) {
          openPanelFromDirective(response.open_panel, user.role);
        }
      },
      onError: (err) => {
        setLastFailedPrompt(text);
        setNetworkError(
          err instanceof ApiError
            ? err.detail
            : 'Impossible de joindre l’assistant IA. Vérifiez la connexion réseau puis réessayez.',
        );
      },
    });
  }

  function handleActionResolved(threadId: string, response: ActionApprovalResponse) {
    if (response.ui_blocks.length === 0) return;
    const timestamp = nowTimeLabel();
    const followUpMessage: ChatTurnMessage = {
      id: nextClientId('msg-action'),
      role: 'assistant',
      content: response.message,
      createdAtLabel: timestamp,
      assistant: 'A6',
      status: response.status === 'CONFIRMEE' ? 'OK' : 'ERROR',
      runId: response.run_id,
      uiBlocks: response.ui_blocks,
      openPanel: response.open_panel ?? null,
    };
    onUpdateThread(threadId, (thread) => ({
      ...thread,
      updatedAtLabel: timestamp,
      messages: [...thread.messages, followUpMessage],
    }));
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

  return (
    <main className="chat-workspace" aria-label="Espace de travail conversationnel">
      <div className="chat-workspace__scroll">
        <div className="chat-workspace__inner">
          {!activeThread || activeThread.messages.length === 0 ? (
            <section className="chat-welcome" aria-label="Accueil assistant Doxa">
              <span className="chat-welcome__mark" aria-hidden="true">
                <BrandMarkIcon size={24} />
              </span>
              <h1 className="chat-welcome__title">Bonjour, {user.prenom}</h1>
              <p className="chat-welcome__subtitle">{tagline}</p>

              <div className="chat-quick-grid" aria-label="Raccourcis d’espaces">
                {panels.map((panel) => {
                  const Icon = panel.icon;
                  return (
                    <button
                      key={panel.id}
                      type="button"
                      className="chat-quick-card"
                      onClick={() => {
                        handleQuickOpenPanel(panel);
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
                <p className="chat-prompts__label">Actions rapides pour votre rôle</p>
                <div className="chat-prompts__list">
                  {samplePrompts.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      className="chat-prompt-chip"
                      disabled={chatMutation.isPending}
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
              {activeThread.messages.map((message) => {
                const visibleUiBlocks = (message.uiBlocks ?? []).filter((block) => {
                  if (typeof block !== 'object' || block === null || !('type' in block)) {
                    return true;
                  }
                  return (block as { type?: unknown }).type !== 'run_log_drawer';
                });

                const alertBlockWithSameText = visibleUiBlocks.some((block) => {
                  if (typeof block !== 'object' || block === null) return false;
                  const candidate = block as { type?: unknown; props?: { reason?: unknown } };
                  return (
                    candidate.type === 'status_alert_card' &&
                    typeof candidate.props?.reason === 'string' &&
                    candidate.props.reason.trim() === message.content.trim()
                  );
                });

                return (
                  <article
                    key={message.id}
                    className={`chat-message chat-message--${message.role}`}
                  >
                    <div className="chat-message__meta">
                      <span className="chat-message__author">
                        {message.role === 'user' ? user.prenom : 'Assistant Doxa'}
                      </span>
                      {message.status === 'AWAITING_APPROVAL' ? (
                        <StatusBadge
                          status="EN_ATTENTE"
                          label="Confirmation requise"
                          tone="warning"
                        />
                      ) : null}
                      <time>{message.createdAtLabel}</time>
                    </div>

                    {message.content && !alertBlockWithSameText ? (
                      <p className="chat-message__content">{message.content}</p>
                    ) : null}

                    {message.assistant === 'A1' &&
                    message.openPanel?.panel_id === 'demande_form' ? (
                      <div className="ai-blocks-stack">
                        <A1GrillMeCard directive={message.openPanel} userRole={user.role} />
                      </div>
                    ) : null}

                    {message.assistant === 'A8' ? (
                      <div className="ai-blocks-stack">
                        <A8SynthesisCard
                          content={message.content}
                          directive={message.openPanel}
                          userRole={user.role}
                        />
                      </div>
                    ) : null}

                    {visibleUiBlocks.length > 0 ? (
                      <JsonUiRenderer
                        blocks={visibleUiBlocks}
                        userRole={user.role}
                        onSelectPrompt={(prompt) => {
                          submitMessage(prompt);
                        }}
                        onActionResolved={(response) => {
                          handleActionResolved(activeThread.id, response);
                        }}
                      />
                    ) : null}

                    {message.openPanel &&
                    !(
                      (message.assistant === 'A1' &&
                        message.openPanel.panel_id === 'demande_form') ||
                      message.assistant === 'A8'
                    ) ? (
                      <div className="chat-message__actions">
                        <button
                          type="button"
                          className="chat-action-card"
                          onClick={() => {
                            if (message.openPanel) {
                              openPanelFromDirective(message.openPanel, user.role);
                            }
                          }}
                        >
                          <PanelRightIcon size={15} />
                          <span>
                            Ouvrir « {message.openPanel.title ?? message.openPanel.panel_id} »
                          </span>
                          <ArrowRightIcon size={13} />
                        </button>
                      </div>
                    ) : null}

                    {message.role === 'assistant' && message.conversationId ? (
                      <MessageFeedbackControls
                        conversationId={message.conversationId}
                        runId={message.runId}
                      />
                    ) : null}
                  </article>
                );
              })}

              {chatMutation.isPending ? (
                <div className="ai-thinking" role="status" aria-live="polite">
                  <span className="spinner" aria-hidden="true" />
                  <span>Assistant Doxa analyse votre demande…</span>
                </div>
              ) : null}

              {networkError ? (
                <div className="ai-error-banner" role="alert">
                  <div className="ai-error-banner__text">
                    <AlertTriangleIcon size={15} />
                    <span>{networkError}</span>
                  </div>
                  {lastFailedPrompt ? (
                    <button
                      type="button"
                      className="btn btn--secondary btn--sm"
                      onClick={() => {
                        submitMessage(lastFailedPrompt);
                      }}
                    >
                      <RefreshIcon size={13} />
                      <span>Réessayer</span>
                    </button>
                  ) : null}
                </div>
              ) : null}

              <div ref={messagesEndRef} />
            </div>
          )}
        </div>
      </div>

      <div className="chat-composer-wrap">
        {activeOffreId !== null ? (
          <div className="ai-context-bar" aria-label="Contexte transmis à l’assistant">
            <SparklesIcon size={13} />
            <span>
              Contexte actif : <strong>Offre #{activeOffreId}</strong>
              {activeOffreTitle ? ` · ${activeOffreTitle}` : ''}
            </span>
            <button
              type="button"
              className="ai-context-bar__clear"
              aria-label="Retirer l’offre active du compositeur"
              onClick={() => {
                setActiveOffreContext(null);
              }}
            >
              ×
            </button>
          </div>
        ) : null}

        <form className="chat-composer" onSubmit={handleFormSubmit}>
          <label htmlFor="chat-composer-input" className="sr-only">
            Message à l’assistant Doxa
          </label>
          <textarea
            id="chat-composer-input"
            rows={2}
            className="chat-composer__input"
            placeholder={composerPlaceholder}
            value={draft}
            disabled={chatMutation.isPending}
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
              disabled={draft.trim().length === 0 || chatMutation.isPending}
            >
              <SendIcon size={15} />
            </button>
          </div>
        </form>
        <p className="chat-composer__disclaimer">
          Assistant IA Doxa — réponses sourcées et validées par schéma déclaratif (confirmation
          humaine obligatoire avant toute action).
        </p>
      </div>
    </main>
  );
}
