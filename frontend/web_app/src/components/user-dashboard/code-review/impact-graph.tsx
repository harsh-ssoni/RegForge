"use client";

import dagre from "@dagrejs/dagre";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";

import { RELATION_LABEL, STATUS_META, displayName, labelTone } from "./presentation";
import type { AtomicChange, Obligation } from "./types";

const NODE_WIDTH = 230;
const NODE_HEIGHT = 64;
const MAX_OBLIGATIONS = 60;

type ImpactNodeData = {
  kind: "change" | "obligation";
  title: string;
  subtitle: string;
  badge: string;
  badgeTone: string;
  dot?: string;
};

function ImpactNode({ data }: NodeProps<Node<ImpactNodeData>>) {
  return (
    <div
      className={`w-[230px] rounded-xl border bg-white px-3 py-2.5 shadow-[0_2px_10px_rgba(35,25,65,0.06)] ${
        data.kind === "change" ? "border-[#CDBDFF]" : "border-[#EAE8F0]"
      }`}
    >
      <Handle type="target" position={Position.Left} className="!h-2 !w-2 !border-0 !bg-[#CDBDFF]" />
      <div className="flex items-center gap-1.5">
        {data.dot && <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${data.dot}`} />}
        <span className={`rounded border px-1 py-px font-mono text-[9px] font-semibold ${data.badgeTone}`}>{data.badge}</span>
        <span className="min-w-0 truncate font-mono text-[11px] font-semibold text-[#191725]" title={data.title}>
          {data.title}
        </span>
      </div>
      <p className="mt-1 truncate font-mono text-[10px] text-[#9A96A6]" title={data.subtitle}>{data.subtitle}</p>
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !border-0 !bg-[#7547E8]" />
    </div>
  );
}

const nodeTypes = { impact: ImpactNode };

function layout(nodes: Node[], edges: Edge[]): Node[] {
  const graph = new dagre.graphlib.Graph();
  graph.setDefaultEdgeLabel(() => ({}));
  graph.setGraph({ rankdir: "LR", nodesep: 22, ranksep: 150, marginx: 30, marginy: 30 });
  nodes.forEach((node) => graph.setNode(node.id, { width: NODE_WIDTH, height: NODE_HEIGHT }));
  edges.forEach((edge) => graph.setEdge(edge.source, edge.target));
  dagre.layout(graph);
  return nodes.map((node) => {
    const position = graph.node(node.id);
    return { ...node, position: { x: position.x - NODE_WIDTH / 2, y: position.y - NODE_HEIGHT / 2 } };
  });
}

interface ImpactGraphProps {
  changes: AtomicChange[];
  obligations: Obligation[];
  onSelectObligation: (obligationId: string) => void;
}

function ImpactGraphCanvas({ changes, obligations, onSelectObligation }: ImpactGraphProps) {
  const { nodes, edges, hidden } = useMemo(() => {
    const shown = obligations.slice(0, MAX_OBLIGATIONS);
    const usedChanges = new Set(shown.flatMap((o) => o.causes.map((c) => c.change_id)));
    const changeNodes: Node[] = changes
      .filter((change) => usedChanges.has(change.change_id))
      .map((change) => ({
        id: change.change_id,
        type: "impact",
        position: { x: 0, y: 0 },
        data: {
          kind: "change",
          title: displayName(change.qualname),
          subtitle: change.label_name,
          badge: change.label,
          badgeTone: labelTone(change.label),
        } satisfies ImpactNodeData,
      }));
    const obligationNodes: Node[] = shown.map((obligation) => {
      const status = STATUS_META[obligation.status];
      return {
        id: obligation.obligation_id,
        type: "impact",
        position: { x: 0, y: 0 },
        data: {
          kind: "obligation",
          title: displayName(obligation.qualname),
          subtitle: `${obligation.file_path}:${obligation.start_line}`,
          badge: status.label,
          badgeTone: status.tone,
          dot: status.dot,
        } satisfies ImpactNodeData,
      };
    });
    const graphEdges: Edge[] = shown.flatMap((obligation) =>
      obligation.causes.map((cause) => ({
        id: `${cause.change_id}-${obligation.obligation_id}-${cause.relation}`,
        source: cause.change_id,
        target: obligation.obligation_id,
        label: RELATION_LABEL[cause.relation] ?? cause.relation,
        labelStyle: { fontSize: 10, fill: "#6F6B7D" },
        labelBgStyle: { fill: "#FFFFFF" },
        style: {
          stroke: cause.confidence === "name_match" ? "#D9B44A" : "#B9A6F5",
          strokeDasharray: cause.confidence === "name_match" ? "4 3" : undefined,
        },
        markerEnd: { type: MarkerType.ArrowClosed, color: "#9F82F0" },
      })),
    );
    const allNodes = [...changeNodes, ...obligationNodes];
    return { nodes: layout(allNodes, graphEdges), edges: graphEdges, hidden: obligations.length - shown.length };
  }, [changes, obligations]);

  if (!nodes.length) {
    return (
      <p className="rounded-xl border border-dashed border-[#DCD8E8] bg-white p-8 text-center text-sm text-[#6F6B7D]">
        Nothing to draw: this change did not affect any other code.
      </p>
    );
  }

  return (
    <div className="relative h-[620px] overflow-hidden rounded-xl border border-[#EAE8F0] bg-[#FCFBFF]">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.15 }}
        minZoom={0.2}
        nodesDraggable={false}
        nodesConnectable={false}
        onNodeClick={(_, node) => {
          if (!changes.some((change) => change.change_id === node.id)) onSelectObligation(node.id);
        }}
        proOptions={{ hideAttribution: true }}
      >
        <Background gap={20} color="#ECE9F5" />
        <Controls showInteractive={false} />
      </ReactFlow>
      <div className="pointer-events-none absolute left-3 top-3 flex flex-wrap gap-3 rounded-lg bg-white/90 px-3 py-2 text-[10px] text-[#6F6B7D] shadow-sm">
        <span>Left: what changed · Right: code it may affect</span>
        <span className="flex items-center gap-1">
          <span className="inline-block h-0 w-5 border-t-2 border-dashed border-[#D9B44A]" /> name match only
        </span>
        {hidden > 0 && <span>{hidden} lower-priority items hidden</span>}
      </div>
    </div>
  );
}

export function ImpactGraph(props: ImpactGraphProps) {
  return (
    <ReactFlowProvider>
      <ImpactGraphCanvas {...props} />
    </ReactFlowProvider>
  );
}
