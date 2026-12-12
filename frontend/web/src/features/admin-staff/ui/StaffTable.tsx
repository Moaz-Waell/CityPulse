import { Briefcase, Headset, type Icon, Plus, UserList, Wrench } from '@phosphor-icons/react'
import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { isProblemError } from '@/shared/api/problem'
import { useSession } from '@/shared/auth/session'
import { type CpColumn, CpButton, CpDataTable, CpEmptyState, CpErrorState, CpSkeleton, cn, toast } from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import { STAFF_ROLES, type StaffMember, type StaffRole } from '../api/staffApi'
import { useStaffList, useStaffMutations, useStaffReload } from '../api/queries'
import { canRetry, describeStaffProblem } from '../model/problems'
import { ActiveSwitch } from './ActiveSwitch'
import { ConfirmDialog } from './ConfirmDialog'
import { INPUT_CLASS } from './FormBits'
import { messageText } from './messages'
import { StaffDialog } from './StaffDialog'
import { useStaffProblem } from './useStaffProblem'

const ROLE_ICON: Record<StaffRole, Icon> = {
  WORKER: Wrench,
  DISPATCHER: Headset,
  MANAGER: Briefcase,
}

/** Role badge: icon + label, never colour only (DESIGN_SYSTEM §1.3). */
function RoleBadge({ role }: { role: StaffRole }) {
  const { t } = useTranslation()
  const IconCmp = ROLE_ICON[role]
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-xs bg-surface-sunken px-2 py-0.5 text-label text-text">
      <IconCmp size={14} weight="fill" aria-hidden />
      {t(`admin.staff.roles.${role}`)}
    </span>
  )
}

function RoleChips({ value, onChange }: { value: StaffRole | null; onChange: (role: StaffRole | null) => void }) {
  const { t } = useTranslation()
  const chips: { role: StaffRole | null; label: string }[] = [
    { role: null, label: t('admin.staff.filters.all') },
    ...STAFF_ROLES.map((r) => ({
      role: r,
      label: t(`admin.staff.roles.${r}`),
    })),
  ]
  return (
    <div role="group" aria-label={t('admin.staff.filters.label')} className="flex flex-wrap gap-2">
      {chips.map((c) => {
        const pressed = c.role === value
        return (
          <button
            key={c.role ?? 'ALL'}
            type="button"
            aria-pressed={pressed}
            onClick={() => onChange(c.role)}
            className={cn(
              'h-8 rounded-full border px-3 text-label transition-colors duration-fast focus-visible:focus-ring',
              pressed
                ? 'border-primary bg-primary-subtle text-primary'
                : 'border-border-strong bg-surface text-text hover:bg-surface-sunken',
            )}
          >
            {c.label}
          </button>
        )
      })}
    </div>
  )
}

/**
 * R3: staff accounts (name, phone, role, Active, created), role filter chips, cursor "Load more",
 * create dialog, role change and activate / deactivate. Your own row is read-only (the server
 * answers 422 for a manager changing their own role or deactivating themselves).
 */
export function StaffTable() {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'ar' ? 'ar-EG' : 'en-GB'
  const selfId = useSession((s) => s.user?.id ?? null)
  const [role, setRole] = useState<StaffRole | null>(null)
  const [creating, setCreating] = useState(false)
  const [confirming, setConfirming] = useState<StaffMember | null>(null)
  const [pendingId, setPendingId] = useState<string | null>(null)
  const staff = useStaffList(role)
  const reload = useStaffReload()
  const { update } = useStaffMutations()
  const closeConfirm = useCallback(() => setConfirming(null), [])
  const confirmProblem = useStaffProblem([], closeConfirm, reload)

  const rows = useMemo(() => staff.data?.pages.flatMap((p) => p.items) ?? [], [staff.data])

  /** Role change and reactivation: no dialog, so a problem becomes a toast (never with a phone). */
  const patch = useCallback(
    (s: StaffMember, body: { role?: StaffRole; is_active?: boolean }, success: string) => {
      setPendingId(s.id)
      update.mutate(
        { id: s.id, body },
        {
          onSuccess: () => {
            confirmProblem.onSuccess()
            setConfirming(null)
            toast({ tone: 'success', title: success })
          },
          onError: (error) => {
            if (body.is_active === false) return confirmProblem.onError(error)
            const meaning = describeStaffProblem(error, [])
            if (meaning.reload) void reload()
            toast({
              tone: 'warning',
              title: meaning.notice ? messageText(t, meaning.notice) : t('admin.common.errors.generic'),
            })
          },
          onSettled: () => setPendingId(null),
        },
      )
    },
    [confirmProblem, reload, t, update],
  )

  const columns = useMemo<CpColumn<StaffMember>[]>(
    () => [
      {
        key: 'name',
        header: t('admin.staff.fullName'),
        cell: (s) => (
          <span>
            {s.full_name}
            {s.id === selfId ? <span className="ms-1 text-text-muted">{t('admin.staff.you')}</span> : null}
          </span>
        ),
      },
      {
        key: 'phone',
        header: t('admin.staff.phone'),
        cell: (s) => (
          <span dir="ltr" className="tnum font-mono text-mono">
            {s.phone_number}
          </span>
        ),
      },
      {
        key: 'role',
        header: t('admin.staff.role'),
        cell: (s) => <RoleBadge role={s.role} />,
      },
      {
        key: 'active',
        header: t('admin.common.active'),
        cell: (s) => (
          <ActiveSwitch
            checked={s.is_active}
            label={t('admin.common.activeSwitch', { name: s.full_name })}
            disabled={s.id === selfId || pendingId === s.id}
            onToggle={() => {
              if (s.is_active) {
                confirmProblem.clear()
                setConfirming(s)
              } else patch(s, { is_active: true }, t('admin.common.activated', { name: s.full_name }))
            }}
          />
        ),
      },
      {
        key: 'created',
        header: t('admin.common.created'),
        cell: (s) => <span className="tnum">{formatDateTime(s.created_at, locale)}</span>,
      },
      {
        key: 'actions',
        header: t('admin.common.actions'),
        align: 'end',
        cell: (s) => (
          <select
            aria-label={t('admin.staff.roleSelect', { name: s.full_name })}
            className={cn(INPUT_CLASS, 'h-8 w-auto')}
            value={s.role}
            disabled={s.id === selfId || pendingId === s.id}
            onChange={(e) => {
              const next = e.target.value as StaffRole
              patch(
                s,
                { role: next },
                t('admin.staff.roleChanged', {
                  name: s.full_name,
                  role: t(`admin.staff.roles.${next}`),
                }),
              )
            }}
          >
            {STAFF_ROLES.map((r) => (
              <option key={r} value={r}>
                {t(`admin.staff.roles.${r}`)}
              </option>
            ))}
          </select>
        ),
      },
    ],
    [confirmProblem, locale, patch, pendingId, selfId, t],
  )

  return (
    <section className="flex flex-col gap-4" aria-labelledby="admin-staff-title">
      <div className="flex items-center justify-between gap-4">
        <h2 id="admin-staff-title" className="text-h2 text-text">
          {t('admin.staff.title')}
        </h2>
        <CpButton icon={Plus} onClick={() => setCreating(true)}>
          {t('admin.staff.new')}
        </CpButton>
      </div>
      <RoleChips value={role} onChange={setRole} />
      <p className="text-caption text-text-muted">{t('admin.staff.selfHint')}</p>
      {staff.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          <span className="sr-only">{t('admin.common.loading')}</span>
          <CpSkeleton className="h-10 w-full" />
          <CpSkeleton className="h-10 w-full" />
        </div>
      ) : staff.isError ? (
        <CpErrorState
          title={isProblemError(staff.error) ? staff.error.title : t('admin.common.loadFailed')}
          description={isProblemError(staff.error) ? staff.error.detail : undefined}
          onRetry={canRetry(staff.error) ? () => void staff.refetch() : undefined}
        />
      ) : (
        <>
          <CpDataTable
            caption={t('admin.staff.caption')}
            columns={columns}
            rows={rows}
            getRowId={(s) => s.id}
            empty={<CpEmptyState icon={UserList} title={t('admin.staff.emptyTitle')} help={t('admin.staff.emptyHelp')} />}
          />
          {staff.hasNextPage ? (
            <div>
              <CpButton variant="secondary" loading={staff.isFetchingNextPage} onClick={() => void staff.fetchNextPage()}>
                {t('admin.staff.loadMore')}
              </CpButton>
            </div>
          ) : null}
        </>
      )}
      {creating ? <StaffDialog onClose={() => setCreating(false)} /> : null}
      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(o) => (o ? undefined : setConfirming(null))}
        title={t('admin.staff.confirmTitle', {
          name: confirming?.full_name ?? '',
        })}
        body={t('admin.staff.confirmBody')}
        pending={confirming !== null && pendingId === confirming.id}
        notice={confirmProblem.notice}
        waitSeconds={confirmProblem.waitSeconds}
        onConfirm={() =>
          confirming
            ? patch(confirming, { is_active: false }, t('admin.common.deactivated', { name: confirming.full_name }))
            : undefined
        }
      />
    </section>
  )
}
