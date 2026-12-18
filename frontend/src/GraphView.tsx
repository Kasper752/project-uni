import dagre from '@dagrejs/dagre'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useMemo } from 'react'
import { EVIDENCE_LABEL, KIND_LABEL, type Analysis, type ArgNode, type Severity } from './types'

const NODE_W = 220
const NODE_H = 96

type ArgFlowNode = Node<{ arg: ArgNode; strength: number; worst: Severity | null }, 'arg'>

function ArgNodeCard({ data, selected }: NodeProps<ArgFlowNode>) {
  const { arg, strength, worst } = data
  return (
    <div
      className={`arg-node kind-${arg.kind} ${worst ? `issue-${worst}` : ''} ${selected ? 'selected' : ''}`}
    >
      <Handle type="target" position={Position.Top} />
      <div className="arg-node__head">
        <span>{KIND_LABEL[arg.kind]}</span>
        {arg.evidence_type && <span className="muted">{EVIDENCE_LABEL[arg.evidence_type]}</span>}
        <span className="arg-node__strength" title="Сила узла">
          {Math.round(strength * 100)}
        </span>
      </div>
      <div className="arg-node__text">{arg.text}</div>
      <Handle type="source" position={Position.Bottom} />
    </div>
  )
}

const nodeTypes = { arg: ArgNodeCard }

/** Thesis on top, evidence at the bottom: edges go upward from supporter to supported. */
function layout(analysis: Analysis): { nodes: ArgFlowNode[]; edges: Edge[] } {
  const g = new dagre.graphlib.Graph()
  g.setGraph({ rankdir: 'BT', nodesep: 40, ranksep: 70 })
  g.setDefaultEdgeLabel(() => ({}))
  analysis.graph.nodes.forEach((n) => g.setNode(n.id, { width: NODE_W, height: NODE_H }))
  analysis.graph.edges.forEach((e) => g.setEdge(e.source, e.target))
  dagre.layout(g)

  const rank: Record<Severity, number> = { high: 0, medium: 1, low: 2 }
  const worstIssue = (id: string): Severity | null =>
    analysis.issues
      .filter((i) => i.node_id === id)
      .map((i) => i.severity)
      .sort((a, b) => rank[a] - rank[b])[0] ?? null

  const nodes: ArgFlowNode[] = analysis.graph.nodes.map((n) => {
    const p = g.node(n.id)
    return {
      id: n.id,
      type: 'arg',
      position: { x: p.x - NODE_W / 2, y: p.y - NODE_H / 2 },
      data: { arg: n, strength: analysis.score.node_strength[n.id] ?? 0, worst: worstIssue(n.id) },
    }
  })

  const edges: Edge[] = analysis.graph.edges.map((e, i) => {
    const attack = e.kind === 'attacks'
    const color = attack ? 'var(--attack)' : 'var(--support)'
    return {
      id: `e${i}`,
      // Handles: the card's bottom is "source", top is "target"; with BT layout the
      // supporter sits below, so draw from target's bottom to source's top.
      source: e.target,
      target: e.source,
      label: attack ? 'против' : 'за',
      style: { stroke: color, strokeWidth: 2, strokeDasharray: attack ? '6 4' : undefined },
      labelStyle: { fill: color, fontWeight: 600 },
      markerStart: { type: MarkerType.ArrowClosed, color },
    }
  })
  return { nodes, edges }
}

interface Props {
  analysis: Analysis
  selectedId: string | null
  onSelect: (id: string | null) => void
}

export function GraphView({ analysis, selectedId, onSelect }: Props) {
  const { nodes, edges } = useMemo(() => layout(analysis), [analysis])
  const withSelection = nodes.map((n) => ({ ...n, selected: n.id === selectedId }))

  return (
    <ReactFlow
      nodes={withSelection}
      edges={edges}
      nodeTypes={nodeTypes}
      onNodeClick={(_, n) => onSelect(n.id)}
      onPaneClick={() => onSelect(null)}
      nodesConnectable={false}
      fitView
      minZoom={0.2}
    >
      <Background />
      <Controls showInteractive={false} />
    </ReactFlow>
  )
}
