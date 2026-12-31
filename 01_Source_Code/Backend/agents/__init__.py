"""
Modular Multi-Agent Pipeline for District Grievance AI
HackFusion 4.0
"""
from .tracer import get_tracer
from .intake_agent import IntakeAgent
from .rag_duplicate_agent import RAGDuplicateAgent, get_shared_rag_agent
from .policy_gate_agent import PolicyGateAgent
from .sla_predictor import SLAPredictor
from .audit_logger import AuditLogger

__all__ = [
    "get_tracer",
    "IntakeAgent",
    "RAGDuplicateAgent",
    "get_shared_rag_agent",
    "PolicyGateAgent",
    "SLAPredictor",
    "AuditLogger"
]
