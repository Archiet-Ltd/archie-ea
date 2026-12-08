"""MCP write tools: record_requirement and record_gap.

These tools create Proposed Requirement and Proposed Gap elements in the
token's organisation through the same create_backbone_element writer that
app/api/v1/verifier.py uses for POST /requirements and POST /gaps.

They are gated behind the mcp:write scope and are only visible in tools/list
when the caller's token carries that scope.
"""

from __future__ import annotations

import logging

from flask import g
from flask_login import current_user

from app.extensions import db
from app.modules.ai_chat.tools.registry import TOOL_SCHEMAS
from app.services.archimate_backbone import create_backbone_element

logger = logging.getLogger(__name__)

# Scope constant - defined here as fallback, imported from oauth_provider.scopes in blueprint.py
MCP_WRITE_SCOPE = "mcp:write"


# --------------------------------------------------------------------------- #
# Tool schemas                                                                #
# --------------------------------------------------------------------------- #

RECORD_REQUIREMENT_SCHEMA = {
    "name": "record_requirement",
    "surfaces": ["mcp"],
    "route": "mcp_write.record_requirement",
    "fenced_fields": [],
    "risk_class": "write",
    "mutates": True,
    "record_types_written": ["ArchiMateElement"],
    "description": (
        "Record a new Proposed Requirement in the organisation. "
        "Provide an EARS-style sentence or a plain requirement statement. "
        "Returns the created element's ID. Requires mcp:write scope."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "sentence": {
                "type": "string",
                "description": "The requirement statement (EARS-style or plain text)",
            },
            "name": {
                "type": "string",
                "description": "Optional short name for the requirement (defaults to sentence)",
            },
        },
        "required": ["sentence"],
    },
    "tier": "auto",
}

RECORD_GAP_SCHEMA = {
    "name": "record_gap",
    "surfaces": ["mcp"],
    "route": "mcp_write.record_gap",
    "fenced_fields": [],
    "risk_class": "write",
    "mutates": True,
    "record_types_written": ["ArchiMateElement"],
    "description": (
        "Record a new Proposed Gap in the organisation. "
        "Requires name, difference, closing_condition, and date. "
        "Optional requirement_id links the gap to an existing Requirement. "
        "Returns the created element's ID. Requires mcp:write scope."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "Short name for the gap",
            },
            "difference": {
                "type": "string",
                "description": "Description of the difference/gap",
            },
            "closing_condition": {
                "type": "string",
                "description": "Condition that would close this gap (required)",
            },
            "date": {
                "type": "string",
                "description": "Date associated with the gap (e.g., '2026-12-01')",
            },
            "requirement_id": {
                "type": "integer",
                "description": "Optional ID of a Requirement element to link this gap to",
            },
        },
        "required": ["name", "difference", "closing_condition", "date"],
    },
    "tier": "auto",
}

# Add schemas to the global catalogue
TOOL_SCHEMAS.append(RECORD_REQUIREMENT_SCHEMA)
TOOL_SCHEMAS.append(RECORD_GAP_SCHEMA)


# --------------------------------------------------------------------------- #
# Handlers                                                                    #
# --------------------------------------------------------------------------- #

def _tool_record_requirement(args: dict) -> dict:
    """Create a Proposed Requirement element."""
    sentence = (args.get("sentence") or "").strip()
    name = (args.get("name") or sentence).strip()

    if not name:
        return {"success": False, "error": {"code": "VALIDATION_ERROR", "message": "a requirement name or sentence is required"}}

    # Build description similar to verifier.py post_requirement
    description_parts = [sentence or name]
    # Note: we don't have pattern, stakeholder, screen, test, source_element from MCP args
    # but we could add them later if needed

    org_id = g.current_org_id
    if org_id is None or org_id != getattr(current_user, "organization_id", None):
        return {"success": False, "error": {"code": "FORBIDDEN", "message": "Organisation scope unavailable."}}

    try:
        element = create_backbone_element(
            element_type="Requirement",
            layer="motivation",
            name=name[:500],
            description="\n".join(description_parts),
            organization_id=org_id,
        )
        element.status = "Proposed"
        element.source_kind = "assistant"
        element.source_ref = "mcp:record_requirement"
        element.source_label = "mcp_assistant"
        db.session.commit()

        logger.info("mcp record_requirement created element id=%s org=%s", element.id, org_id)
        return {"success": True, "element_id": element.id}
    except Exception:
        db.session.rollback()
        logger.exception("mcp record_requirement failed")
        return {"success": False, "error": {"code": "INTERNAL_ERROR", "message": "The tool failed."}}


def _tool_record_gap(args: dict) -> dict:
    """Create a Proposed Gap element."""
    name = (args.get("name") or "").strip()
    closing_condition = (args.get("closing_condition") or "").strip()
    difference = (args.get("difference") or "").strip()
    date = (args.get("date") or "").strip()
    requirement_id = args.get("requirement_id")

    if not name:
        return {"success": False, "error": {"code": "VALIDATION_ERROR", "message": "name is required", "details": {"name": "required"}}}
    if not closing_condition:
        return {"success": False, "error": {"code": "VALIDATION_ERROR", "message": "closing_condition is required", "details": {"closing_condition": "required"}}}

    org_id = g.current_org_id
    if org_id is None or org_id != getattr(current_user, "organization_id", None):
        return {"success": False, "error": {"code": "FORBIDDEN", "message": "Organisation scope unavailable."}}

    # If requirement_id provided, verify it exists in the same organisation
    if requirement_id is not None:
        from app.models.archimate_core import ArchiMateElement
        req_element = ArchiMateElement.query.filter_by(
            id=requirement_id, type="Requirement", organization_id=org_id
        ).first()
        if req_element is None:
            return {"success": False, "error": {"code": "VALIDATION_ERROR", "message": "requirement not found in this organisation", "details": {"requirement_id": "requirement not found in this organisation"}}}

    # Build description from the gap fields
    description_parts = []
    if difference:
        description_parts.append(f"Difference: {difference}")
    if closing_condition:
        description_parts.append(f"Closing condition: {closing_condition}")
    if date:
        description_parts.append(f"Date: {date}")
    if requirement_id:
        description_parts.append(f"Linked requirement: {requirement_id}")

    try:
        element = create_backbone_element(
            element_type="Gap",
            layer="Implementation",
            name=name[:500],
            description="\n".join(description_parts) if description_parts else name,
            organization_id=org_id,
        )
        element.status = "Proposed"
        element.source_kind = "assistant"
        element.source_ref = "mcp:record_gap"
        element.source_label = "mcp_assistant"

        # Store gap-specific fields in custom_properties
        props = {
            "source_model": "Gap",
            "difference": difference,
            "closing_condition": closing_condition,
            "date": date,
        }
        if requirement_id is not None:
            props["requirement_id"] = requirement_id
        element.custom_properties = props

        db.session.commit()

        logger.info("mcp record_gap created element id=%s org=%s", element.id, org_id)
        return {"success": True, "element_id": element.id}
    except Exception:
        db.session.rollback()
        logger.exception("mcp record_gap failed")
        return {"success": False, "error": {"code": "INTERNAL_ERROR", "message": "The tool failed."}}


# --------------------------------------------------------------------------- #
# Installation                                                                #
# --------------------------------------------------------------------------- #

def install_mcp_write_tools(executor_cls) -> int:
    """Install _tool_record_requirement and _tool_record_gap on the executor."""
    installed = 0

    for name, fn in (
        ("record_requirement", _tool_record_requirement),
        ("record_gap", _tool_record_gap),
    ):
        attribute = f"_tool_{name}"
        if hasattr(executor_cls, attribute):
            raise RuntimeError(
                f"ToolExecutor already defines {attribute}; a connector tool name "
                "must have exactly one implementation"
            )

        def _make(handler):
            def _tool(self, args: dict) -> dict:
                return handler(args)
            return _tool

        method = _make(fn)
        method.__name__ = attribute
        setattr(executor_cls, attribute, method)
        installed += 1

    return installed


# --------------------------------------------------------------------------- #
# Connector tool listing (write tools)                                        #
# --------------------------------------------------------------------------- #

def connector_write_tools() -> list[dict]:
    """The write tools the connector publishes when the token has mcp:write scope.

    Returns tools in the same wire format as connector_tools(), but with
    readOnlyHint: false.
    """
    tools = []
    for schema in (RECORD_REQUIREMENT_SCHEMA, RECORD_GAP_SCHEMA):
        tools.append({
            "name": schema["name"],
            "description": schema["description"],
            "inputSchema": schema["parameters"],
            "annotations": {"readOnlyHint": False},
        })
    return sorted(tools, key=lambda t: t["name"])
