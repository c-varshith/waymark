import { EmptyState } from '../ui/components'
import type { IconName } from '../ui/icons'

const copy: Record<string, { title: string; phase: string; icon: IconName; text: string }> = {
  care: { title: 'Care planner', phase: 'F7', icon: 'hospital', text: 'A ranked planning view of cells that sit farther than most from a listed hospital. Planning view, not dispatch.' },
  actions: { title: 'Actions', phase: 'F9', icon: 'clipboard', text: 'From a flagged cell to a verified fix, with an authority demo switch.' },
  ledger: { title: 'Public ledger', phase: 'F9', icon: 'ledger', text: 'Every action with its stage and progress, with private detail hidden.' },
  about: { title: 'About and limits', phase: 'F10', icon: 'book', text: 'What WAYMARK is and is not, the data sources, and the limits.' },
}
export function Placeholder({ view }: { view: string }) {
  const c = copy[view] ?? { title: 'Not found', phase: '', icon: 'info' as IconName, text: 'This view does not exist.' }
  return <div className="page"><h1>{c.title}</h1><EmptyState title={c.phase ? `Arrives in ${c.phase}` : 'No such view'} icon={c.icon}>{c.text}</EmptyState></div>
}
