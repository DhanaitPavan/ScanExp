"use client";

import { useEffect, useState } from "react";
import { Loader2, Send } from "lucide-react";
import type { Claim } from "@/lib/api/types";
import { askFollowUpQuestion } from "@/lib/api/services";
import { useScanQuestions } from "@/lib/data/hooks";
import { ClaimText } from "@/components/shared/citations";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

type Answer = { question: string; claims: Claim[] };

export function FollowUp({ scanId }: { scanId: string }) {
  const { data: persisted } = useScanQuestions(scanId);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState(false);
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (persisted && persisted.length > 0 && answers.length === 0) {
      setAnswers(
        persisted.map((item, idx) => ({
          question: item.question ?? "",
          claims: [
            {
              id: item.id ?? `fu-saved-${idx}`,
              text: item.refused
                ? (item.reason ?? "This question is outside what the report’s sources can answer.")
                : item.answer,
              certainty: item.citationIds.length ? "established" : "uncertain",
              citationIds: item.citationIds,
            },
          ],
        })),
      );
    }
  }, [persisted, answers.length]);

  async function submit() {
    const q = question.trim();
    if (!q || pending) return;
    setPending(true);
    setError(null);
    try {
      const res = await askFollowUpQuestion(scanId, q);
      const claims: Claim[] = [
        {
          id: `fu-${Date.now()}`,
          text: res.refused
            ? (res.reason ??
              "This question is outside what the report’s sources can answer.")
            : res.answer,
          certainty: res.citationIds.length ? "established" : "uncertain",
          citationIds: res.citationIds,
        },
      ];
      setAnswers((prev) => [...prev, { question: q, claims }]);
      setQuestion("");
    } catch {
      setError("The question could not be answered. Try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Ask about this report</CardTitle>
        <CardDescription>
          Answers use only the sources already cited in this report.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {answers.map((a, i) => (
          <div
            key={i}
            className="flex flex-col gap-2 border-b border-border pb-4"
          >
            <p className="text-sm font-medium">{a.question}</p>
            {a.claims.map((c) => (
              <ClaimText key={c.id} claim={c} />
            ))}
          </div>
        ))}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
          className="flex flex-col gap-2"
        >
          <Label htmlFor="follow-up" className="sr-only">
            Your question
          </Label>
          <Textarea
            id="follow-up"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                if (e.nativeEvent.isComposing || e.keyCode === 229) return;
                e.preventDefault();
                submit();
              }
            }}
            rows={2}
            maxLength={500}
            placeholder="e.g. Is this suitable during pregnancy?"
          />
          {error ? (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          ) : null}
          <Button
            type="submit"
            className="self-end"
            disabled={pending || !question.trim()}
          >
            {pending ? (
              <Loader2 className="animate-spin" data-icon="inline-start" />
            ) : (
              <Send data-icon="inline-start" />
            )}
            Ask
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
