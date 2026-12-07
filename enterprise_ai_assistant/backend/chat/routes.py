import logging
import re

from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request
)
from ..models import Document


from ..rag.permissions import can_access_document

from ..rag.reranking import rerank_results
from sqlalchemy.orm import Session
from ..observability import (
    record_model_usage,
    record_audit_event
)
from ..database import get_db

from ..models import (
    User,
    Conversation,
    ConversationMessage
)

from ..schemas import ChatRequest, ChatResponse, UserRead

from ..auth.dependencies import get_current_user, require_permission

from ..rag.retrieval import search_company_knowledge
from ..rag.query_rewriting import rewrite_search_query

from ..rag.answer import generate_answer

router = APIRouter(
    prefix="/chat",
    tags=["AI Assistant"]
)

_GREETING_PATTERN = re.compile(
    r"^(?:hi|hello|hey|greetings|good morning|good afternoon|good evening)"
    r"(?:\s+there)?[!?,.\s]*$",
    re.IGNORECASE,
)


def is_greeting(message: str) -> bool:
    return bool(_GREETING_PATTERN.fullmatch(message.strip()))


@router.post(
    "",
    response_model=ChatResponse
)
def chat_with_assistant(
    http_request: Request,
    request: ChatRequest,
    current_user: User = Depends(require_permission("knowledge.search")),
    db: Session = Depends(get_db)
):

    try:
        request_id = getattr(
            http_request.state,
            "request_id",
            None
        )  

        # 1. Find an existing conversation or create one.
        if request.conversation_id is not None:

            conversation = (
                db.query(Conversation)
                .filter(
                    Conversation.id == request.conversation_id,
                    Conversation.user_id == current_user.id
                )
                .first()
            )

            # Return 404 instead of revealing
            # another user's conversation exists.
            if not conversation:
                raise HTTPException(
                    status_code=404,
                    detail="Conversation not found."
                )

        else:

            title = request.message[:60]

            conversation = Conversation(
                user_id=current_user.id,
                title=title
            )

            db.add(conversation)

            db.flush()

        # 2. Load recent conversation history.
        previous_messages = (
            db.query(ConversationMessage)
            .filter(
                ConversationMessage.conversation_id == conversation.id
            )
            .order_by(
                ConversationMessage.id.desc()
            )
            .limit(8)
            .all()
        )

        previous_messages.reverse()

        history = []

        for message in previous_messages:

            if not can_display_message(
                message,
                current_user,
                db
            ):

                if message.role == "assistant":

                    history.append({
                        "role": "assistant",
                        "content": (
                            "A previous response is unavailable "
                            "because document permissions changed."
                        )
                    })

                continue

            history.append({
                "role": message.role,
                "content": message.content
            })

        if is_greeting(request.message):
            generated = {
                "answer": (
                    "Hi! How can I help you with your company's "
                    "documents or policies today?"
                ),
                "sources": [],
                "model_usage": None,
            }
        else:
            search_query = rewrite_search_query(
                request.message,
                history
            )

            # 3. Search company documents.
            retrieved_candidates = search_company_knowledge(
                query=search_query,
                current_user=current_user,
                db=db,
                top_k=20
            )

            # 2. Rerank the candidates using the original
            # standalone search query.
            retrieved_results = rerank_results(
                query=search_query,
                candidates=retrieved_candidates,
                top_k=5
            )

            # 4. Generate a grounded answer.
            generated = generate_answer(
                question=request.message,
                retrieved_results=retrieved_results,
                history=history,
                request_id=request_id
            )

        # 5. Save the employee's message.
        user_message = ConversationMessage(
            conversation_id=conversation.id,
            role="user",
            content=request.message
        )

        db.add(user_message)

        # 6. Save the assistant's response and citations.
        assistant_message = ConversationMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=generated["answer"],
            sources=generated["sources"]
        )

        db.add(assistant_message)

        model_usage = generated.get("model_usage")

        if model_usage:

            record_model_usage(
                db=db,
                user_id=current_user.id,
                request_id=request_id,
                usage=model_usage
            )

        # Record that the chat operation completed.
        # Do not store the employee's message or AI answer
        # in the audit event.
        record_audit_event(
            db=db,
            actor_user_id=current_user.id,
            request_id=request_id,
            action="chat.completed",
            outcome="success",
            resource_type="conversation",
            resource_id=str(conversation.id),
            details={
                "sources_count": len(
                    generated["sources"]
                ),
                "model_called": bool(model_usage)
            }
        )

        # 7. Update conversation activity.
        conversation.updated_at = datetime.now(timezone.utc)

        # 8. Save everything.
        db.commit()

        return {
            "conversation_id": conversation.id,
            "answer": generated["answer"],
            "sources": generated["sources"]
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:

        db.rollback()

        logging.exception(
            "AI chat failed for user %s",
            current_user.id
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "The AI assistant is temporarily unavailable. "
                "Please try again."
            )
        )

@router.get("/me", response_model=UserRead)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):

    return current_user

def can_display_message(
    message: ConversationMessage,
    current_user: User,
    db: Session
):
    """
    Check whether all source documents referenced by
    a saved assistant response remain accessible.
    """

    if message.role != "assistant":
        return True

    sources = message.sources or []

    for source in sources:

        document_id = source.get("document_id")

        if document_id is None:
            continue

        document = db.get(
            Document,
            document_id
        )

        if (
            document is None
            or not can_access_document(
                document,
                current_user,
                db
            )
        ):

            return False

    return True

@router.get("/conversations")
def get_my_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    conversations = (
        db.query(Conversation)
        .filter(
            Conversation.user_id == current_user.id
        )
        .order_by(
            Conversation.updated_at.desc()
        )
        .all()
    )

    return [
        {
            "id": conversation.id,
            "title": conversation.title,
            "created_at": conversation.created_at,
            "updated_at": conversation.updated_at
        }
        for conversation in conversations
    ]

@router.get("/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: int,

    current_user: User = Depends(get_current_user),

    db: Session = Depends(get_db)
):

    # 1. Confirm the conversation belongs to this user.
    conversation = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id
        )
        .first()
    )

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found."
        )

    # 2. Load its messages.
    messages = (
        db.query(ConversationMessage)
        .filter(
            ConversationMessage.conversation_id == conversation_id
        )
        .order_by(
            ConversationMessage.id.asc()
        )
        .all()
    )

    message_results = []

    for message in messages:

        accessible = can_display_message(
            message,
            current_user,
            db
        )

        if not accessible:

            message_results.append({
                "id": message.id,
                "role": message.role,
                "content": (
                    "This previous response is unavailable "
                    "because access to one or more source "
                    "documents has changed."
                ),
                "sources": [],
                "created_at": message.created_at
            })

            continue

        message_results.append({
            "id": message.id,
            "role": message.role,
            "content": message.content,
            "sources": message.sources or [],
            "created_at": message.created_at
        })

    return {
        "conversation_id": conversation.id,
        "title": conversation.title,
        "messages": message_results
    }