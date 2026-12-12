import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/shared/api/queryKeys'
import { createStaff, getStaffPage, type StaffCreate, type StaffRole, type StaffUpdate, updateStaff } from './staffApi'

/**
 * Staff list key: `queryKeys.identity.staff({role, limit})` — the role filter only, never a phone
 * number (R4, CLAUDE.md §16). Every staff write invalidates the `queryKeys.identity.staff()` prefix,
 * so the crew page's "Add worker" list sees new or changed workers too.
 */
export const staffListKey = (role: StaffRole | null) => queryKeys.identity.staff({ role: role ?? 'ALL', limit: 50 })

export function useStaffList(role: StaffRole | null) {
  return useInfiniteQuery({
    queryKey: staffListKey(role),
    queryFn: ({ pageParam, signal }) => getStaffPage(role, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
  })
}

export function useStaffReload() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.identity.staff() })
}

export function useStaffMutations() {
  const reload = useStaffReload()
  return {
    create: useMutation({
      mutationFn: (body: StaffCreate) => createStaff(body),
      onSuccess: reload,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: StaffUpdate }) => updateStaff(id, body),
      onSuccess: reload,
    }),
  }
}
