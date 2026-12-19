from contracts.media_jobs import (
    DocumentPayload, FileInspectPayload, PresentationPayload, StorageCleanupPayload, SummaryPayload, TranscriptionPayload,
)
from .document_extract import extract_document
from .file_inspect import inspect_file
from .presentation_pdf import convert_presentation
from .transcribe_audio import transcribe_audio as handle_audio
from .lecture_summary import summarize_lecture
from .storage_cleanup import cleanup_storage

HANDLERS = {
    DocumentPayload.job_type: extract_document,
    FileInspectPayload.job_type: inspect_file,
    PresentationPayload.job_type: convert_presentation,
    TranscriptionPayload.job_type: handle_audio,
    SummaryPayload.job_type: summarize_lecture,
    StorageCleanupPayload.job_type: cleanup_storage,
}
