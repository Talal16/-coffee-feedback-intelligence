from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from cfi.contracts.collection import CollectionManifest, CollectionStatus
from cfi.contracts.pipeline import AnalysisRequest


def test_collection_manifest_defaults_analysis_to_pending() -> None:
    manifest = CollectionManifest(
        tenant_id="tenant-1",
        source_id="source-1",
        connector_type="csv",
        collection_status=CollectionStatus.COMPLETED,
        records_collected=4,
        records_failed=0,
        period_from=datetime(2026, 1, 1, tzinfo=UTC),
        permissions_verified=True,
        source_metadata_preserved=True,
        run_id="run-1",
    )
    assert manifest.analysis_status == "pending"


def test_collection_manifest_rejects_negative_counts() -> None:
    with pytest.raises(ValidationError):
        CollectionManifest(
            tenant_id="tenant-1",
            source_id="source-1",
            connector_type="csv",
            collection_status="completed",
            records_collected=-1,
            records_failed=0,
            permissions_verified=True,
            source_metadata_preserved=True,
            run_id="run-1",
        )


def test_analysis_requires_quality_handoff() -> None:
    with pytest.raises(ValidationError):
        AnalysisRequest(
            tenant_id="tenant-1",
            validated_record_ids=[],
            analysis_version="v1",
        )
