"use client";

import { useState } from "react";
import type { RegionType, ScanDetail } from "@/lib/api/types";
import { cn } from "@/lib/utils";
import { EmptyNote, SubHeading } from "@/components/report/report-section";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";

const REGION_LABEL: Record<RegionType, string> = {
  ingredients: "Ingredient list",
  actives: "Active ingredients",
  supplement_facts: "Supplement facts",
  nutrition_facts: "Nutrition facts",
  warnings: "Warnings",
  directions: "Directions",
  claims: "Marketing claims",
  noise: "Other text",
};

const LOW_CONFIDENCE = 0.8;

export function ExtractedContent({
  scan,
  isLoading,
}: {
  scan: ScanDetail | undefined;
  isLoading: boolean;
}) {
  const [highlight, setHighlight] = useState(true);

  if (isLoading) return <Skeleton className="h-40 w-full" />;
  if (!scan || scan.regions.length === 0)
    return (
      <EmptyNote>
        The extracted label text is not available for this scan.
      </EmptyNote>
    );

  const imagePage = new Map(scan.images.map((img) => [img.id, img]));
  const lowWords = scan.regions
    .flatMap((r) => r.words)
    .filter((w) => w.confidence < LOW_CONFIDENCE).length;

  return (
    <>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm leading-relaxed text-muted-foreground">
          Text exactly as read from {scan.images.length}{" "}
          {scan.images.length === 1 ? "image" : "images"}.{" "}
          {lowWords > 0
            ? `${lowWords} low-confidence ${lowWords === 1 ? "word is" : "words are"} underlined.`
            : null}
        </p>
        <div className="flex items-center gap-2">
          <Switch
            id="highlight-confidence"
            checked={highlight}
            onCheckedChange={setHighlight}
          />
          <Label htmlFor="highlight-confidence" className="text-sm font-normal">
            Show OCR confidence
          </Label>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {scan.regions.map((region) => {
          const image = imagePage.get(region.imageId);
          return (
            <article
              key={region.id}
              className={cn(
                "flex flex-col gap-3 rounded-lg border border-border bg-background p-4",
                region.regionType === "ingredients" && "md:col-span-2",
              )}
            >
              <header className="flex flex-wrap items-center justify-between gap-2">
                <SubHeading>{REGION_LABEL[region.regionType]}</SubHeading>
                <span className="flex items-center gap-2 font-mono text-xs text-muted-foreground tabular-nums">
                  {image ? <span>Image {image.pageNo}</span> : null}
                  {image?.qualityFlags.length ? (
                    <span className="rounded bg-warning/15 px-1.5 text-warning-foreground">
                      {image.qualityFlags.join(", ")}
                    </span>
                  ) : null}
                  <span>
                    {Math.round(region.meanConfidence * 100)}% confidence
                  </span>
                </span>
              </header>
              <p className="font-mono text-sm leading-relaxed break-words text-foreground">
                {region.words.map((w, i) => {
                  const low = highlight && w.confidence < LOW_CONFIDENCE;
                  return (
                    <span key={`${w.text}-${i}`}>
                      <span
                        className={cn(
                          low &&
                            "underline decoration-warning decoration-2 underline-offset-4",
                        )}
                        title={
                          low
                            ? `Read with ${Math.round(w.confidence * 100)}% confidence`
                            : undefined
                        }
                      >
                        {w.text}
                      </span>
                      {low && w.suggestion ? (
                        <span className="text-xs text-muted-foreground">
                          {" "}
                          [{w.suggestion.replace(/[.,]$/, "")}?]
                        </span>
                      ) : null}{" "}
                    </span>
                  );
                })}
              </p>
            </article>
          );
        })}
      </div>
    </>
  );
}
