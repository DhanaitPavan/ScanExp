"""Trusted scientific and regulatory source connector registry."""

from app.core.config import Settings
from app.retrieval.base import EvidenceSourceConnector
from app.retrieval.sources.dailymed import DailyMedConnector
from app.retrieval.sources.efsa import EfsaConnector
from app.retrieval.sources.fda import OpenFdaConnector
from app.retrieval.sources.fssai import FssaiConnector
from app.retrieval.sources.nih_ods import NihOdsConnector
from app.retrieval.sources.pubchem import PubChemConnector
from app.retrieval.sources.pubmed import PubMedConnector


def get_default_connectors(settings: Settings) -> list[EvidenceSourceConnector]:
    """Instantiate all modular trusted-source connectors using backend-only settings."""
    return [
        PubChemConnector(),
        NihOdsConnector(),
        DailyMedConnector(),
        OpenFdaConnector(api_key=settings.openfda_api_key),
        EfsaConnector(),
        FssaiConnector(base_url=None),
        PubMedConnector(api_key=settings.ncbi_api_key),
    ]


__all__ = [
    "PubChemConnector",
    "NihOdsConnector",
    "DailyMedConnector",
    "OpenFdaConnector",
    "EfsaConnector",
    "FssaiConnector",
    "PubMedConnector",
    "get_default_connectors",
]
