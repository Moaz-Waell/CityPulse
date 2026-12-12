import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/shared/api/queryKeys'
import {
  type CategoryBody,
  type CategoryPatch,
  createCategory,
  createDepartment,
  createZone,
  type DepartmentBody,
  type DepartmentPatch,
  getAllCategories,
  getDepartments,
  getZones,
  updateCategory,
  updateDepartment,
  updateZone,
  type ZoneBody,
  type ZonePatch,
} from './adminConfigApi'

/**
 * Query keys (§10 of the P6-03 report):
 * - departments: `queryKeys.civic.departments()` (shared with P6-06's crew dialog);
 * - every category (manager list): `[...queryKeys.civic.categories(), { include_inactive: true }]`,
 *   kept apart from the active-only list (`queryKeys.civic.categories()`) that triage uses;
 *   invalidating the `queryKeys.civic.categories()` prefix refreshes both;
 * - zones: `queryKeys.civic.zones()` (the same list triage and the civic map read).
 */
export const allCategoriesKey = () => [...queryKeys.civic.categories(), { include_inactive: true }] as const

export function useDepartments() {
  return useQuery({ queryKey: queryKeys.civic.departments(), queryFn: ({ signal }) => getDepartments(signal) })
}

export function useAllCategories() {
  return useQuery({ queryKey: allCategoriesKey(), queryFn: ({ signal }) => getAllCategories(signal) })
}

export function useZoneList() {
  return useQuery({ queryKey: queryKeys.civic.zones(), queryFn: ({ signal }) => getZones(signal) })
}

/** What each write refreshes (R5): a department change can hide its categories too. */
export function useConfigInvalidation() {
  const queryClient = useQueryClient()
  return {
    departments: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.civic.departments() }),
        queryClient.invalidateQueries({ queryKey: queryKeys.civic.categories() }),
      ]),
    categories: () => queryClient.invalidateQueries({ queryKey: queryKeys.civic.categories() }),
    zones: () => queryClient.invalidateQueries({ queryKey: queryKeys.civic.zones() }),
  }
}

export function useDepartmentMutations() {
  const refresh = useConfigInvalidation().departments
  return {
    create: useMutation({ mutationFn: (body: DepartmentBody) => createDepartment(body), onSuccess: refresh }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: number; body: DepartmentPatch }) => updateDepartment(id, body),
      onSuccess: refresh,
    }),
  }
}

export function useCategoryMutations() {
  const refresh = useConfigInvalidation().categories
  return {
    create: useMutation({ mutationFn: (body: CategoryBody) => createCategory(body), onSuccess: refresh }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: number; body: CategoryPatch }) => updateCategory(id, body),
      onSuccess: refresh,
    }),
  }
}

export function useZoneMutations() {
  const refresh = useConfigInvalidation().zones
  return {
    create: useMutation({ mutationFn: (body: ZoneBody) => createZone(body), onSuccess: refresh }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: number; body: ZonePatch }) => updateZone(id, body),
      onSuccess: refresh,
    }),
  }
}
