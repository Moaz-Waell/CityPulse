import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { AlertView } from '../api/emergencyApi'
import { DINA, json, KARIM, problem, view } from '../test/fixtures'
import { renderWithProviders, signInDispatcher } from '../test/harness'
import { ActionBar } from './ActionBar'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  signInDispatcher()
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

function setup(v: AlertView) {
  const onView = vi.fn()
  const onReload = vi.fn(async () => {})
  renderWithProviders(<ActionBar view={v} userId={DINA} onView={onView} onReload={onReload} />)
  return { onView, onReload }
}

const lastBody = () => JSON.parse(String(fetchMock.mock.calls.at(-1)![1]!.body)) as Record<string, unknown>
const lastUrl = () => String(fetchMock.mock.calls.at(-1)![0])

describe('ActionBar (R5)', () => {
  it('RECEIVED: Acknowledge + False alarm, enabled for any dispatcher', () => {
    setup(view())
    expect(screen.getByTestId('action-acknowledge')).toBeEnabled()
    expect(screen.getByTestId('action-false-alarm')).toBeEnabled()
    expect(screen.queryByTestId('action-dispatch')).not.toBeInTheDocument()
  })

  it('non-handler sees disabled buttons with the reason', () => {
    setup(view({ status: 'ACKNOWLEDGED', handled_by: KARIM }))
    expect(screen.getByTestId('action-dispatch')).toBeDisabled()
    expect(screen.getByTestId('action-dispatch')).toHaveAttribute('title', 'Only the dispatcher handling this alert can do this.')
    expect(screen.getByTestId('action-hint')).toBeInTheDocument()
  })

  it('handler: Dispatch posts {} and applies the returned view', async () => {
    const next = view({ status: 'DISPATCHED', handled_by: DINA, seq: 3 })
    fetchMock.mockResolvedValue(json(next))
    const { onView } = setup(view({ status: 'ACKNOWLEDGED', handled_by: DINA, seq: 2 }))
    await userEvent.click(screen.getByTestId('action-dispatch'))
    await waitFor(() => expect(onView).toHaveBeenCalledWith(next))
    expect(lastUrl()).toMatch(/\/api\/emergency\/.+\/dispatch$/)
    expect(lastBody()).toEqual({})
  })

  it('final alerts show no actions', () => {
    setup(view({ status: 'CLOSED' }))
    expect(screen.queryByTestId('action-bar')).not.toBeInTheDocument()
  })

  it('409 ALREADY_HANDLED_BY_OTHER: explains it and reloads the alert', async () => {
    fetchMock.mockResolvedValue(problem(409, 'ALREADY_HANDLED_BY_OTHER'))
    const { onReload } = setup(view())
    await userEvent.click(screen.getByTestId('action-acknowledge'))
    const dialog = await screen.findByRole('dialog')
    await userEvent.selectOptions(within(dialog).getByLabelText('Emergency type'), 'HEART_BREATHING')
    await userEvent.click(within(dialog).getByTestId('classify-submit'))
    expect(await screen.findByTestId('action-problem')).toHaveTextContent('Another dispatcher is handling this alert.')
    expect(onReload).toHaveBeenCalled()
  })

  it('403 NOT_HANDLER: explains it and reloads', async () => {
    fetchMock.mockResolvedValue(problem(403, 'NOT_HANDLER'))
    const { onReload } = setup(view({ status: 'DISPATCHED', handled_by: DINA }))
    await userEvent.click(screen.getByTestId('action-on-scene'))
    expect(await screen.findByTestId('action-problem')).toHaveTextContent(
      'Only the dispatcher handling this alert can do this.',
    )
    expect(onReload).toHaveBeenCalled()
  })

  it('503: buttons stay disabled while "wait N s" counts down from Retry-After', async () => {
    fetchMock.mockResolvedValue(problem(503, 'SERVICE_UNAVAILABLE', {}, { 'Retry-After': '3' }))
    setup(view({ status: 'ON_SCENE', handled_by: DINA }))
    await userEvent.click(screen.getByTestId('action-close'))
    const close = await screen.findByTestId('action-close')
    await waitFor(() => expect(close).toHaveTextContent('Wait 3 s'))
    expect(close).toBeDisabled()
    expect(screen.getByTestId('action-problem')).toHaveTextContent('The emergency service is busy.')
    await act(() => new Promise((r) => setTimeout(r, 3300)))
    await waitFor(() => expect(screen.getByTestId('action-close')).toBeEnabled())
    expect(screen.getByTestId('action-close')).toHaveTextContent('Close alert')
  }, 10_000)

  it('False alarm requires a reason, then posts it', async () => {
    fetchMock.mockResolvedValue(json(view({ status: 'FALSE_ALARM', seq: 2 })))
    setup(view())
    await userEvent.click(screen.getByTestId('action-false-alarm'))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByTestId('false-alarm-submit'))
    expect(within(dialog).getByRole('alert')).toHaveTextContent('Enter a reason')
    expect(fetchMock).not.toHaveBeenCalled()
    await userEvent.type(within(dialog).getByLabelText('Reason'), '  Pocket dial  ')
    await userEvent.click(within(dialog).getByTestId('false-alarm-submit'))
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    expect(lastUrl()).toMatch(/\/false-alarm$/)
    expect(lastBody()).toEqual({ reason: 'Pocket dial' })
  })
})

describe('ClassifyDialog (R5, FR-06)', () => {
  it('UNCLASSIFIED: branch is required; sub-types follow the branch; priority defaults from §19.2', async () => {
    fetchMock.mockResolvedValue(json(view({ status: 'ACKNOWLEDGED', seq: 2 })))
    setup(view({ branch: 'UNCLASSIFIED', sub_type: null, priority: 'P1' }))
    await userEvent.click(screen.getByTestId('action-acknowledge'))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByTestId('classify-submit'))
    expect(within(dialog).getByRole('alert')).toHaveTextContent('Choose a branch')
    expect(fetchMock).not.toHaveBeenCalled()
    expect(within(dialog).getByLabelText('Emergency type')).toBeDisabled()

    await userEvent.selectOptions(within(dialog).getByLabelText('Branch'), 'POLICE')
    const subTypes = within(within(dialog).getByLabelText('Emergency type')).getAllByRole('option')
    expect(subTypes.map((o) => (o as HTMLOptionElement).value)).toEqual([
      '',
      'TRAFFIC_ACCIDENT',
      'VIOLENT_CRIME',
      'ROBBERY_THEFT',
      'PUBLIC_DISTURBANCE',
    ])
    await userEvent.selectOptions(within(dialog).getByLabelText('Emergency type'), 'PUBLIC_DISTURBANCE')
    expect(within(dialog).getByLabelText('Priority')).toHaveValue('P3')
    await userEvent.selectOptions(within(dialog).getByLabelText('Branch'), 'AMBULANCE')
    expect(within(dialog).getByLabelText('Emergency type')).toHaveValue('')
    await userEvent.selectOptions(within(dialog).getByLabelText('Emergency type'), 'HEART_BREATHING')
    expect(within(dialog).getByLabelText('Priority')).toHaveValue('P1')
    await userEvent.click(within(dialog).getByTestId('classify-submit'))
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())
    expect(lastUrl()).toMatch(/\/acknowledge$/)
    expect(lastBody()).toEqual({ branch: 'AMBULANCE', sub_type: 'HEART_BREATHING', priority: 'P1' })
  })

  it('priority stays editable and is not reset once the dispatcher chose it', async () => {
    fetchMock.mockResolvedValue(json(view({ status: 'ACKNOWLEDGED', seq: 2 })))
    setup(view({ branch: 'FIRE', sub_type: 'VEHICLE_FIRE', priority: 'P2' }))
    await userEvent.click(screen.getByTestId('action-acknowledge'))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByLabelText('Branch')).toHaveValue('FIRE')
    await userEvent.selectOptions(within(dialog).getByLabelText('Priority'), 'P1')
    await userEvent.selectOptions(within(dialog).getByLabelText('Emergency type'), 'BUILDING_FIRE')
    expect(within(dialog).getByLabelText('Priority')).toHaveValue('P1')
    await userEvent.click(within(dialog).getByTestId('classify-submit'))
    await waitFor(() => expect(lastBody()).toEqual({ branch: 'FIRE', sub_type: 'BUILDING_FIRE', priority: 'P1' }))
  })
})
