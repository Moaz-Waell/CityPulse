import { QueryClientProvider } from '@tanstack/react-query'
import * as Tooltip from '@radix-ui/react-tooltip'
import { type ReactNode, useState } from 'react'
import { createQueryClient } from '@/shared/api/queryClient'
import { CpToaster } from '@/shared/design-system'

/** App-wide providers: TanStack Query, Radix tooltip timing, the single toast outlet. */
export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient)
  return (
    <QueryClientProvider client={queryClient}>
      <Tooltip.Provider delayDuration={300}>
        <CpToaster>{children}</CpToaster>
      </Tooltip.Provider>
    </QueryClientProvider>
  )
}
