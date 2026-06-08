from .celery_app import celery_app
from .ingest import ingest_document
from .logger import get_logger


logger = get_logger()


@celery_app.task(name="tasks.ingest_document", bind=True)
def ingest_document_task(self, document_id: str, file_path: str):
    logger.info("Celery ingestion task started", extra={"documentId": document_id})
    return ingest_document(document_id, file_path)

