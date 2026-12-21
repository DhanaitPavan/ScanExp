from datetime import datetime, timezone
import json
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.formulation_analyzer import analyze_formulation
from app.analysis.guardrails import (
    collect_allowed_quantities,
    is_prohibited_medical_question,
    sanitize_claims,
)
from app.analysis.ingredient_analyzer import IngredientAnalysisOutput, analyze_single_ingredient
from app.analysis.llm_provider import LlmProvider, get_llm_provider
from app.core.config import Settings
from app.core.logging import get_logger
from app.db.models.report import Report
from app.db.models.scan import Scan
from app.pipeline.ingredient_catalog import CATALOG_BY_ID
from app.retrieval.base import RetrievedPassage, SourceQuery
from app.retrieval.orchestrator import IngredientEvidenceBundle, RetrievalOrchestrator
from app.retrieval.rag import RagContextBuilder
from app.schemas.common import Category
from app.schemas.report import (
    Reference,
    Report as ReportSchema,
    ReportInputQuality,
    ReportMeta,
    ReportSummary,
)
from app.services.sse import broker

logger = get_logger("scanexp.analysis_engine")

_FOLLOW_UP_SYSTEM_PROMPT = (
    "You are ScanExp's citation-bound Q&A assistant. "
    "Answer the user's question strictly using ONLY the provided ALLOWED_CITATIONS passages. "
    "If the passages cannot answer the question, set refused=true and explain why honestly. "
    "Never give dosing advice or suggest replacing medicines with natural ingredients. "
    "Return ONLY valid JSON: "
    '{"answer": "...", "citationIds": ["..."], "refused": false, "reason": null}'
)


def _passage_to_reference(p: RetrievedPassage) -> Reference:
    return Reference(
        citation_id=p.citation_id,
        source=p.source,
        source_kind=p.source_kind,
        title=p.title,
        identifier=p.identifier,
        date=p.published_date,
        excerpt=p.excerpt,
        study_type=p.study_type,
        evidence_grade=p.evidence_grade,
        url=p.url,
        retrieved_at=p.retrieved_at,
    )


class AnalysisEngine:
    """Orchestrates retrieval -> per-ingredient analysis -> formulation analysis -> validated Report."""

    def __init__(
        self,
        *,
        settings: Settings,
        orchestrator: RetrievalOrchestrator | None = None,
        llm: LlmProvider | None = None,
    ) -> None:
        self._settings = settings
        self._orchestrator = orchestrator or RetrievalOrchestrator(settings=settings)
        self._llm = llm or get_llm_provider(settings)
        self._rag = RagContextBuilder()

    async def run_for_scan(self, db: AsyncSession, scan: Scan) -> tuple[str, ReportSchema]:
        run_id = str(uuid.uuid4())
        category: Category = scan.category  # type: ignore[arg-type]
        scan.latest_run_id = run_id
        scan.status = "processing"
        await db.flush()

        await broker.publish(scan.id, "stage", {"stage": "retrieving"})

        # 1. Retrieve evidence per resolved ingredient (with DB caching)
        bundles_by_canonical: dict[str, IngredientEvidenceBundle] = {}
        all_passages_by_id: dict[str, RetrievedPassage] = {}

        for item in scan.ingredients:
            if item.status != "resolved" or not item.canonical_id:
                continue
            if item.canonical_id in bundles_by_canonical:
                continue
            entry = CATALOG_BY_ID.get(item.canonical_id)
            query = SourceQuery(
                canonical_id=item.canonical_id,
                name=entry.name if entry else (item.canonical_name or item.raw_text),
                synonyms=tuple(entry.all_synonyms()) if entry else (item.raw_text,),
                identifiers=dict(item.identifiers or (entry.identifiers if entry else {})),
                category=category,
                max_results=self._settings.retrieval_max_passages_per_source,
            )
            bundle = await self._orchestrator.retrieve_for_ingredient(db, query)
            bundles_by_canonical[item.canonical_id] = bundle
            for passage in bundle.all_passages:
                all_passages_by_id[passage.citation_id] = passage

        scan.pipeline_state = "retrieved"
        await broker.publish(scan.id, "stage", {"stage": "analysing"})

        # 2. Analyze every identified item individually
        ingredient_outputs: list[IngredientAnalysisOutput] = []
        for item in scan.ingredients:
            bundle = bundles_by_canonical.get(item.canonical_id) if item.canonical_id else None
            out = await analyze_single_ingredient(
                item,
                bundle=bundle,
                category=category,
                llm=self._llm,
                rag_builder=self._rag,
            )
            ingredient_outputs.append(out)

        all_passages = list(all_passages_by_id.values())

        # 3. Analyze complete formulation
        form_out = await analyze_formulation(
            category=category,
            parsed_items=list(scan.ingredients),
            ingredient_outputs=ingredient_outputs,
            all_passages=all_passages,
            llm=self._llm,
            rag_builder=self._rag,
        )

        scan.pipeline_state = "analysed"
        await broker.publish(scan.id, "stage", {"stage": "writing"})

        # 4. Collect all verified references actually retrieved (and mark cited set)
        referenced_ids: set[str] = set(form_out.cited_ids)
        for out in ingredient_outputs:
            referenced_ids.update(out.cited_ids)
        # Keep cited references first; if nothing was cited directly, include retrieved references for transparency
        if referenced_ids:
            ordered_refs = [
                _passage_to_reference(all_passages_by_id[cid])
                for cid in sorted(referenced_ids)
                if cid in all_passages_by_id
            ]
        else:
            ordered_refs = [_passage_to_reference(p) for p in all_passages]

        # 5. Compute input quality metrics
        unreadable_regions = sum(1 for r in scan.regions if r.mean_confidence < 0.75)
        region_coverage = (
            round((len(scan.regions) - unreadable_regions) / len(scan.regions), 2)
            if scan.regions
            else 0.0
        )
        unresolved_count = sum(
            1 for i in scan.ingredients if i.status != "resolved" and i.role != "warning"
        )

        generated_at = datetime.now(timezone.utc)
        report_model = ReportSchema(
            meta=ReportMeta(
                scan_id=scan.id,
                title=scan.title,
                category=category,
                generated_at=generated_at,
                corpus_snapshot_id=self._settings.corpus_snapshot_id,
                prompt_versions={
                    "ingredient": self._settings.analysis_prompt_version,
                    "formulation": self._settings.analysis_prompt_version,
                    "provider": f"{self._llm.provider_name}:{self._llm.model_name}",
                },
                disclaimer_version=self._settings.disclaimer_version,
            ),
            input_quality=ReportInputQuality(
                image_count=len(scan.images),
                region_coverage=region_coverage,
                unreadable_regions=unreadable_regions,
                unresolved_ingredients=unresolved_count,
            ),
            summary=ReportSummary(
                short_answer=form_out.short_answer,
                key_findings=form_out.key_findings,
                overall_concern=form_out.overall_concern,
                rule_trace=form_out.summary_rule_trace,
                top_precautions=form_out.top_precautions,
            ),
            ingredients=[out.report for out in ingredient_outputs],
            formulation=form_out.formulation,
            references=ordered_refs,
            limitations=form_out.limitations,
            safety_notices=form_out.safety_notices,
        )

        # 6. Persist validated report JSON
        payload_dict = report_model.model_dump(by_alias=True, mode="json")
        existing = (await db.execute(select(Report).where(Report.scan_id == scan.id))).scalar_one_or_none()
        if existing is None:
            db.add(
                Report(
                    scan_id=scan.id,
                    corpus_snapshot_id=self._settings.corpus_snapshot_id,
                    disclaimer_version=self._settings.disclaimer_version,
                    prompt_versions=report_model.meta.prompt_versions,
                    overall_concern=form_out.overall_concern,
                    payload=payload_dict,
                )
            )
        else:
            existing.corpus_snapshot_id = self._settings.corpus_snapshot_id
            existing.disclaimer_version = self._settings.disclaimer_version
            existing.prompt_versions = report_model.meta.prompt_versions
            existing.overall_concern = form_out.overall_concern
            existing.payload = payload_dict

        scan.overall_concern = form_out.overall_concern
        scan.status = "complete"
        scan.pipeline_state = "reported"
        await db.commit()

        await broker.publish(scan.id, "done", {"scanId": scan.id, "runId": run_id})
        logger.info(
            "Analysis report generated",
            extra={
                "fields": {
                    "scan_id": scan.id,
                    "run_id": run_id,
                    "provider": self._llm.provider_name,
                    "ingredients": len(ingredient_outputs),
                    "references": len(ordered_refs),
                    "overall_concern": form_out.overall_concern,
                }
            },
        )
        return run_id, report_model

    async def answer_follow_up(
        self,
        *,
        question: str,
        report: ReportSchema,
    ) -> tuple[str, list[str], bool, str | None]:
        """Answer a follow-up question strictly from the report's cited references."""
        refused, reason = is_prohibited_medical_question(question)
        if refused:
            return reason or "Request refused.", [], True, reason

        if not report.references:
            msg = (
                "This report has no retrieved scientific or regulatory references to ground an answer. "
                "Insufficient evidence is available to answer this question."
            )
            return msg, [], True, msg

        if not self._llm.is_configured:
            msg = (
                "No external LLM provider is configured, so ScanExp will not speculate beyond the "
                "retrieved passages shown in the report citations."
            )
            return msg, [], True, msg

        allowed_ids = [r.citation_id for r in report.references]
        context_lines = [
            f"[{r.citation_id}] ({r.source_kind or 'source'}) {r.source}: {r.excerpt}"
            for r in report.references
        ]
        user_prompt = json.dumps(
            {
                "question": question,
                "category": report.meta.category,
                "ALLOWED_CITATIONS": allowed_ids,
                "passages": context_lines,
            },
            ensure_ascii=False,
        )
        try:
            raw = await self._llm.generate_json(
                system_prompt=_FOLLOW_UP_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                temperature=0.0,
            )
        except Exception:
            msg = "The reasoning service is temporarily unavailable. Please try again later."
            return msg, [], True, msg

        if raw.get("refused"):
            r_text = str(raw.get("reason") or raw.get("answer") or "Insufficient evidence in this report's sources.")
            return r_text, [], True, r_text

        allowed_qty = collect_allowed_quantities(*(r.excerpt for r in report.references))
        claims, notes = sanitize_claims(
            [
                {
                    "text": raw.get("answer", ""),
                    "certainty": "established",
                    "citationIds": raw.get("citationIds") or [],
                }
            ],
            id_prefix="fu",
            allowed_citation_ids=allowed_ids,
            allowed_quantities=allowed_qty,
            category=report.meta.category,
            facet_name="followUp",
        )
        if not claims:
            msg = (
                notes[0]
                if notes
                else "The question could not be answered strictly from this report's cited sources."
            )
            return msg, [], True, msg

        return claims[0].text, claims[0].citation_ids, False, None
