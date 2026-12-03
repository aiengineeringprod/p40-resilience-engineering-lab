"""Durable lab runs in PostgreSQL.

One row per run. The unique (tenant, idempotency key) constraint makes replay safe, and the stored
fingerprint rejects a reused key with a different payload (409). Records are stored as JSONB; a
run record keeps only the fixture's requests, attempts and summary. It holds no request content
beyond the purpose and correlation id the caller supplied.
"""
from __future__ import annotations  # defers annotations: a class in this module defines a method named list

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, String, UniqueConstraint, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .contracts import DomainError, LabRun


class Base(DeclarativeBase):
    pass


class LabRunRow(Base):
    __tablename__ = "lab_runs"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_run_idempotency"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    fault_kind: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    record: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Store:
    def __init__(self, url: str):
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def initialize(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def ready(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self.engine.dispose()

    async def find_by_key(self, tenant_id: str, key: str) -> tuple[LabRun, str] | None:
        async with self.sessions() as session:
            row = (
                await session.execute(
                    select(LabRunRow).where(
                        LabRunRow.tenant_id == tenant_id, LabRunRow.idempotency_key == key
                    )
                )
            ).scalar_one_or_none()
        if row is None:
            return None
        return LabRun.model_validate(row.record), row.fingerprint

    async def save(self, run: LabRun, key: str, fingerprint: str) -> None:
        """Insert the run. A concurrent duplicate key raises DomainError (409 or replay by caller)."""
        row = LabRunRow(
            id=str(run.id),
            tenant_id=run.tenant_id,
            idempotency_key=key,
            fingerprint=fingerprint,
            fault_kind=run.settings["fault"]["kind"],
            created_at=run.created_at,
            record=run.model_dump(mode="json"),
        )
        try:
            async with self.sessions() as session, session.begin():
                session.add(row)
        except IntegrityError:
            raise DomainError(409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was used with a different payload") from None

    async def get(self, run_id: UUID | str, tenant_id: str) -> LabRun:
        async with self.sessions() as session:
            row = await session.get(LabRunRow, str(run_id))
        if row is None or row.tenant_id != tenant_id:
            raise DomainError(404, "RUN_NOT_FOUND", "No fault-injection run with that ID in this tenant")
        return LabRun.model_validate(row.record)

    async def list(self, tenant_id: str, limit: int = 20) -> list[LabRun]:
        async with self.sessions() as session:
            rows = (
                (
                    await session.execute(
                        select(LabRunRow)
                        .where(LabRunRow.tenant_id == tenant_id)
                        .order_by(LabRunRow.created_at.desc())
                        .limit(limit)
                    )
                )
                .scalars()
                .all()
            )
        return [LabRun.model_validate(row.record) for row in rows]
