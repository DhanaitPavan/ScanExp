'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  FileText,
  Loader2,
  Send,
  Sparkles,
  Trash2,
  User as UserIcon,
} from 'lucide-react'
import { toast } from 'sonner'
import { mutate } from 'swr'
import { CATEGORY_META, REGION_LABELS } from '@/lib/constants'
import { useScan, useScanChat } from '@/lib/data/hooks'
import {
  deleteRegion,
  deleteScan,
  getScanImagePreviewUrl,
  sendScanChat,
  updateRegionText,
} from '@/lib/api/services'
import { cn } from '@/lib/utils'
import { CategoryIcon } from '@/components/shared/category-icon'
import { PageHeader } from '@/components/shared/page-header'
import { Button, buttonVariants } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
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
} from '@/components/ui/alert-dialog'

const QUICK_PROMPTS = [
  'Are there any harmful additives or allergens?',
  'Explain the artificial colours or preservatives',
  'Is this suitable for daily use or children?',
  'Summarize key pros and precautions',
]

export function ReportView({
  scanId,
  embedded = false,
  onReset,
}: {
  scanId: string
  embedded?: boolean
  onReset?: () => void
}) {
  const router = useRouter()
  const { data: chat, isLoading, error } = useScanChat(scanId)
  const { data: scan } = useScan(scanId)

  const [prompt, setPrompt] = useState('')
  const [sending, setSending] = useState(false)
  const [showSource, setShowSource] = useState(false)
  const [editingText, setEditingText] = useState(false)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [reanalyzing, setReanalyzing] = useState(false)
  const [animatedMessageId, setAnimatedMessageId] = useState<string | null>(null)
  const initializedRef = useRef(false)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!chat || initializedRef.current) return
    initializedRef.current = true
    const latest = chat.messages[chat.messages.length - 1]
    if (latest) {
      const ageMs = Date.now() - new Date(latest.createdAt).getTime()
      if (!Number.isNaN(ageMs) && ageMs >= 0 && ageMs < 30_000) {
        setAnimatedMessageId(latest.id)
      }
    }
  }, [chat])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [chat?.messages.length, sending])

  if (isLoading) {
    return (
      <div className="flex flex-col gap-6">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (error || !chat) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p className="text-sm text-destructive">
          {error instanceof Error ? error.message : 'This conversation could not be loaded.'}
        </p>
        <Link href="/scan" className={buttonVariants({ variant: 'outline', size: 'sm' })}>
          Start a new scan
        </Link>
      </div>
    )
  }

  async function handleSend(textOverride?: string) {
    const q = (textOverride ?? prompt).trim()
    if (!q || sending) return
    setSending(true)
    if (!textOverride) setPrompt('')
    try {
      const updated = await sendScanChat(scanId, q)
      const latest = updated.messages[updated.messages.length - 1]
      if (latest) setAnimatedMessageId(latest.id)
      await mutate(['scan-chat', scanId], updated, { revalidate: false })
      await mutate((key) => Array.isArray(key) && (key[0] === 'scans' || key[0] === 'scans-page'))
    } catch (err) {
      if (!textOverride) setPrompt(q)
      toast.error(err instanceof Error ? err.message : 'Could not reach the AI model.')
    } finally {
      setSending(false)
    }
  }

  function startEditing() {
    setDrafts(Object.fromEntries((scan?.regions ?? []).map((region) => [region.id, region.text])))
    setEditingText(true)
  }

  // Each text block is saved to its own region, so no block is ever stored twice.
  async function handleSaveAndReanalyze() {
    const regions = (scan?.regions ?? []).filter((region) => region.id in drafts)
    const kept = regions.map((region) => drafts[region.id].trim()).filter(Boolean)
    if (!kept.length || reanalyzing) return
    setReanalyzing(true)
    try {
      for (const region of regions) {
        const text = drafts[region.id].trim()
        if (!text) await deleteRegion(scanId, region.id)
        else if (text !== region.text) await updateRegionText(scanId, region.id, text)
      }
      const updated = await sendScanChat(scanId, `Analyze this corrected label text:\n\n${kept.join('\n\n')}`)
      const latest = updated.messages[updated.messages.length - 1]
      if (latest) setAnimatedMessageId(latest.id)
      await mutate(['scan', scanId])
      await mutate(['scan-chat', scanId], updated, { revalidate: false })
      setEditingText(false)
      toast.success('Updated text analyzed.')
    } catch (err) {
      // Some blocks may already be saved, so reload what the server holds.
      await mutate(['scan', scanId])
      await mutate(['scan-chat', scanId])
      toast.error(err instanceof Error ? err.message : 'Could not re-analyze text.')
    } finally {
      setReanalyzing(false)
    }
  }

  async function handleDelete() {
    try {
      await deleteScan(scanId)
      await mutate(
        (key) => Array.isArray(key) && (key[0] === 'scans' || key[0] === 'scans-page' || key[0] === 'stats'),
        undefined,
        { revalidate: true },
      )
      toast.success('Scan deleted.')
      router.push('/history')
    } catch {
      toast.error('Could not delete this scan.')
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-5 pb-4">
      {embedded ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card px-4 py-3">
          <div className="flex items-center gap-3 min-w-0">
            <CategoryIcon category={chat.category} className="size-9 shrink-0" />
            <div className="min-w-0">
              <h2 className="truncate text-base font-semibold text-foreground">{chat.title}</h2>
              <p className="text-xs text-muted-foreground">
                {CATEGORY_META[chat.category].label} · Saved to your history
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Link href={`/scans/${scanId}/report`} className={buttonVariants({ variant: 'ghost', size: 'sm' })}>
              Open full view
            </Link>
            {onReset ? (
              <Button type="button" variant="outline" size="sm" onClick={onReset}>
                Scan another product
              </Button>
            ) : null}
          </div>
        </div>
      ) : (
        <PageHeader
          eyebrow={
            <Link href="/history" className="inline-flex items-center gap-1 hover:text-foreground">
              <ArrowLeft className="size-3.5" aria-hidden="true" /> History
            </Link>
          }
          title={
            <span className="flex items-center gap-3">
              <CategoryIcon category={chat.category} className="size-9" />
              <span className="truncate">{chat.title}</span>
            </span>
          }
          description={`${CATEGORY_META[chat.category].label} · Direct AI ingredient chat`}
          actions={
            <>
              <Link href="/scan" className={buttonVariants({ variant: 'outline', size: 'sm' })}>
                New chat
              </Link>
              <AlertDialog>
                <AlertDialogTrigger className={buttonVariants({ variant: 'ghost', size: 'icon' })} aria-label="Delete scan">
                  <Trash2 className="size-4" />
                </AlertDialogTrigger>
                <AlertDialogContent>
                  <AlertDialogHeader>
                    <AlertDialogTitle>Delete this scan?</AlertDialogTitle>
                    <AlertDialogDescription>
                      The uploaded images, extracted text, and chat history are permanently removed.
                    </AlertDialogDescription>
                  </AlertDialogHeader>
                  <AlertDialogFooter>
                    <AlertDialogCancel>Cancel</AlertDialogCancel>
                    <AlertDialogAction variant="destructive" onClick={handleDelete}>
                      Delete
                    </AlertDialogAction>
                  </AlertDialogFooter>
                </AlertDialogContent>
              </AlertDialog>
            </>
          }
        />
      )}

      {/* Collapsible Extracted Text & Label Photos */}
      {(chat.extractedText || (scan?.images.length ?? 0) > 0) ? (
        <div className="rounded-xl border border-border bg-card">
          <button
            type="button"
            onClick={() => setShowSource((v) => !v)}
            className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-sm font-medium hover:bg-muted/50"
          >
            <span className="flex items-center gap-2">
              <FileText className="size-4 text-primary" aria-hidden="true" />
              Extracted label text &amp; photos
              {scan?.images.length ? (
                <span className="font-mono text-xs text-muted-foreground">({scan.images.length} photo{scan.images.length === 1 ? '' : 's'})</span>
              ) : null}
            </span>
            {showSource ? <ChevronUp className="size-4 text-muted-foreground" /> : <ChevronDown className="size-4 text-muted-foreground" />}
          </button>

          {showSource ? (
            <div className="flex flex-col gap-4 border-t border-border p-4">
              {scan?.images.length ? (
                <ul className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                  {scan.images.map((img) => (
                    <li key={img.id} className="overflow-hidden rounded-lg border border-border bg-muted">
                      {/* eslint-disable-next-line @next/next/no-img-element -- authenticated private preview endpoint */}
                      <img
                        src={getScanImagePreviewUrl(scanId, img.id)}
                        crossOrigin="use-credentials"
                        alt={`Label photo ${img.pageNo}`}
                        className="aspect-[3/4] size-full object-cover"
                      />
                    </li>
                  ))}
                </ul>
              ) : null}

              {editingText ? (
                <div className="flex flex-col gap-3">
                  {scan?.regions.filter((region) => region.id in drafts).map((region) => (
                    <label key={region.id} className="flex flex-col gap-1">
                      <span className="text-xs font-medium text-muted-foreground">
                        {REGION_LABELS[region.regionType]}
                      </span>
                      <Textarea
                        value={drafts[region.id]}
                        onChange={(e) => setDrafts((current) => ({ ...current, [region.id]: e.target.value }))}
                        rows={3}
                        className="font-mono text-sm"
                      />
                    </label>
                  ))}
                  <p className="text-xs text-muted-foreground">Clear a box to remove that block.</p>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      onClick={handleSaveAndReanalyze}
                      disabled={reanalyzing || !Object.values(drafts).some((text) => text.trim())}
                    >
                      {reanalyzing ? <Loader2 className="animate-spin" data-icon="inline-start" /> : null}
                      Save &amp; re-analyze
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditingText(false)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="flex flex-col gap-2">
                  <p className="rounded-lg bg-muted p-3 font-mono text-xs leading-relaxed break-words text-foreground">
                    {chat.extractedText || 'No extracted text.'}
                  </p>
                  {scan?.regions.length ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="self-start"
                      onClick={startEditing}
                    >
                      Edit text &amp; re-analyze
                    </Button>
                  ) : null}
                </div>
              )}
            </div>
          ) : null}
        </div>
      ) : null}

      {/* ChatGPT / Gemini Conversation Thread */}
      <div className="flex flex-col gap-5">
        {chat.messages.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border p-8 text-center">
            <Sparkles className="size-6 text-primary" aria-hidden="true" />
            <p className="text-sm font-medium">Ready to analyze</p>
            <p className="max-w-md text-xs text-muted-foreground">
              Ask any question below or click Analyze to send the extracted text to the AI model.
            </p>
            {chat.extractedText ? (
              <Button onClick={() => handleSend(`Analyze these extracted label ingredients:\n\n${chat.extractedText}`)} disabled={sending}>
                {sending ? <Loader2 className="animate-spin" data-icon="inline-start" /> : <Sparkles data-icon="inline-start" />}
                Analyze now
              </Button>
            ) : null}
          </div>
        ) : (
          chat.messages.map((msg) => (
            <div key={msg.id} className="animate-fade-up flex flex-col gap-4">
              {/* User message bubble */}
              <div className="flex justify-end gap-3">
                <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-primary px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap text-primary-foreground shadow-sm shadow-primary/15 transition-shadow hover:shadow-md hover:shadow-primary/20">
                  {msg.question}
                </div>
                <span
                  aria-hidden="true"
                  className="flex size-8 shrink-0 items-center justify-center rounded-full border border-border bg-muted text-muted-foreground"
                >
                  <UserIcon className="size-4" />
                </span>
              </div>

              {/* Assistant response */}
              <div className="flex items-start gap-3">
                <span
                  aria-hidden="true"
                  className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-primary ring-1 ring-primary/20"
                >
                  <Sparkles className="size-4" />
                </span>
                <div className="group relative min-w-0 flex-1 rounded-2xl rounded-tl-sm border border-border bg-card/95 px-4 py-3.5 shadow-sm transition-shadow duration-200 hover:shadow-md">
                  {animatedMessageId === msg.id ? (
                    <StreamingMarkdownResponse
                      text={msg.answer}
                      onComplete={() => setAnimatedMessageId((cur) => (cur === msg.id ? null : cur))}
                    />
                  ) : (
                    <MarkdownResponse text={msg.answer} />
                  )}
                  <div className="mt-2 flex items-center justify-end">
                    <CopyButton text={msg.answer} />
                  </div>
                </div>
              </div>
            </div>
          ))
        )}

        {sending ? (
          <div className="animate-fade-up flex items-start gap-3">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-primary ring-1 ring-primary/25">
              <Sparkles className="size-4 animate-pulse" aria-hidden="true" />
            </span>
            <div className="flex items-center gap-2 rounded-2xl rounded-tl-sm border border-primary/25 bg-primary/5 px-4 py-3 text-sm text-muted-foreground">
              <span>Thinking</span>
              <span className="inline-flex gap-1" aria-hidden="true">
                <span className="size-1.5 animate-bounce rounded-full bg-primary [animation-delay:-0.3s]" />
                <span className="size-1.5 animate-bounce rounded-full bg-primary [animation-delay:-0.15s]" />
                <span className="size-1.5 animate-bounce rounded-full bg-primary" />
              </span>
            </div>
          </div>
        ) : null}
        <div ref={endRef} />
      </div>

      {/* Quick follow-up suggestions */}
      <div className="flex flex-wrap gap-2">
        {QUICK_PROMPTS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={sending}
            onClick={() => handleSend(q)}
            className="rounded-full border border-border bg-card px-3.5 py-1.5 text-xs text-muted-foreground shadow-2xs transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/50 hover:bg-accent/60 hover:text-foreground hover:shadow-xs active:scale-[0.98] disabled:opacity-50"
          >
            {q}
          </button>
        ))}
      </div>

      {/* Sticky ChatGPT / Gemini Composer */}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void handleSend()
        }}
        className="sticky bottom-3 z-10 flex items-end gap-2 rounded-2xl border border-border/90 bg-background/85 p-2 shadow-lg shadow-black/5 backdrop-blur-md transition-all focus-within:border-primary/50 focus-within:shadow-primary/10"
      >
        <Textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              if (e.nativeEvent.isComposing || e.keyCode === 229) return
              e.preventDefault()
              void handleSend()
            }
          }}
          rows={1}
          maxLength={4000}
          placeholder="Ask anything about these ingredients..."
          className="min-h-10 max-h-36 flex-1 resize-none border-0 bg-transparent px-2 py-2 text-sm shadow-none focus-visible:ring-0"
        />
        <Button type="submit" size="icon" disabled={sending || !prompt.trim()} aria-label="Send message" className="size-10 shrink-0 rounded-xl">
          {sending ? <Loader2 className="size-4 animate-spin" /> : <Send className="size-4" />}
        </Button>
      </form>
      <p className="text-center text-xs text-muted-foreground">
        Informational only, not medical advice. Verify critical details with a clinician or pharmacist.
      </p>
    </div>
  )
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  return (
    <button
      type="button"
      onClick={copy}
      className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs text-muted-foreground hover:bg-muted hover:text-foreground"
    >
      {copied ? <Check className="size-3.5 text-primary" /> : <Copy className="size-3.5" />}
      {copied ? 'Copied' : 'Copy'}
    </button>
  )
}

/** ChatGPT-style progressive typewriter renderer for newly generated AI responses. */
function StreamingMarkdownResponse({ text, onComplete }: { text: string; onComplete?: () => void }) {
  const [visibleCount, setVisibleCount] = useState(0)
  const onCompleteRef = useRef(onComplete)
  const completedRef = useRef(false)

  useEffect(() => {
    onCompleteRef.current = onComplete
  }, [onComplete])

  useEffect(() => {
    completedRef.current = false
    setVisibleCount(0)
    if (!text) return
    const step = text.length > 2200 ? 6 : text.length > 1000 ? 4 : 3
    const timer = window.setInterval(() => {
      setVisibleCount((prev) => {
        const next = Math.min(text.length, prev + step)
        if (next >= text.length) {
          window.clearInterval(timer)
        }
        return next
      })
    }, 28)
    return () => window.clearInterval(timer)
  }, [text])

  useEffect(() => {
    if (visibleCount >= text.length && !completedRef.current) {
      completedRef.current = true
      onCompleteRef.current?.()
    }
  }, [visibleCount, text.length])

  const shown = text.slice(0, visibleCount)
  const done = visibleCount >= text.length

  return (
    <div>
      <MarkdownResponse text={shown} />
      {!done ? <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-xs bg-primary align-middle" aria-hidden="true" /> : null}
    </div>
  )
}

/** Lightweight safe Markdown renderer for headings, tables, links, bold, inline code, and lists. */
function MarkdownResponse({ text }: { text: string }) {
  const lines = text.split('\n')
  const blocks: Array<{ type: 'table'; rows: string[][] } | { type: 'line'; line: string }> = []
  let i = 0
  while (i < lines.length) {
    const cur = lines[i].trim()
    if (
      cur.startsWith('|') &&
      cur.endsWith('|') &&
      i + 1 < lines.length &&
      /^\|[\s:|-]+\|$/.test(lines[i + 1].trim())
    ) {
      const parseRow = (r: string) =>
        r
          .slice(1, -1)
          .split('|')
          .map((c) => c.trim())
      const tableRows: string[][] = [parseRow(cur)]
      i += 2
      while (i < lines.length && lines[i].trim().startsWith('|') && lines[i].trim().endsWith('|')) {
        tableRows.push(parseRow(lines[i].trim()))
        i += 1
      }
      blocks.push({ type: 'table', rows: tableRows })
      continue
    }
    blocks.push({ type: 'line', line: lines[i] })
    i += 1
  }

  return (
    <div className="flex flex-col gap-2 text-sm leading-relaxed text-foreground">
      {blocks.map((block, idx) => {
        if (block.type === 'table') {
          const [head, ...body] = block.rows
          return (
            <div key={idx} className="my-2 overflow-x-auto rounded-lg border border-border">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-muted/60">
                  <tr>
                    {head.map((cell, cIdx) => (
                      <th key={cIdx} className="border-b border-border px-3 py-2 font-semibold text-foreground">
                        <InlineFormat text={cell} />
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {body.map((row, rIdx) => (
                    <tr key={rIdx} className="border-b border-border/60 last:border-b-0">
                      {row.map((cell, cIdx) => (
                        <td key={cIdx} className="px-3 py-2 align-top text-foreground/90">
                          <InlineFormat text={cell} />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        }

        const trimmed = block.line.trim()
        if (!trimmed) return <div key={idx} className="h-1" />
        if (trimmed.startsWith('### ')) {
          return (
            <h4 key={idx} className="mt-2 text-sm font-semibold text-foreground">
              <InlineFormat text={trimmed.slice(4)} />
            </h4>
          )
        }
        if (trimmed.startsWith('## ') || trimmed.startsWith('# ')) {
          const content = trimmed.replace(/^#+\s+/, '')
          return (
            <h3 key={idx} className="mt-2 text-base font-semibold text-foreground">
              <InlineFormat text={content} />
            </h3>
          )
        }
        if (/^[-*•]\s+/.test(trimmed)) {
          return (
            <div key={idx} className="flex gap-2 pl-2">
              <span className="mt-2 size-1.5 shrink-0 rounded-full bg-primary" aria-hidden="true" />
              <span className="flex-1">
                <InlineFormat text={trimmed.replace(/^[-*•]\s+/, '')} />
              </span>
            </div>
          )
        }
        if (/^\d+\.\s+/.test(trimmed)) {
          const [, num, rest] = trimmed.match(/^(\d+\.)\s+(.*)$/) ?? []
          return (
            <div key={idx} className="flex gap-2 pl-2">
              <span className="font-mono text-xs font-semibold text-primary">{num}</span>
              <span className="flex-1">
                <InlineFormat text={rest ?? trimmed} />
              </span>
            </div>
          )
        }
        return (
          <p key={idx} className={cn('text-pretty')}>
            <InlineFormat text={trimmed} />
          </p>
        )
      })}
    </div>
  )
}

function InlineFormat({ text }: { text: string }) {
  const parts = text.split(/(<br\s*\/?>|\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^)]+\))/gi)
  return (
    <>
      {parts.map((part, i) => {
        if (/^<br\s*\/?>$/i.test(part)) {
          return <br key={i} />
        }
        if (part.startsWith('**') && part.endsWith('**')) {
          return (
            <strong key={i} className="font-semibold text-foreground">
              {part.slice(2, -2)}
            </strong>
          )
        }
        if (part.startsWith('`') && part.endsWith('`')) {
          return (
            <code key={i} className="rounded bg-muted px-1 py-0.5 font-mono text-xs">
              {part.slice(1, -1)}
            </code>
          )
        }
        const linkMatch = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/)
        if (linkMatch) {
          return (
            <a
              key={i}
              href={linkMatch[2]}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-primary underline underline-offset-2 hover:opacity-80"
            >
              {linkMatch[1]}
            </a>
          )
        }
        return <span key={i}>{part}</span>
      })}
    </>
  )
}
