"""Workflow orchestration detection."""

from __future__ import annotations

import re

from app.intent.schemas import EnterpriseIntent, IntentClassification

_WORKFLOW_IDS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)onboarding"), "onboarding"),
    (re.compile(r"(?i)provision(ar|ing)?\s+ambiente"), "provision_environment"),
    (re.compile(r"(?i)deploy\s+(stack|application)"), "deploy_application_stack"),
    (re.compile(r"(?i)pipeline\s+completo"), "full_pipeline"),
    (re.compile(r"(?i)vmware.*provision"), "vmware_provision"),
)


class WorkflowOrchestrationEngine:
    def detect(
        self,
        query: str,
        classification: IntentClassification,
    ) -> tuple[bool, str | None]:
        if classification.intent != EnterpriseIntent.workflow:
            if EnterpriseIntent.workflow not in classification.secondary_intents:
                return False, None

        for pat, wf_id in _WORKFLOW_IDS:
            if pat.search(query):
                return True, wf_id

        if classification.intent == EnterpriseIntent.workflow:
            return True, "generic_cloud_workflow"
        return False, None
