// Mirrors backend/app/models.py

export type NodeKind = 'thesis' | 'claim' | 'evidence' | 'counter' | 'rebuttal'
export type EdgeKind = 'supports' | 'attacks'
export type EvidenceType = 'data' | 'expert' | 'example' | 'logic' | 'analogy' | 'anecdote'
export type Severity = 'high' | 'medium' | 'low'

export interface ArgNode {
  id: string
  kind: NodeKind
  text: string
  evidence_type?: EvidenceType | null
  source_quote?: string | null
}

export interface ArgEdge {
  source: string
  target: string
  kind: EdgeKind
}

export interface ArgumentGraph {
  nodes: ArgNode[]
  edges: ArgEdge[]
}

export interface Issue {
  node_id: string | null
  type: string
  severity: Severity
  message: string
}

export interface Score {
  overall: number
  thesis_strength: number
  coverage: number
  responsiveness: number
  node_strength: Record<string, number>
}

export interface Analysis {
  graph: ArgumentGraph
  score: Score
  issues: Issue[]
}

export const KIND_LABEL: Record<NodeKind, string> = {
  thesis: 'Тезис',
  claim: 'Довод',
  evidence: 'Доказательство',
  counter: 'Возражение',
  rebuttal: 'Ответ',
}

export const EVIDENCE_LABEL: Record<EvidenceType, string> = {
  data: 'данные',
  expert: 'эксперт',
  example: 'пример',
  logic: 'логика',
  analogy: 'аналогия',
  anecdote: 'личный опыт',
}
