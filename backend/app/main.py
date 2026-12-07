from contextlib import asynccontextmanager
import ipaddress
import json
import logging
import os
import time
from typing import Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.schemas.model_config import ModelConfig, ModelTestResponse
from app.admin_routes import router as admin_router
from app.storage.object_storage import ObjectStorageError
from app.storage.demo_backup_gate import DemoBackupGate
from app.storage.production_preflight import runtime_readiness, validate_production_configuration

from app.services.demo_corpus_service import initialize_demo_corpus
from app.services.demo_storage_health_service import get_demo_storage_status
from app.services.document_service import (
    get_document_text,
    get_object_storage,
    initialize_storage,
    list_documents,
    search_chunks,
    upload_document,
    upload_zip_documents,
    reindex_documents,
    reindex_document,
    delete_document,
    cleanup_session_documents,
)
from app.services.llm_service import (
    build_grounded_messages,
    generate_answer,
    llm_configured,
    stream_answer,
    summarize_conversation,
    validate_model_config,
    ModelProviderError,
)
from app.schemas.session import SessionResponse
from app.services.session_service import create_session, get_session, initialize_sessions, cleanup_expired_sessions, delete_sessions
from app.services.rate_limit_service import rate_limiter, session_creation_limiter
from app.services.security_audit_service import audit_security_event
from app.services.observability_service import (
    new_trace_id, record_trace, list_traces, get_trace, cleanup_session_traces,
    cleanup_expired_traces, submit_feedback,
)
from app.services.conversation_service import (
    initialize_conversations, create_conversation, get_conversation, list_conversations,
    save_message, list_messages, recent_history, delete_conversation, cleanup_session_conversations,
    get_conversation_memory, messages_to_summarize, save_conversation_summary,
)


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_production_configuration()
    initialize_storage()
    initialize_sessions()
    initialize_conversations()
    cleanup_expired_data()
    yield


app = FastAPI(
    title="Enterprise Knowledge Agent API",
    version="0.5.0",
    description="API for document ingestion, retrieval and grounded knowledge answers.",
    lifespan=lifespan,
)
# Runtime-selected Demo middleware coordinates every worker sharing the local data volume.
app.add_middleware(DemoBackupGate)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(admin_router)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=20)
    mode: Literal["auto", "keyword", "vector", "hybrid"] = "auto"
    rerank: bool = False


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=10)
    rerank: bool = False
    model_settings: ModelConfig | None = None


def cleanup_expired_data() -> None:
    expired = cleanup_expired_sessions()
    cleanup_session_conversations(expired)
    cleanup_session_documents(expired)
    cleanup_session_traces(expired)
    cleanup_expired_traces()
    delete_sessions(expired)


def _trace_diagnostics(context: dict, *, failure_stage: str | None = None, clear_failure_stage: bool = False, request_succeeded: bool = False) -> dict:
    events = context.get("model_events", [])[-20:]
    fallback_used = any(item.get("event") == "fallback_started" for item in events)
    fallback_succeeded = any(item.get("event") == "fallback_succeeded" for item in events)
    retries = sum(1 for item in events if item.get("event") == "retry")
    recovery_action = "fallback_model" if fallback_used else (
        "retry" if retries else (
            "keyword_fallback" if context.get("effective_mode") == "keyword_fallback" else
            "reranker_fallback" if context.get("reranker_status") == "failed_fallback" else "none"
        )
    )
    return {
        "failure_stage": None if clear_failure_stage else (failure_stage or context.get("failure_stage")),
        "provider_category": context.get("provider_category") or next((item.get("category") for item in reversed(events)
                                   if item.get("event") in {"fallback_started", "retry", "fallback_failed"}), None),
        "retry_count": retries,
        "fallback_used": fallback_used,
        "recovery_action": recovery_action,
        "recovery_succeeded": fallback_succeeded if fallback_used else (
            request_succeeded and bool(retries or recovery_action in {"keyword_fallback", "reranker_fallback"})
        ),
        "effective_model": next((item.get("model") for item in reversed(events) if item.get("event") == "fallback_succeeded"), None),
        "model_events": events,
    }


def _capture_model_event(context: dict, event: dict) -> None:
    context.setdefault("model_events", []).append({
        "event": str(event.get("event", ""))[:40],
        "category": str(event.get("category", ""))[:80] or None,
        "attempt": event.get("attempt"),
        "model": str(event.get("model", ""))[:128] or None,
    })
    context["model_events"] = context["model_events"][-20:]


def _session_creation_client_key(request: Request) -> str:
    # Use the ASGI peer address. Do not trust X-Forwarded-For unless a trusted
    # proxy chain is explicitly configured at the deployment boundary.
    if request.client is None:
        return "unknown"
    try:
        return ipaddress.ip_address(request.client.host).compressed
    except ValueError:
        return "unknown"


async def require_session(
    request: Request,
    x_session_token: str | None = Header(default=None),
) -> dict:
    cleanup_expired_data()
    session = get_session(x_session_token)
    if session is None:
        audit_security_event(
            "authentication_failed",
            client_ip=_session_creation_client_key(request),
            reason="missing_or_invalid_session",
        )
        raise HTTPException(status_code=401, detail="A valid demo session is required.")
    if not rate_limiter.allow(session["id"]):
        audit_security_event(
            "request_rate_limited",
            session_id=session["id"],
            client_ip=_session_creation_client_key(request),
        )
        raise HTTPException(status_code=429, detail="Too many requests. Please slow down.")
    return session


@app.post("/session", response_model=SessionResponse, tags=["session"])
async def new_session(request: Request) -> dict[str, str]:
    client_key = _session_creation_client_key(request)
    if not session_creation_limiter.allow(client_key):
        audit_security_event(
            "session_creation_rate_limited",
            client_ip=client_key,
        )
        raise HTTPException(status_code=429, detail="Too many sessions created. Please try again later.")
    created = create_session()
    audit_security_event("session_created", session_id=created["session_id"], client_ip=client_key)
    return created


@app.post("/model/test", response_model=ModelTestResponse, tags=["model"])
async def test_model(config: ModelConfig, session: dict = Depends(require_session)) -> dict:
    try:
        validate_model_config(config)
        await generate_answer(
            [{"role": "user", "content": "Reply with the single word OK."}],
            config,
            allow_fallback=False,
        )
        return {"ok": True, "message": "Model connection successful."}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        logger.warning("Model connection test failed for session %s", session["id"])
        raise HTTPException(status_code=502, detail="Model connection failed. Check the Base URL, model and API key.") from error


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "enterprise-knowledge-agent"}


@app.get("/ready", tags=["system"])
async def readiness_check() -> dict:
    result = runtime_readiness(get_object_storage)
    if not result["ready"]:
        raise HTTPException(
            status_code=503,
            detail={"status": "not_ready", "checks": result["checks"]},
        )
    return {"status": "ready", "checks": result["checks"]}


@app.post("/documents", tags=["documents"])
async def create_document(file: UploadFile = File(...), session: dict = Depends(require_session)) -> dict:
    try:
        return await upload_document(file, session["id"])
    except ValueError as error:
        audit_security_event(
            "document_upload_rejected",
            session_id=session["id"],
            reason=type(error).__name__,
        )
        raise HTTPException(status_code=400, detail=str(error)) from error
    except ObjectStorageError as error:
        audit_security_event(
            "document_storage_failed",
            session_id=session["id"],
            reason="object_storage_unavailable",
        )
        raise HTTPException(
            status_code=503,
            detail="Document storage is temporarily unavailable. Please retry.",
        ) from error
    except Exception as error:
        audit_security_event(
            "document_upload_failed",
            session_id=session["id"],
            reason=type(error).__name__,
        )
        raise HTTPException(status_code=422, detail="Unable to parse this document.") from error
    finally:
        await file.close()



@app.post("/documents/archive", tags=["documents"])
async def create_documents_archive(file: UploadFile = File(...), session: dict = Depends(require_session)) -> dict:
    try:
        return await upload_zip_documents(file, session["id"])
    except ValueError as error:
        audit_security_event(
            "document_archive_upload_rejected",
            session_id=session["id"],
            reason=type(error).__name__,
        )
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        audit_security_event(
            "document_archive_upload_failed",
            session_id=session["id"],
            reason=type(error).__name__,
        )
        logger.exception("ZIP document import failed")
        raise HTTPException(status_code=422, detail="Unable to process this ZIP archive.") from error
    finally:
        await file.close()


@app.get("/documents", tags=["documents"])
async def documents(session: dict = Depends(require_session)) -> list[dict]:
    return list_documents(session["id"])


@app.post("/documents/reindex", tags=["documents"])
async def reindex_session_documents(session: dict = Depends(require_session)) -> dict:
    try:
        return await reindex_documents(session["id"])
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.delete("/documents/{document_id}", tags=["documents"])
async def remove_document(document_id: str, session: dict = Depends(require_session)) -> dict:
    if not delete_document(document_id, session["id"]):
        audit_security_event(
            "document_access_denied",
            session_id=session["id"],
            resource_id=document_id,
            reason="delete_not_found_or_not_owned",
        )
        raise HTTPException(status_code=404, detail="Document not found.")
    audit_security_event("document_deleted", session_id=session["id"], resource_id=document_id)
    return {"deleted": True}


@app.post("/documents/{document_id}/reindex", tags=["documents"])
async def reindex_one_document(document_id: str, session: dict = Depends(require_session)) -> dict:
    try:
        result = await reindex_document(document_id, session["id"])
        if result["status"] == "failed":
            audit_security_event(
                "document_reindex_failed",
                session_id=session["id"],
                resource_id=document_id,
                reason="embedding_generation_failed",
            )
        return result
    except ValueError as error:
        if str(error) == "Document not found.":
            audit_security_event(
                "document_access_denied",
                session_id=session["id"],
                resource_id=document_id,
                reason="reindex_not_found_or_not_owned",
            )
            raise HTTPException(status_code=404, detail="Document not found.") from error
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/documents/{document_id}/text", tags=["documents"])
async def document_text(document_id: str, session: dict = Depends(require_session)) -> dict:
    document = get_document_text(document_id, session["id"])
    if document is None:
        audit_security_event(
            "document_access_denied",
            session_id=session["id"],
            resource_id=document_id,
            reason="not_found_or_not_owned",
        )
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


@app.post("/search", tags=["retrieval"])
async def search(request: SearchRequest, session: dict = Depends(require_session)) -> dict:
    try:
        return await search_chunks(request.query, request.limit, request.mode, request.rerank, session["id"])
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


async def _retrieve_for_chat(
    request: ChatRequest,
    session_id: str,
    history: list[dict] | None = None,
    summary: str | None = None,
    trace_context: dict | None = None,
) -> tuple[list[dict], list[dict]]:
    if not llm_configured(request.model_settings):
        if trace_context is not None:
            trace_context["failure_stage"] = "model_configuration"
            trace_context["provider_category"] = "model_not_configured"
        raise HTTPException(status_code=503, detail="Please configure a valid chat model in Model Settings.")
    retrieval_started = time.perf_counter()
    if trace_context is not None:
        trace_context["failure_stage"] = "retrieval"
    try:
        retrieval = await search_chunks(request.query, request.limit, "hybrid", request.rerank, session_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if trace_context is not None:
        trace_context.update({
            "requested_mode": retrieval.get("requested_mode", "hybrid"),
            "effective_mode": retrieval.get("mode"),
            "fallback_reason": retrieval.get("fallback_reason"),
            "reranker_status": retrieval.get("reranker"),
            "retrieved_chunks": retrieval.get("results", []),
            "retrieval_duration_ms": (time.perf_counter() - retrieval_started) * 1000,
        })
    messages, sources = build_grounded_messages(request.query, retrieval["results"], history=history, summary=summary)
    if trace_context is not None:
        trace_context["failure_stage"] = "model_generation"
    return messages, sources



async def _prepare_conversation_summary(conversation_id: str, model_settings=None) -> str:
    memory = get_conversation_memory(conversation_id)
    if not llm_configured(model_settings):
        return memory["summary"]
    pending = messages_to_summarize(conversation_id, keep_recent=6, batch_limit=20)
    if not pending:
        return memory["summary"]
    try:
        summary = await summarize_conversation(memory["summary"], pending, model_settings)
        save_conversation_summary(conversation_id, summary, pending[-1]["rowid"])
        return summary
    except Exception:
        # Summary is an optimization: never block a normal chat turn if summarization fails.
        logger.warning("Conversation summary update failed; using the previous summary", exc_info=True)
        return memory["summary"]




@app.post("/conversations", tags=["conversations"], status_code=201)
async def new_conversation(
    request: ConversationCreateRequest,
    session: dict = Depends(require_session),
) -> dict:
    return create_conversation(session["id"], request.title)


@app.get("/conversations", tags=["conversations"])
async def conversations(session: dict = Depends(require_session)) -> list[dict]:
    return list_conversations(session["id"])


@app.get("/conversations/{conversation_id}/messages", tags=["conversations"])
async def conversation_messages(
    conversation_id: str,
    session: dict = Depends(require_session),
) -> dict:
    conversation = get_conversation(conversation_id, session["id"])
    if conversation is None:
        audit_security_event(
            "conversation_access_denied",
            session_id=session["id"],
            resource_id=conversation_id,
            reason="not_found_or_not_owned",
        )
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation": conversation, "messages": list_messages(conversation_id)}


@app.delete("/conversations/{conversation_id}", tags=["conversations"])
async def remove_conversation(
    conversation_id: str,
    session: dict = Depends(require_session),
) -> dict:
    if not delete_conversation(conversation_id, session["id"]):
        audit_security_event(
            "conversation_access_denied",
            session_id=session["id"],
            resource_id=conversation_id,
            reason="delete_not_found_or_not_owned",
        )
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True}


@app.get("/traces", tags=["observability"])
async def request_traces(
    limit: int = 50,
    offset: int = 0,
    status: Literal["success", "no_answer", "error", "cancelled"] | None = None,
    session: dict = Depends(require_session),
) -> list[dict]:
    return list_traces(session["id"], limit=limit, offset=offset, status=status)


@app.get("/traces/{trace_id}", tags=["observability"])
async def request_trace_detail(
    trace_id: str,
    session: dict = Depends(require_session),
) -> dict:
    trace = get_trace(trace_id, session["id"])
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found.")
    return trace


@app.post("/traces/{trace_id}/feedback", tags=["observability"])
async def trace_feedback(
    trace_id: str,
    payload: dict,
    session: dict = Depends(require_session),
) -> dict:
    try:
        result = submit_feedback(
            trace_id, session["id"], str(payload.get("rating", "")),
            str(payload.get("comment", ""))[:1000] or None,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Trace not found.")
    return result


@app.post("/conversations/{conversation_id}/messages/stream", tags=["conversations"])
async def conversation_chat_stream(
    conversation_id: str,
    request: ChatRequest,
    session: dict = Depends(require_session),
):
    conversation = get_conversation(conversation_id, session["id"])
    if conversation is None:
        audit_security_event(
            "conversation_access_denied",
            session_id=session["id"],
            resource_id=conversation_id,
            reason="message_not_found_or_not_owned",
        )
        raise HTTPException(status_code=404, detail="Conversation not found.")
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query must not be empty.")

    trace_id = new_trace_id()
    trace_started = time.perf_counter()
    trace_context: dict = {}
    summary = await _prepare_conversation_summary(conversation_id, request.model_settings)
    history = recent_history(conversation_id, limit=6)
    messages, sources = await _retrieve_for_chat(
        request, session["id"], history=history, summary=summary, trace_context=trace_context
    )
    user_message = save_message(conversation_id, "user", request.query.strip())

    async def event_stream():
        def event(name: str, payload: dict) -> str:
            return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

        trace_status = "cancelled"
        model_started = None
        first_token_ms = None
        answer_parts: list[str] = []
        error = None
        try:
            yield event("sources", {
                "sources": sources,
                "retrieval": {"mode": trace_context.get("effective_mode", "hybrid"), "result_count": len(sources)},
                "user_message_id": user_message["id"],
                "trace_id": trace_id,
            })
            if not sources:
                trace_status = "no_answer"
                answer = "我暂时无法从知识库检索到相关资料，因此没有足够依据回答这个问题。请尝试换一种问法，或先上传相关文档。"
                answer_parts.append(answer)
                assistant_message = save_message(conversation_id, "assistant", answer, [])
                yield event("token", {"content": answer})
                yield event("done", {"assistant_message_id": assistant_message["id"], "trace_id": trace_id})
                return

            model_started = time.perf_counter()
            async for token in stream_answer(messages, request.model_settings, on_diagnostic=lambda item: _capture_model_event(trace_context, item)):
                if first_token_ms is None:
                    first_token_ms = (time.perf_counter() - model_started) * 1000
                answer_parts.append(token)
                yield event("token", {"content": token})
            answer = "".join(answer_parts)
            trace_context["failure_stage"] = "message_persistence"
            assistant_message = save_message(conversation_id, "assistant", answer, sources)
            trace_status = "success"
            yield event("done", {"assistant_message_id": assistant_message["id"], "trace_id": trace_id})
        except Exception as caught:
            error = caught
            trace_context["provider_category"] = getattr(caught, "category", type(caught).__name__)
            trace_status = "error"
            logger.exception("Conversation streaming response failed")
            yield event("error", {"message": getattr(caught, "public_message", "模型流式生成失败，请稍后重试。"), "category": getattr(caught, "category", type(caught).__name__), "partial": bool(answer_parts), "trace_id": trace_id})
        finally:
            model_duration = (time.perf_counter() - model_started) * 1000 if model_started is not None else None
            record_trace(
                trace_id=trace_id, session_id=session["id"], conversation_id=conversation_id,
                endpoint="conversation_stream", status=trace_status,
                total_duration_ms=(time.perf_counter() - trace_started) * 1000,
                diagnostics=_trace_diagnostics(trace_context, clear_failure_stage=trace_status in {"success", "no_answer"}, request_succeeded=trace_status == "success"),
                requested_mode=trace_context.get("requested_mode"),
                effective_mode=trace_context.get("effective_mode"),
                fallback_reason=trace_context.get("fallback_reason"),
                reranker_status=trace_context.get("reranker_status"),
                retrieved_chunks=trace_context.get("retrieved_chunks", []),
                model_name=request.model_settings.model if request.model_settings else os.getenv("LLM_MODEL"),
                retrieval_duration_ms=trace_context.get("retrieval_duration_ms"),
                model_duration_ms=model_duration, first_token_ms=first_token_ms,
                input_chars=len(request.query), output_chars=sum(len(part) for part in answer_parts),
                error_type=getattr(error, "category", type(error).__name__) if error else None,
                question=request.query, answer="".join(answer_parts), sources=sources,
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/chat", tags=["chat"])
async def chat(request: ChatRequest, session: dict = Depends(require_session)) -> dict:
    trace_id = new_trace_id()
    trace_started = time.perf_counter()
    trace_context: dict = {}
    model_started = None
    try:
        messages, sources = await _retrieve_for_chat(request, session["id"], trace_context=trace_context)
        if not sources:
            answer = "我暂时无法从知识库检索到相关资料，因此没有足够依据回答这个问题。请尝试换一种问法，或先上传相关文档。"
            record_trace(
                trace_id=trace_id, session_id=session["id"], endpoint="chat", status="no_answer",
                total_duration_ms=(time.perf_counter() - trace_started) * 1000,
                diagnostics=_trace_diagnostics(trace_context, clear_failure_stage=True, request_succeeded=True),
                requested_mode=trace_context.get("requested_mode"), effective_mode=trace_context.get("effective_mode"),
                fallback_reason=trace_context.get("fallback_reason"), reranker_status=trace_context.get("reranker_status"),
                retrieved_chunks=[], model_name=request.model_settings.model if request.model_settings else os.getenv("LLM_MODEL"),
                retrieval_duration_ms=trace_context.get("retrieval_duration_ms"), input_chars=len(request.query),
                question=request.query, answer=answer, sources=[],
            )
            return {"answer": answer, "sources": [], "retrieval": {"mode": trace_context.get("effective_mode", "hybrid"), "result_count": 0}, "trace_id": trace_id}

        model_started = time.perf_counter()
        answer = await generate_answer(messages, request.model_settings, on_diagnostic=lambda item: _capture_model_event(trace_context, item))
        record_trace(
            trace_id=trace_id, session_id=session["id"], endpoint="chat", status="success",
            total_duration_ms=(time.perf_counter() - trace_started) * 1000,
            diagnostics=_trace_diagnostics(trace_context, clear_failure_stage=True, request_succeeded=True),
            requested_mode=trace_context.get("requested_mode"), effective_mode=trace_context.get("effective_mode"),
            fallback_reason=trace_context.get("fallback_reason"), reranker_status=trace_context.get("reranker_status"),
            retrieved_chunks=trace_context.get("retrieved_chunks", []),
            model_name=request.model_settings.model if request.model_settings else os.getenv("LLM_MODEL"),
            retrieval_duration_ms=trace_context.get("retrieval_duration_ms"),
            model_duration_ms=(time.perf_counter() - model_started) * 1000,
            input_chars=len(request.query), output_chars=len(answer),
            question=request.query, answer=answer, sources=sources,
        )
        return {"answer": answer, "sources": sources, "retrieval": {"mode": trace_context.get("effective_mode", "hybrid"), "result_count": len(sources)}, "trace_id": trace_id}
    except HTTPException:
        raise
    except Exception as error:
        trace_context["provider_category"] = getattr(error, "category", type(error).__name__)
        record_trace(
            trace_id=trace_id, session_id=session["id"], endpoint="chat", status="error",
            total_duration_ms=(time.perf_counter() - trace_started) * 1000,
            diagnostics=_trace_diagnostics(trace_context),
            requested_mode=trace_context.get("requested_mode"), effective_mode=trace_context.get("effective_mode"),
            fallback_reason=trace_context.get("fallback_reason"), reranker_status=trace_context.get("reranker_status"),
            retrieved_chunks=trace_context.get("retrieved_chunks", []),
            model_name=request.model_settings.model if request.model_settings else os.getenv("LLM_MODEL"),
            retrieval_duration_ms=trace_context.get("retrieval_duration_ms"),
            model_duration_ms=(time.perf_counter() - model_started) * 1000 if model_started else None,
            input_chars=len(request.query), error_type=getattr(error, "category", type(error).__name__), question=request.query,
        )
        raise HTTPException(status_code=502, detail=getattr(error, "public_message", "模型服务请求失败，请稍后重试。")) from error


@app.post("/chat/stream", tags=["chat"])
async def chat_stream(request: ChatRequest, session: dict = Depends(require_session)):
    trace_id = new_trace_id()
    trace_started = time.perf_counter()
    trace_context: dict = {}
    messages, sources = await _retrieve_for_chat(request, session["id"], trace_context=trace_context)

    async def event_stream():
        def event(name: str, payload: dict) -> str:
            return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

        trace_status = "cancelled"
        model_started = None
        first_token_ms = None
        output_chars = 0
        answer_parts: list[str] = []
        error = None
        try:
            yield event("sources", {
                "sources": sources,
                "retrieval": {"mode": trace_context.get("effective_mode", "hybrid"), "result_count": len(sources)},
                "trace_id": trace_id,
            })
            if not sources:
                trace_status = "no_answer"
                answer = "我暂时无法从知识库检索到相关资料，因此没有足够依据回答这个问题。请尝试换一种问法，或先上传相关文档。"
                answer_parts.append(answer)
                output_chars = len(answer)
                yield event("token", {"content": answer})
                yield event("done", {"trace_id": trace_id})
                return

            model_started = time.perf_counter()
            async for token in stream_answer(messages, request.model_settings, on_diagnostic=lambda item: _capture_model_event(trace_context, item)):
                if first_token_ms is None:
                    first_token_ms = (time.perf_counter() - model_started) * 1000
                answer_parts.append(token)
                output_chars += len(token)
                yield event("token", {"content": token})
            trace_status = "success"
            yield event("done", {"trace_id": trace_id})
        except Exception as caught:
            error = caught
            trace_context["provider_category"] = getattr(caught, "category", type(caught).__name__)
            trace_status = "error"
            logger.exception("LLM streaming response failed")
            yield event("error", {"message": getattr(caught, "public_message", "模型流式生成失败，请稍后重试。"), "category": getattr(caught, "category", type(caught).__name__), "partial": bool(answer_parts), "trace_id": trace_id})
        finally:
            record_trace(
                trace_id=trace_id, session_id=session["id"], endpoint="chat_stream", status=trace_status,
                total_duration_ms=(time.perf_counter() - trace_started) * 1000,
                diagnostics=_trace_diagnostics(trace_context, failure_stage=None if trace_status in {"success", "no_answer"} else trace_context.get("failure_stage")),
                requested_mode=trace_context.get("requested_mode"), effective_mode=trace_context.get("effective_mode"),
                fallback_reason=trace_context.get("fallback_reason"), reranker_status=trace_context.get("reranker_status"),
                retrieved_chunks=trace_context.get("retrieved_chunks", []),
                model_name=request.model_settings.model if request.model_settings else os.getenv("LLM_MODEL"),
                retrieval_duration_ms=trace_context.get("retrieval_duration_ms"),
                model_duration_ms=(time.perf_counter() - model_started) * 1000 if model_started else None,
                first_token_ms=first_token_ms, input_chars=len(request.query), output_chars=output_chars,
                error_type=getattr(error, "category", type(error).__name__) if error else None,
                question=request.query, answer="".join(answer_parts), sources=sources,
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@app.get("/demo/status", tags=["demo"])
async def demo_storage_status(session: dict = Depends(require_session)) -> dict:
    try:
        return get_demo_storage_status(session["id"])
    except Exception as error:
        logger.warning("Demo storage status check failed for session %s", session["id"])
        raise HTTPException(status_code=503, detail="Demo storage status is temporarily unavailable.") from error


@app.post("/demo/corpus/initialize", tags=["demo"])
async def initialize_demo_corpus_route(session: dict = Depends(require_session)) -> dict:
    try:
        return initialize_demo_corpus(session["id"])
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        logger.exception("Demo corpus initialization failed for session %s", session["id"])
        raise HTTPException(status_code=500, detail="Unable to initialize demo knowledge documents.") from error
