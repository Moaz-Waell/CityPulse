import { Plus, Siren, Trash, Tray } from '@phosphor-icons/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  BRANCH_STYLES,
  type BranchKey,
  CpBranchTag,
  CpButton,
  type CpColumn,
  CpDataTable,
  CpDialog,
  CpDrawer,
  CpEmptyState,
  CpKpiTile,
  CpMapContainer,
  CpPriorityChip,
  CpSkeleton,
  CpStatusBadge,
  EMERGENCY_STATUS_STYLES,
  type EmergencyStatusKey,
  PRIORITY_STYLES,
  type PriorityKey,
  RECEIPT_STATUS_STYLES,
  type ReceiptStatusKey,
  type SortState,
  TICKET_STATUS_STYLES,
  type TicketStatusKey,
  type Theme,
  toast,
} from '@/shared/design-system'

/**
 * Dev-only component gallery (`/_kit`, excluded from production builds by router.tsx).
 * Renders every base component and every status badge in a light and a dark panel.
 * Demo rows use the seed vocabulary only; no fake round numbers.
 */
const ticketStates = Object.keys(TICKET_STATUS_STYLES) as TicketStatusKey[]
const emergencyStates = Object.keys(EMERGENCY_STATUS_STYLES) as EmergencyStatusKey[]
const receiptStates = Object.keys(RECEIPT_STATUS_STYLES) as ReceiptStatusKey[]
const priorities = Object.keys(PRIORITY_STYLES) as PriorityKey[]
const branches = Object.keys(BRANCH_STYLES) as BranchKey[]

interface KitRow {
  id: string
  ticket: string
  status: TicketStatusKey
  distance: string
}

const ROWS: KitRow[] = [
  { id: 'r1', ticket: '7b1c2e94', status: 'SUBMITTED', distance: '63.4 m' },
  { id: 'r2', ticket: '4f9e2c17', status: 'IN_PROGRESS', distance: '18.2 m' },
  { id: 'r3', ticket: '0c5a9d33', status: 'DISPUTED_ESCALATED', distance: '41.7 m' },
]

const COLUMNS: CpColumn<KitRow>[] = [
  { key: 'ticket', header: 'Ticket', cell: (r) => r.ticket, sortable: true, numeric: true },
  { key: 'status', header: 'Status', cell: (r) => <CpStatusBadge kind="ticket" status={r.status} /> },
  { key: 'distance', header: 'Distance', cell: (r) => r.distance, align: 'end', numeric: true },
]

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-h2">{title}</h2>
      {children}
    </section>
  )
}

function KitPanel({ theme }: { theme: Theme }) {
  const { t } = useTranslation()
  const [dialogOpen, setDialogOpen] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [sort, setSort] = useState<SortState | null>({ key: 'ticket', direction: 'asc' })
  const [selected, setSelected] = useState<string | null>('r2')

  return (
    <div
      data-theme={theme}
      data-testid={`kit-${theme}`}
      className="flex min-w-0 flex-1 flex-col gap-8 bg-bg p-6 text-text"
    >
      <h1 className="text-h1">{t(theme === 'dark' ? 'pages.kit.dark' : 'pages.kit.light')}</h1>

      <Section title="CpButton">
        <div className="flex flex-wrap items-center gap-2">
          <CpButton icon={Plus}>Assign crew</CpButton>
          <CpButton variant="secondary">Reassign</CpButton>
          <CpButton variant="ghost">Cancel</CpButton>
          <CpButton variant="danger" icon={Trash}>
            Reject ticket
          </CpButton>
          <CpButton variant="danger" filled>
            Reject
          </CpButton>
          <CpButton variant="emergency" icon={Siren}>
            Acknowledge
          </CpButton>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <CpButton loading icon={Plus}>
            Assign crew
          </CpButton>
          <CpButton size="dense">Dense</CpButton>
          <CpButton size="dense" variant="secondary" loading>
            Dense
          </CpButton>
          <CpButton disabled>Disabled</CpButton>
        </div>
      </Section>

      <Section title="CpStatusBadge · civic (12)">
        <div className="flex flex-wrap gap-2">
          {ticketStates.map((s) => (
            <CpStatusBadge key={s} kind="ticket" status={s} />
          ))}
        </div>
      </Section>
      <Section title="CpStatusBadge · emergency (7)">
        <div className="flex flex-wrap gap-2">
          {emergencyStates.map((s) => (
            <CpStatusBadge key={s} kind="emergency" status={s} />
          ))}
        </div>
      </Section>
      <Section title="CpStatusBadge · receipt (4)">
        <div className="flex flex-wrap gap-2">
          {receiptStates.map((s) => (
            <CpStatusBadge key={s} kind="receipt" status={s} />
          ))}
        </div>
      </Section>

      <Section title="CpPriorityChip · CpBranchTag">
        <div className="flex flex-wrap gap-2">
          {priorities.map((p) => (
            <CpPriorityChip key={p} priority={p} />
          ))}
          {branches.map((b) => (
            <CpBranchTag key={b} branch={b} />
          ))}
        </div>
      </Section>

      <Section title="CpKpiTile">
        <div className="grid grid-cols-3 gap-4">
          <CpKpiTile label="Median response" value="14.2" unit="min" delta={{ text: '−2.1 min', favourable: true }} />
          <CpKpiTile label="Open tickets" value="37" delta={{ text: '+5', favourable: false }} />
          <CpKpiTile label="Repair quality" value="4.3" unit="stars" />
        </div>
      </Section>

      <Section title="CpDataTable · 40 px">
        <CpDataTable
          caption="Tickets"
          columns={COLUMNS}
          rows={ROWS}
          getRowId={(r) => r.id}
          sort={sort}
          onSortChange={setSort}
          selectedId={selected}
          onRowClick={(r) => setSelected(r.id)}
          
        />
      </Section>
      <Section title="CpDataTable · 32 px (compact)">
        <CpDataTable caption="Tickets compact" columns={COLUMNS} rows={ROWS} getRowId={(r) => r.id} density="compact" />
      </Section>

      <Section title="CpEmptyState · CpSkeleton">
        <div className="grid grid-cols-2 gap-4">
          <div className="rounded-md border border-border bg-surface">
            <CpEmptyState
              icon={Tray}
              title="No open disputes"
              help="Disputed repairs waiting for a decision appear here."
              action={<CpButton variant="secondary">Refresh</CpButton>}
            />
          </div>
          <div className="flex flex-col gap-3 rounded-md border border-border bg-surface p-4">
            <CpSkeleton className="h-4 w-full" />
            <CpSkeleton className="h-4 w-full" />
            <CpSkeleton className="h-10 w-full" />
          </div>
        </div>
      </Section>

      <Section title="CpDialog · CpDrawer · CpToast">
        <div className="flex flex-wrap gap-2">
          <CpButton variant="secondary" onClick={() => setDialogOpen(true)}>
            Open dialog
          </CpButton>
          <CpButton variant="secondary" onClick={() => setDrawerOpen(true)}>
            Open drawer
          </CpButton>
          <CpButton
            variant="secondary"
            onClick={() => toast({ tone: 'success', title: 'Crew assigned', description: 'Ticket 7b1c2e94 → Crew 3' })}
          >
            Show toast
          </CpButton>
          <CpButton
            variant="secondary"
            onClick={() => toast({ tone: 'emergency', title: 'New SOS alert', description: 'Ambulance · Nasr City' })}
          >
            Emergency toast
          </CpButton>
        </div>
        <CpDialog
          open={dialogOpen}
          onOpenChange={setDialogOpen}
          title="Reject this ticket?"
          description="The reporter is notified. This cannot be undone."
          footer={
            <>
              <CpButton variant="ghost" onClick={() => setDialogOpen(false)}>
                {t('common.cancel')}
              </CpButton>
              <CpButton variant="danger" filled onClick={() => setDialogOpen(false)}>
                Reject
              </CpButton>
            </>
          }
        />
        <CpDrawer open={drawerOpen} onOpenChange={setDrawerOpen} title="Alert 4f9e2c17">
          <div className="flex flex-col items-start gap-2">
            <CpStatusBadge kind="emergency" status="ACKNOWLEDGED" />
            <CpBranchTag branch="AMBULANCE" />
          </div>
        </CpDrawer>
      </Section>
    </div>
  )
}

export function KitPage() {
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto" data-testid="kit-page">
      <div className="flex">
        <KitPanel theme="light" />
        <KitPanel theme="dark" />
      </div>
      <section className="flex flex-col gap-3 p-6" aria-label="CpMapContainer">
        <h2 className="text-h2">CpMapContainer</h2>
        <div className="h-map-preview overflow-hidden rounded-md border border-border">
          <CpMapContainer />
        </div>
      </section>
    </div>
  )
}
