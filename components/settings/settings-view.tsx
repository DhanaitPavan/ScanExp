'use client'

import { useState } from 'react'
import { Download, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { deleteAccount, exportMyData, updateProfile } from '@/lib/api/services'
import { useProfile } from '@/lib/data/hooks'
import { PageHeader } from '@/components/shared/page-header'
import { Button, buttonVariants } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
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

const retentionItems = [
  { value: '1', label: '24 hours' },
  { value: '7', label: '7 days' },
  { value: '30', label: '30 days' },
  { value: '90', label: '90 days' },
]

export function SettingsView() {
  const { data: profile, isLoading } = useProfile()
  if (isLoading || !profile) return <Skeleton className="h-96 w-full" />
  return <SettingsForm key={profile.email ?? profile.displayName} initial={profile} />
}

function SettingsForm({ initial }: { initial: NonNullable<ReturnType<typeof useProfile>['data']> }) {
  const [displayName, setDisplayName] = useState(initial.displayName)
  const [retention, setRetention] = useState(String(initial.retentionDays))
  const [saving, setSaving] = useState(false)

  async function save(e: React.FormEvent) {
    e.preventDefault()
    setSaving(true)
    try {
      await updateProfile({ displayName, retentionDays: Number(retention) })
      toast.success('Settings saved.')
    } catch {
      toast.error('Could not save settings.')
    } finally {
      setSaving(false)
    }
  }

  async function handleExport() {
    try {
      const blob = await exportMyData()
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = 'scanexp-data-export.json'
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      URL.revokeObjectURL(url)
      toast.success('Data export downloaded.')
    } catch {
      toast.error('Could not export your data.')
    }
  }

  async function handleDelete() {
    try {
      await deleteAccount()
      toast.success('Account deleted.')
      window.location.href = '/'
    } catch {
      toast.error('Could not delete your account.')
    }
  }

  return (
    <>
      <PageHeader title="Settings" description="Your profile, privacy and data." />

      <form onSubmit={save} className="flex max-w-2xl flex-col gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Profile</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="flex flex-col gap-2">
              <Label htmlFor="display-name">Display name</Label>
              <Input id="display-name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="email">Email</Label>
              <Input id="email" value={initial.email ?? 'Anonymous guest session'} disabled />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Privacy</CardTitle>
            <CardDescription>
              Label images can include personal details such as prescription stickers. They are deleted after this
              period; reports are kept until you delete them.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            <Label htmlFor="retention">Keep label images for</Label>
            <Select items={retentionItems} value={retention} onValueChange={(v) => v && setRetention(v as string)}>
              <SelectTrigger id="retention" className="w-full sm:w-60">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {retentionItems.map((i) => (
                  <SelectItem key={i.value} value={i.value}>
                    {i.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </CardContent>
        </Card>

        <div>
          <Button type="submit" disabled={saving}>
            {saving ? <Loader2 className="animate-spin" data-icon="inline-start" /> : null}
            Save changes
          </Button>
        </div>
      </form>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>Your data</CardTitle>
          <CardDescription>Download everything ScanExp stores about you, or delete your account.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Button variant="outline" onClick={handleExport}>
            <Download data-icon="inline-start" /> Export my data
          </Button>
          <AlertDialog>
            <AlertDialogTrigger className={buttonVariants({ variant: 'destructive' })}>Delete account</AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Delete your account?</AlertDialogTitle>
                <AlertDialogDescription>
                  All scans, images and reports are permanently removed. This cannot be undone.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction variant="destructive" onClick={handleDelete}>
                  Delete account
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </CardContent>
      </Card>
    </>
  )
}
