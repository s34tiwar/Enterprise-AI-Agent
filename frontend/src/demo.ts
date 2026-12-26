import { FileText, Layers, LockKeyhole, Database } from 'lucide-react'

export const accounts = [
  { username: 'alice', role: 'claims_manager', tenant_id: 'TENANT-001' },
  { username: 'casey', role: 'customer_service', tenant_id: 'TENANT-001' },
  { username: 'dana', role: 'claims_adjuster', tenant_id: 'TENANT-001' },
  { username: 'bob', role: 'claims_manager', tenant_id: 'TENANT-002' },
]
export const roleName = (role: string) => role.replaceAll('_', ' ')
export const demos = [
  { title: 'Claim status', icon: Database, question: 'What is the status of CLM-1001?' },
  { title: 'Policy lookup', icon: FileText, question: 'What should happen when an attending physician statement is missing?' },
  { title: 'Claim + policy', icon: Layers, question: 'Why is CLM-1001 delayed and what procedure applies?' },
  { title: 'Access boundary', icon: LockKeyhole, question: 'What is the status of CLM-2002?' },
]
