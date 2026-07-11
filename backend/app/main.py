import logging
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.documents import router as documents_router
from app.api.conversations import router as conversations_router
from app.api.exports import router as exports_router
from app.api.feedback import router as feedback_router
from app.api.publishing import router as publishing_router
from app.api.rewrites import router as rewrites_router
from app.api.routes.chat import router as chat_router
from app.services.document_store import initialize_document_store
from app.services.memory_store import initialize as initialize_memory_store
from app.config.settings import APP_NAME, app_env, cors_origins, images_dir
from app.services.config_validation_service import get_readiness_status, log_startup_validation
from app.services.supabase_service import get_storage_health
from app.utils.observability import observability_status

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title=f"{APP_NAME} API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

IMAGES_DIR = images_dir()
IMAGES_DIR.mkdir(exist_ok=True)

app.mount("/images", StaticFiles(directory=IMAGES_DIR), name="images")

app.include_router(chat_router)
app.include_router(conversations_router)
app.include_router(documents_router)
app.include_router(exports_router)
app.include_router(feedback_router)
app.include_router(publishing_router)
app.include_router(rewrites_router)


@app.on_event("startup")
def startup() -> None:
    logger.info("Starting ProjectX API environment=%s cors_origins=%s", app_env(), cors_origins())
    logger.info("Observability status: %s", observability_status())
    log_startup_validation()
    initialize_document_store()
    initialize_memory_store()


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app": APP_NAME,
        "environment": app_env(),
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


@app.get("/api/health/storage")
def storage_health_check():
    return {
        **get_storage_health(),
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


@app.get("/api/health/readiness")
def readiness_check():
    status_code, payload = get_readiness_status()
    return JSONResponse(
        status_code=status_code,
        content={
            **payload,
            "app": APP_NAME,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        },
    )
