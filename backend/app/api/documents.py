from __future__ import annotations

from uuid import uuid4

from anyio import to_thread
from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import JSONResponse

from app.services.auth_service import CurrentUser, get_current_user
from app.config.settings import vector_backend
from app.services.document_chunk_service import get_chunk_by_local_id, save_document_chunks
from app.services.document_persistence_service import (
    create_document_record,
    database_enabled as document_database_enabled,
    file_storage_enabled as document_file_storage_enabled,
    format_document as format_persisted_document,
    list_documents as list_persisted_documents,
    mark_document_failed,
    update_document_record,
    upload_pdf_file,
)
from app.services.document_store import add_document, get_chunk_context, get_document_chunk, list_document_metadata, save_uploaded_pdf
from app.services.pdf_loader import MAX_PDF_BYTES, PDFLoadError, extract_pdf_from_path
from app.utils.observability import add_trace_outputs, trace_block
from app.utils.source_context import build_source_display_text, clean_source_context_for_display

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _display_context_for_chunk(document_id: str, chunk_index: int, raw_text: str) -> str:
    context = get_chunk_context(document_id, chunk_index)
    if not context:
        return clean_source_context_for_display(raw_text)
    return build_source_display_text(
        before=str(context.get("before") or ""),
        highlight=str(context.get("highlight") or raw_text),
        after=str(context.get("after") or ""),
    )


@router.get("")
async def list_documents(current_user: CurrentUser = Depends(get_current_user)):
    if document_database_enabled():
        rows = await to_thread.run_sync(lambda: list_persisted_documents(current_user.user_id))
        return {"success": True, "mode": "supabase", "documents": [format_persisted_document(row) for row in rows]}

    documents = await to_thread.run_sync(lambda: list_document_metadata(user_id=current_user.user_id))
    return {
        "success": True,
        "mode": "local",
        "documents": [
            {
                "document_id": document.document_id,
                "filename": document.filename,
                "pages": document.pages,
                "page_count": document.pages,
                "characters": document.characters,
                "chunk_count": document.num_chunks,
                "chunks_indexed": document.num_chunks,
                "status": document.status,
                "ready": document.status == "indexed",
                "user_id": document.user_id,
            }
            for document in documents
        ],
    }


@router.post("/upload")
async def upload_documents(files: list[UploadFile] = File(...), current_user: CurrentUser = Depends(get_current_user)):
    with trace_block("projectx.documents.upload_batch", metadata={"file_count": len(files or []), "user_id": current_user.user_id}) as run:
        if not files:
            add_trace_outputs(run, indexed_count=0, error_count=1)
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"success": False, "error": "Upload at least one PDF file."},
            )

        documents = []
        errors = []
        for upload in files:
            filename = upload.filename or "document.pdf"
            if not filename.lower().endswith(".pdf"):
                errors.append({"filename": filename, "status": "error", "error": "Only PDF files are supported."})
                continue
            if getattr(upload, "size", None) is not None and upload.size > MAX_PDF_BYTES:
                errors.append(
                    {
                        "filename": filename,
                        "status": "error",
                        "error": "PDF is too large. Upload a file smaller than 25 MB.",
                    }
                )
                continue

            document_id = f"doc_{uuid4().hex}"
            saved_path = None
            supabase_document_id = None
            storage_info = None
            try:
                await upload.seek(0)
                saved_path = await to_thread.run_sync(lambda: save_uploaded_pdf(document_id, upload.file))
                file_size_bytes = saved_path.stat().st_size
                if document_database_enabled():
                    row = await to_thread.run_sync(
                        lambda: create_document_record(
                            user_id=current_user.user_id,
                            local_document_id=document_id,
                            filename=filename,
                            original_filename=filename,
                            size_bytes=file_size_bytes,
                            status="indexing",
                            metadata={"source": "pdf_upload"},
                        )
                    )
                    supabase_document_id = row.get("id") if row else None

                if document_file_storage_enabled():
                    try:
                        storage_info = await to_thread.run_sync(
                            lambda: upload_pdf_file(
                                user_id=current_user.user_id,
                                local_document_id=document_id,
                                filename=filename,
                                path=saved_path,
                            )
                        )
                        if storage_info and supabase_document_id:
                            await to_thread.run_sync(
                                lambda: update_document_record(
                                    user_id=current_user.user_id,
                                    supabase_document_id=supabase_document_id,
                                    storage_bucket=storage_info.get("bucket"),
                                    storage_path=storage_info.get("path"),
                                )
                            )
                    except Exception as exc:
                        await to_thread.run_sync(
                            lambda: mark_document_failed(
                                user_id=current_user.user_id,
                                supabase_document_id=supabase_document_id,
                                error=f"Storage upload failed: {type(exc).__name__}",
                            )
                        )
                        raise RuntimeError("Supabase PDF upload failed.") from exc

                extracted = await to_thread.run_sync(
                    lambda: extract_pdf_from_path(saved_path, filename, file_size_bytes)
                )
                metadata = await to_thread.run_sync(
                    lambda: add_document(
                        document_id=document_id,
                        filename=filename,
                        chunks=extracted.chunks,
                        pages=extracted.pages,
                        characters=extracted.characters,
                        file_path=saved_path,
                        file_size_bytes=file_size_bytes,
                        user_id=current_user.user_id,
                    )
                )
                if supabase_document_id:
                    try:
                        inserted_chunks = await to_thread.run_sync(
                            lambda: save_document_chunks(
                                user_id=current_user.user_id,
                                supabase_document_id=supabase_document_id,
                                local_document_id=document_id,
                                filename=metadata.filename,
                                original_filename=filename,
                                chunks=extracted.chunks,
                            )
                        )
                    except Exception as exc:
                        await to_thread.run_sync(
                            lambda: mark_document_failed(
                                user_id=current_user.user_id,
                                supabase_document_id=supabase_document_id,
                                error=f"Chunk persistence failed: {type(exc).__name__}",
                            )
                        )
                        if vector_backend() == "pgvector":
                            raise RuntimeError("Supabase chunk persistence failed.") from exc
                        inserted_chunks = 0

                if supabase_document_id:
                    await to_thread.run_sync(
                        lambda: update_document_record(
                            user_id=current_user.user_id,
                            supabase_document_id=supabase_document_id,
                            status="ready",
                            page_count=metadata.pages,
                            chunk_count=metadata.num_chunks,
                            size_bytes=file_size_bytes,
                            storage_bucket=storage_info.get("bucket") if storage_info else None,
                            storage_path=storage_info.get("path") if storage_info else None,
                            metadata={
                                "local_document_id": metadata.document_id,
                                "characters": metadata.characters,
                                "local_status": metadata.status,
                                "pgvector_chunk_count": inserted_chunks,
                            },
                        )
                    )
                documents.append(
                    {
                        "document_id": metadata.document_id,
                        "supabase_document_id": supabase_document_id,
                        "filename": metadata.filename,
                        "pages": metadata.pages,
                        "page_count": metadata.pages,
                        "characters": metadata.characters,
                        "chunk_count": metadata.num_chunks,
                        "chunks_indexed": metadata.num_chunks,
                        "status": metadata.status,
                        "ready": metadata.status == "indexed",
                        "message": "PDF indexed successfully.",
                        "user_id": metadata.user_id,
                        "storage_bucket": storage_info.get("bucket") if storage_info else None,
                        "storage_path": storage_info.get("path") if storage_info else None,
                    }
                )
            except PDFLoadError as exc:
                if saved_path is not None:
                    saved_path.unlink(missing_ok=True)
                await to_thread.run_sync(
                    lambda: mark_document_failed(
                        user_id=current_user.user_id,
                        supabase_document_id=supabase_document_id,
                        error=str(exc),
                    )
                )
                logger.warning("PDF load failed filename=%s error=%s", filename, type(exc).__name__)
                errors.append({"filename": filename, "status": "error", "error": "Could not read this PDF. Please try another file."})
            except Exception as exc:
                await to_thread.run_sync(
                    lambda: mark_document_failed(
                        user_id=current_user.user_id,
                        supabase_document_id=supabase_document_id,
                        error=str(exc),
                    )
                )
                logger.exception("Document indexing failed filename=%s", filename)
                errors.append({"filename": filename, "status": "error", "error": "Document indexing failed. Please try again."})
            finally:
                await upload.close()

        add_trace_outputs(
            run,
            indexed_count=len(documents),
            error_count=len(errors),
            document_ids=[document["document_id"] for document in documents],
        )
        if not documents:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"success": False, "error": "No PDFs were indexed.", "documents": errors},
            )

        return {"success": True, "documents": [*documents, *errors]}


@router.get("/{document_id}/chunks/{chunk_index}")
async def get_chunk(document_id: str, chunk_index: int, current_user: CurrentUser = Depends(get_current_user)):
    chunk = get_document_chunk(document_id, chunk_index)
    if chunk is None and vector_backend() == "pgvector":
        chunk = await to_thread.run_sync(
            lambda: get_chunk_by_local_id(
                user_id=current_user.user_id,
                local_document_id=document_id,
                chunk_index=chunk_index,
            )
        )
    if chunk is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"success": False, "error": "Document chunk not found."},
        )

    return {
        "success": True,
        "document_id": chunk.document_id,
        "filename": chunk.filename,
        "page": chunk.page_number,
        "chunk_index": chunk.chunk_index,
        "text": chunk.text,
        "raw_text": chunk.text,
        "display_text": _display_context_for_chunk(document_id, chunk_index, chunk.text),
    }


@router.get("/{document_id}/chunks/{chunk_index}/context")
async def get_chunk_with_context(document_id: str, chunk_index: int, current_user: CurrentUser = Depends(get_current_user)):
    context = get_chunk_context(document_id, chunk_index)
    if context is None and vector_backend() == "pgvector":
        chunk = await to_thread.run_sync(
            lambda: get_chunk_by_local_id(
                user_id=current_user.user_id,
                local_document_id=document_id,
                chunk_index=chunk_index,
            )
        )
        if chunk is not None:
            context = {
                "document_id": chunk.document_id,
                "filename": chunk.filename,
                "page": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "before": "",
                "highlight": chunk.text,
                "after": "",
            }
    if context is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"success": False, "error": "Document chunk not found."},
        )
    display_text = build_source_display_text(
        before=str(context.get("before") or ""),
        highlight=str(context.get("highlight") or ""),
        after=str(context.get("after") or ""),
    )
    return {"success": True, **context, "display_text": display_text}
