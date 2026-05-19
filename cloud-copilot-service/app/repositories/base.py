"""Repository helpers with mandatory tenant scoping."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, select
from sqlalchemy.ext.asyncio import AsyncSession


def tenant_filter(
    tenant_id: UUID,
    column: ColumnElement[Any],
) -> ColumnElement[bool]:
    return column == tenant_id


async def scalars_all(session: AsyncSession, stmt: Select[Any]) -> Sequence[Any]:
    result = await session.scalars(stmt)
    return result.all()


async def first_or_none(session: AsyncSession, stmt: Select[Any]) -> Any | None:
    result = await session.scalars(stmt.limit(1))
    return result.first()


def select_for_tenant(
    model: Any,
    tenant_column: ColumnElement[Any],
    tenant_id: UUID,
) -> Select[Any]:
    return select(model).where(tenant_filter(tenant_id, tenant_column))
