import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/shared/api/queryKeys'
import {
  createCrew,
  type CrewBody,
  type CrewMemberBody,
  type CrewPatch,
  getAllWorkers,
  getCrewMembers,
  getCrews,
  getDepartments,
  getZones,
  putCrewMember,
  removeCrewMember,
  updateCrew,
} from './crewsApi'

/**
 * Query keys. Crews use the shared `queryKeys.civic.crews()` (triage's assign dialog reads it, so
 * every crew write invalidates it). Members sit under it: `[...crews(), id, 'members']`. The worker
 * picker list is `queryKeys.identity.staff({role: 'WORKER', scope: 'all'})`; staff writes on the
 * staff page invalidate the `identity.staff()` prefix. No key ever holds a phone number (R4).
 */
export const membersKey = (crewId: number) => [...queryKeys.civic.crews(), crewId, 'members'] as const
export const workersKey = () => queryKeys.identity.staff({ role: 'WORKER', scope: 'all' })

export function useCrews() {
  return useQuery({
    queryKey: queryKeys.civic.crews(),
    queryFn: ({ signal }) => getCrews(signal),
  })
}
export function useZones() {
  return useQuery({
    queryKey: queryKeys.civic.zones(),
    queryFn: ({ signal }) => getZones(signal),
  })
}
export function useDepartments() {
  return useQuery({
    queryKey: queryKeys.civic.departments(),
    queryFn: ({ signal }) => getDepartments(signal),
  })
}

/** `enabled: false` = read the cache only (the table's member count shows "—" until opened). */
export function useCrewMembers(crewId: number, enabled = true) {
  return useQuery({
    queryKey: membersKey(crewId),
    queryFn: ({ signal }) => getCrewMembers(crewId, signal),
    enabled,
  })
}

export function useWorkers(enabled = true) {
  return useQuery({
    queryKey: workersKey(),
    queryFn: ({ signal }) => getAllWorkers(signal),
    enabled,
  })
}

export function useCrewsReload() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.civic.crews() })
}

export function useCrewMutations() {
  const reload = useCrewsReload()
  return {
    create: useMutation({
      mutationFn: (body: CrewBody) => createCrew(body),
      onSuccess: reload,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: number; body: CrewPatch }) => updateCrew(id, body),
      onSuccess: reload,
    }),
  }
}

export function useMemberMutations(crewId: number) {
  const queryClient = useQueryClient()
  const reload = () => queryClient.invalidateQueries({ queryKey: membersKey(crewId) })
  return {
    put: useMutation({
      mutationFn: (body: CrewMemberBody) => putCrewMember(crewId, body),
      onSuccess: reload,
    }),
    remove: useMutation({
      mutationFn: (userId: string) => removeCrewMember(crewId, userId),
      onSuccess: reload,
    }),
    reload,
  }
}
