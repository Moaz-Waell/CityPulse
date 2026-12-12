import { MapPin, MapTrifold, PencilSimple, Plus } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { MapRef } from 'react-map-gl/maplibre'
import { isProblemError } from '@/shared/api/problem'
import { type CpColumn, CpButton, CpDataTable, CpEmptyState, CpErrorState, CpSkeleton } from '@/shared/design-system'
import { updateZone, type Zone } from '../api/adminConfigApi'
import { useConfigInvalidation, useZoneList } from '../api/queries'
import { canRetry } from '../model/problems'
import { ActiveSwitch } from './ActiveSwitch'
import { ConfirmDeactivateDialog } from './ConfirmDeactivateDialog'
import { useActiveToggle } from './useActiveToggle'
import { ZoneDialog } from './ZoneDialog'
import { zoneBounds, ZonesOverviewMap } from './ZonesOverviewMap'

type DialogState = { mode: 'create' } | { mode: 'edit'; zone: Zone } | null

/** R4: zones table + overview map; create / edit in a wide dialog with the polygon editor. */
export function ZonesTable() {
  const { t } = useTranslation()
  const zones = useZoneList()
  const reload = useConfigInvalidation().zones
  const [dialog, setDialog] = useState<DialogState>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const mapRef = useRef<MapRef | null>(null)
  const toggle = useActiveToggle<Zone>((z, isActive) => updateZone(z.id, { is_active: isActive }).then(reload), reload)

  const showOnMap = (zone: Zone) => {
    setSelectedId(zone.id)
    const b = zoneBounds([zone])
    if (b) mapRef.current?.fitBounds(b, { padding: 48, maxZoom: 16 })
  }

  const columns: CpColumn<Zone>[] = [
    { key: 'name', header: t('admin.common.name'), cell: (z) => z.name },
    {
      key: 'active',
      header: t('admin.common.active'),
      cell: (z) => (
        <ActiveSwitch
          checked={z.is_active}
          label={t('admin.common.activeSwitch', { name: z.name })}
          disabled={toggle.pendingId === z.id}
          onToggle={() => toggle.toggle(z)}
        />
      ),
    },
    {
      key: 'actions',
      header: t('admin.common.actions'),
      align: 'end',
      cell: (z) => (
        <div className="flex justify-end gap-1">
          <CpButton
            size="dense"
            variant="ghost"
            icon={MapPin}
            aria-label={t('admin.zones.showOnMapAria', { name: z.name })}
            onClick={() => showOnMap(z)}
          >
            {t('admin.zones.showOnMap')}
          </CpButton>
          <CpButton
            size="dense"
            variant="ghost"
            icon={PencilSimple}
            aria-label={t('admin.common.editAria', { name: z.name })}
            onClick={() => setDialog({ mode: 'edit', zone: z })}
          >
            {t('admin.common.edit')}
          </CpButton>
        </div>
      ),
    },
  ]

  return (
    <section className="flex flex-col gap-4" aria-labelledby="admin-zones-title">
      <div className="flex items-center justify-between gap-4">
        <h2 id="admin-zones-title" className="text-h2 text-text">
          {t('admin.zones.title')}
        </h2>
        <CpButton icon={Plus} onClick={() => setDialog({ mode: 'create' })}>
          {t('admin.zones.new')}
        </CpButton>
      </div>
      {zones.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          <span className="sr-only">{t('admin.common.loading')}</span>
          <CpSkeleton className="h-10 w-full" />
          <CpSkeleton className="h-10 w-full" />
        </div>
      ) : zones.isError ? (
        <CpErrorState
          title={isProblemError(zones.error) ? zones.error.title : t('admin.common.loadFailed')}
          description={isProblemError(zones.error) ? zones.error.detail : undefined}
          onRetry={canRetry(zones.error) ? () => void zones.refetch() : undefined}
        />
      ) : (
        <div className="flex flex-col gap-4 xl:flex-row">
          <CpDataTable
            className="xl:w-2/5 xl:self-start"
            caption={t('admin.zones.caption')}
            columns={columns}
            rows={zones.data}
            getRowId={(z) => String(z.id)}
            selectedId={selectedId === null ? null : String(selectedId)}
            empty={<CpEmptyState icon={MapTrifold} title={t('admin.zones.emptyTitle')} help={t('admin.zones.emptyHelp')} />}
          />
          <div className="min-w-0 flex-1">
            <ZonesOverviewMap zones={zones.data} selectedId={selectedId} mapRef={mapRef} />
          </div>
        </div>
      )}
      {dialog ? <ZoneDialog zone={dialog.mode === 'edit' ? dialog.zone : null} onClose={() => setDialog(null)} /> : null}
      <ConfirmDeactivateDialog
        open={toggle.confirming !== null}
        onOpenChange={(o) => (o ? undefined : toggle.cancel())}
        title={t('admin.zones.confirmTitle', { name: toggle.confirming?.name ?? '' })}
        body={t('admin.zones.confirmBody')}
        pending={toggle.pendingId !== null}
        notice={toggle.notice}
        waitSeconds={toggle.waitSeconds}
        onConfirm={() => void toggle.confirm()}
      />
    </section>
  )
}
