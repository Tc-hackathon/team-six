"""Routes HTTP du module assistant (100 % Chat-Centric, 5 rôles internes).

Endpoints exposés :
- `POST /api/assistant/chat` : tour conversationnel retournant `ui_blocks[]` + `open_panel`
- `POST /api/assistant/actions/{action_id}/approve` : confirmation / rejet humain (`interrupt()`)
- `GET /api/assistant/runs/{run_id}` : trace locale d'exécution (`ai_run_logs`)
- `POST /api/assistant/feedback` : retour utilisateur 👍/👎 (`ia_feedback`)
"""

from fastapi import APIRouter, status

from recrutement_api.core.db import SessionDep
from recrutement_api.modules.assistant.context import AgentUserContextDep
from recrutement_api.modules.assistant.schemas import (
    ActionApprovalRequest,
    ActionApprovalResponse,
    ChatRequest,
    ChatResponse,
    FeedbackRequest,
    FeedbackResponse,
    RunDetailResponse,
)
from recrutement_api.modules.assistant.service import (
    get_run_detail,
    handle_action_approval,
    handle_chat,
    record_feedback,
)

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Envoyer un message à l'assistant IA (5 rôles internes)",
)
def chat(
    payload: ChatRequest,
    context: AgentUserContextDep,
    session: SessionDep,
) -> ChatResponse:
    return handle_chat(session, context, payload)


@router.post(
    "/actions/{action_id}/approve",
    response_model=ActionApprovalResponse,
    summary="Confirmer ou refuser une action IA en attente de validation humaine",
)
def approve_action(
    action_id: str,
    payload: ActionApprovalRequest,
    context: AgentUserContextDep,
    session: SessionDep,
) -> ActionApprovalResponse:
    return handle_action_approval(session, context, action_id, payload)


@router.get(
    "/runs/{run_id}",
    response_model=RunDetailResponse,
    summary="Consulter les traces locales d'une exécution IA (ai_run_logs)",
)
def read_run(
    run_id: str,
    context: AgentUserContextDep,
    session: SessionDep,
) -> RunDetailResponse:
    return get_run_detail(session, context, run_id)


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enregistrer un retour utilisateur 👍/👎 sur une réponse de l'assistant",
)
def create_feedback(
    payload: FeedbackRequest,
    context: AgentUserContextDep,
    session: SessionDep,
) -> FeedbackResponse:
    return record_feedback(session, context, payload)
