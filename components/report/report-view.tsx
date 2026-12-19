"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowLeftRight,
  BookOpen,
  CircleAlert,
  Download,
  FlaskConical,
  Gauge,
  Info,
  Leaf,
  ListTree,
  ScanText,
  Scale,
  Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { mutate } from "swr";
import { CATEGORY_META } from "@/lib/constants";
import { isSampleMode, useReport, useScan } from "@/lib/data/hooks";
import { deleteScan, getReportPdf } from "@/lib/api/services";
import { CitationProvider } from "@/components/shared/citations";
import { PageHeader } from "@/components/shared/page-header";
import { FollowUp } from "@/components/report/follow-up";
import { IngredientList } from "@/components/report/ingredient-list";
import { ReportOverview } from "@/components/report/report-overview";
import {
  ExpandToggle,
  ReportNav,
  ReportToc,
  type NavItem,
} from "@/components/report/report-nav";
import {
  ReportExpansionProvider,
  ReportSection,
  SectionCount,
} from "@/components/report/report-section";
import { gapSummary } from "@/components/report/report-utils";
import { ExtractedContent } from "@/components/report/extracted-content";
import { FormulationAnalysis } from "@/components/report/formulation-analysis";
import { BenefitsConcerns } from "@/components/report/benefits-concerns";
import { ExposureTable } from "@/components/report/exposure-table";
import { Interactions } from "@/components/report/interactions";
import { SourcesAlternatives } from "@/components/report/sources-alternatives";
import { EvidenceSources } from "@/components/report/evidence-sources";
import { EvidenceGaps } from "@/components/report/evidence-gaps";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";

const dateFmt = new Intl.DateTimeFormat("en", {
  dateStyle: "medium",
  timeStyle: "short",
});

export function ReportView({ scanId }: { scanId: string }) {
  const router = useRouter();
  const { data: report, isLoading, error } = useReport(scanId);
  const { data: scan, isLoading: scanLoading } = useScan(scanId);

  if (isLoading) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-48 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }
  if (error || !report)
    return (
      <p className="text-sm text-destructive">
        This report could not be loaded.
      </p>
    );

  const { meta } = report;
  const gaps = gapSummary(report);
  const gapCount = gaps.unresolved + gaps.insufficient;
  const navItems: NavItem[] = [
    { id: "extracted", label: "Extracted content" },
    {
      id: "ingredients",
      label: "Ingredient analysis",
      count: report.ingredients.length,
    },
    { id: "formulation", label: "Formulation analysis" },
    { id: "benefits-concerns", label: "Benefits & concerns" },
    { id: "exposure", label: "Quantity & exposure" },
    { id: "interactions", label: "Interactions" },
    { id: "sources", label: "Sources & alternatives" },
    {
      id: "evidence",
      label: "Evidence & citations",
      count: report.references.length,
    },
    { id: "gaps", label: "Unknowns", count: gapCount, warn: true },
  ];
  const sectionIds = navItems.map((n) => n.id);
  const number = (id: string) => sectionIds.indexOf(id) + 1;

  async function handlePdf() {
    if (isSampleMode) {
      toast.info("PDF export is available once the backend is connected.");
      return;
    }
    try {
      const blob = (await getReportPdf(scanId)) as Blob;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `scanexp-${scanId}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error("Could not download the PDF.");
    }
  }

  async function handleDelete() {
    try {
      if (!isSampleMode) await deleteScan(scanId);
      await mutate(
        ["scans"],
        (prev: { id: string }[] | undefined) =>
          prev?.filter((s) => s.id !== scanId),
        {
          revalidate: false,
        },
      );
      toast.success("Scan and images deleted.");
      router.push("/history");
    } catch {
      toast.error("Could not delete this scan.");
    }
  }

  return (
    <CitationProvider references={report.references}>
      <PageHeader
        eyebrow={
          <Link
            href="/history"
            className="inline-flex items-center gap-1 hover:text-foreground"
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" /> History
          </Link>
        }
        title={meta.title}
        description={
  <span className="flex flex-col gap-1">
  <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
  <span>{CATEGORY_META[meta.category].label}</span>
  <span aria-hidden="true">·</span>
  <span>Generated {dateFmt.format(new Date(meta.generatedAt))}</span>
  </span>
  <span className="font-mono text-xs">
  Corpus {meta.corpusSnapshotId}
  </span>
  </span>
        }
        actions={
          <>
            <Button variant="outline" onClick={handlePdf}>
              <Download data-icon="inline-start" /> PDF
            </Button>
            <AlertDialog>
              <AlertDialogTrigger
                className={buttonVariants({ variant: "ghost" })}
                aria-label="Delete scan"
              >
                <Trash2 />
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Delete this scan?</AlertDialogTitle>
                  <AlertDialogDescription>
                    The report, label images and extracted text are permanently
                    removed.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Cancel</AlertDialogCancel>
                  <AlertDialogAction
                    variant="destructive"
                    onClick={handleDelete}
                  >
                    Delete
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          </>
        }
      />

      {report.safetyNotices.length > 0 ? (
        <div
          role="note"
          className="flex flex-col gap-1 rounded-xl border border-destructive/30 bg-destructive/5 p-4"
        >
          {report.safetyNotices.map((n) => (
            <p key={n} className="text-sm leading-relaxed text-foreground">
              {n}
            </p>
          ))}
        </div>
      ) : null}

      <ReportOverview report={report} />

      <ReportExpansionProvider
        sectionIds={sectionIds}
        defaultOpenIds={sectionIds.filter(
          (id) => id !== "extracted" && id !== "sources",
        )}
      >
        <div className="grid gap-8 xl:grid-cols-[13rem_minmax(0,1fr)]">
          <aside>
            <ReportToc items={navItems} />
          </aside>
          <div className="flex min-w-0 flex-col gap-4">
            <ReportNav items={navItems} />
            <div className="flex items-center justify-between gap-3 xl:hidden print:hidden">
              <p className="text-sm text-muted-foreground">
                {navItems.length} sections
              </p>
              <ExpandToggle />
            </div>

            <ReportSection
              id="extracted"
              number={number("extracted")}
              icon={ScanText}
              title="Extracted label content"
              description="Every region of text read from your photos, before interpretation."
              defaultOpen={false}
            >
              <ExtractedContent scan={scan} isLoading={scanLoading} />
            </ReportSection>

            <ReportSection
              id="ingredients"
              number={number("ingredients")}
              icon={ListTree}
              title="Ingredient analysis"
              description="Each ingredient in label order. Expand one to see all evidence topics, identifiers and the reasoning behind its level."
              meta={<SectionCount>{report.ingredients.length}</SectionCount>}
            >
              <IngredientList
                ingredients={report.ingredients}
                parsed={scan?.ingredients}
              />
            </ReportSection>

            <ReportSection
              id="formulation"
              number={number("formulation")}
              icon={FlaskConical}
              title="Formulation analysis"
              description="How the ingredients work together, checked against rules for this product category."
            >
              <FormulationAnalysis report={report} />
            </ReportSection>

            <ReportSection
              id="benefits-concerns"
              number={number("benefits-concerns")}
              icon={Scale}
              title="Benefits and potential health concerns"
              description="Side effects, toxicity and precautions alongside reported benefits — each one cited."
            >
              <BenefitsConcerns ingredients={report.ingredients} />
            </ReportSection>

            <ReportSection
              id="exposure"
              number={number("exposure")}
              icon={Gauge}
              title="Quantity and exposure"
              description="Amounts printed on the label and how this product type is used."
            >
              <ExposureTable
                ingredients={report.ingredients}
                parsed={scan?.ingredients}
                category={meta.category}
              />
            </ReportSection>

            <ReportSection
              id="interactions"
              number={number("interactions")}
              icon={ArrowLeftRight}
              title="Ingredient interactions"
              description="Interactions within the formula and with medicines or other products."
            >
              <Interactions report={report} />
            </ReportSection>

            <ReportSection
              id="sources"
              number={number("sources")}
              icon={Leaf}
              title="Natural sources and alternatives"
              description="Where ingredients occur naturally and alternatives that sources discuss."
              defaultOpen={false}
            >
              <SourcesAlternatives ingredients={report.ingredients} />
            </ReportSection>

            <ReportSection
              id="evidence"
              number={number("evidence")}
              icon={BookOpen}
              title="Evidence quality and citations"
              description="Every source used in this report and the strength of evidence it provides."
              meta={<SectionCount>{report.references.length}</SectionCount>}
            >
              <EvidenceSources report={report} />
            </ReportSection>

            <ReportSection
              id="gaps"
              number={number("gaps")}
              icon={CircleAlert}
              title="Unknowns and insufficient evidence"
              description="What this report cannot tell you. Missing evidence is not evidence of safety."
              meta={
                gapCount > 0 ? (
                  <SectionCount>{gapCount}</SectionCount>
                ) : undefined
              }
            >
              <EvidenceGaps report={report} />
              <p className="flex items-start gap-2 border-t border-border pt-4 text-xs leading-relaxed text-muted-foreground">
                <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
                {CATEGORY_META[meta.category].disclaimer} Corpus snapshot{" "}
                {meta.corpusSnapshotId} · disclaimer {meta.disclaimerVersion}.
              </p>
            </ReportSection>
            <FollowUp scanId={scanId} />
          </div>
        </div>
      </ReportExpansionProvider>
    </CitationProvider>
  );
}
