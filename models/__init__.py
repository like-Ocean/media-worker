"""Only the queue and storage mappings belong in the worker image."""
from sqlalchemy import Column, Integer, Table

from core.database import Base
from .files import File, LectureSummaryArtifact, PresentationArtifact, TranscriptionArtifact, UploadSession
from .jobs import Job, JobAttempt, WorkerHeartbeat

# Resolve FK targets without importing account or organization data.
for name in ('users', 'tenants'):
    Table(name, Base.metadata, Column('id', Integer, primary_key=True))
