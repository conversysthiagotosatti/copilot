"""Schemas for executive / managerial / operational reports."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ReportSection(BaseModel):
    title: str
    items: list[dict[str, Any]] = Field(default_factory=list)
    narrative: str = ""


class BusinessReport(BaseModel):
    report_type: str
    title: str
    subtitle: str = ""
    tenant_id: str | None = None
    scope: str = "tenant"
    period_label: str = ""
    date_from: datetime | None = None
    date_to: datetime | None = None
    generated_at: datetime
    executive_summary: str = ""
    sections: list[ReportSection] = Field(default_factory=list)
    kpis: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list)
