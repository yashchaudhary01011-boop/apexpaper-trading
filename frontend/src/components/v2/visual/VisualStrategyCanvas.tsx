"use client";

import React, { useRef, useState } from "react";
import {
  ZoomIn,
  ZoomOut,
  Maximize2,
  LayoutGrid,
  Undo2,
  Redo2,
  Trash2,
  Plus,
  Link2,
  AlertTriangle,
} from "lucide-react";
import { Instrument } from "@/types/trading";
import {
  NODE_LIBRARY,
  SUPPORTED_OPERANDS,
  VALID_OPERATORS,
  VisualEdge,
  VisualGraph,
  VisualNode,
  VisualNodeType,
} from "@/components/v2/visual/graphTypes";

interface Props {
  graph: VisualGraph;
  instruments: Instrument[];
  accountBalance?: number;
  onChangeGraph: (next: VisualGraph, recordHistory?: boolean) => void;
  onUndo: () => void;
  onRedo: () => void;
  canUndo: boolean;
  canRedo: boolean;
}

export default function VisualStrategyCanvas({
  graph,
  instruments,
  accountBalance = 100000,
  onChangeGraph,
  onUndo,
  onRedo,
  canUndo,
  canRedo,
}: Props) {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(graph.nodes[0]?.id || null);
  const [connectFromId, setConnectFromId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const dragOffset = useRef<{ dx: number; dy: number }>({ dx: 0, dy: 0 });
  const canvasRef = useRef<HTMLDivElement>(null);

  const selectedNode = graph.nodes.find((n) => n.id === selectedNodeId) || null;

  const addNode = (type: VisualNodeType, label: string, defaultData: Record<string, any>) => {
    const id = `n_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 5)}`;
    const newNode: VisualNode = {
      id,
      type,
      label,
      x: 120 + (graph.nodes.length % 4) * 180,
      y: 80 + Math.floor(graph.nodes.length / 4) * 100,
      data: { ...defaultData },
    };
    onChangeGraph({ ...graph, nodes: [...graph.nodes, newNode] }, true);
    setSelectedNodeId(id);
  };

  const deleteNode = (nodeId: string) => {
    onChangeGraph(
      {
        ...graph,
        nodes: graph.nodes.filter((n) => n.id !== nodeId),
        edges: graph.edges.filter((e) => e.source !== nodeId && e.target !== nodeId),
      },
      true
    );
    if (selectedNodeId === nodeId) setSelectedNodeId(null);
  };

  const connectNodes = (sourceId: string, targetId: string) => {
    if (sourceId === targetId) return;
    if (graph.edges.some((e) => e.source === sourceId && e.target === targetId)) return;
    const edge: VisualEdge = {
      id: `e_${Date.now().toString(36)}`,
      source: sourceId,
      target: targetId,
    };
    onChangeGraph({ ...graph, edges: [...graph.edges, edge] }, true);
  };

  const removeEdge = (edgeId: string) => {
    onChangeGraph({ ...graph, edges: graph.edges.filter((e) => e.id !== edgeId) }, true);
  };

  const autoArrange = () => {
    const arranged = graph.nodes.map((n, idx) => ({
      ...n,
      x: 30 + (idx % 4) * 200,
      y: 30 + Math.floor(idx / 4) * 110,
    }));
    onChangeGraph({ ...graph, nodes: arranged }, true);
  };

  const updateSelectedNode = (patch: Partial<VisualNode>, dataPatch?: Record<string, any>) => {
    if (!selectedNode) return;
    onChangeGraph(
      {
        ...graph,
        nodes: graph.nodes.map((n) =>
          n.id === selectedNode.id
            ? { ...n, ...patch, data: dataPatch ? { ...n.data, ...dataPatch } : n.data }
            : n
        ),
      },
      false
    );
  };

  const handlePointerMove = (e: React.PointerEvent) => {
    if (!draggingId || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const x = Math.max(10, (e.clientX - rect.left) / zoom - dragOffset.current.dx);
    const y = Math.max(10, (e.clientY - rect.top) / zoom - dragOffset.current.dy);
    onChangeGraph(
      {
        ...graph,
        nodes: graph.nodes.map((n) => (n.id === draggingId ? { ...n, x: Math.round(x), y: Math.round(y) } : n)),
      },
      false
    );
  };

  const nodeMap = Object.fromEntries(graph.nodes.map((n) => [n.id, n]));
  const riskNode = graph.nodes.find((n) => n.type === "position_sizing");
  const estRiskUsd = ((Number(riskNode?.data?.risk_per_trade_pct ?? 1.0) / 100) * accountBalance).toFixed(2);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 text-xs">
      {/* LEFT: Node Library & Indicators */}
      <div className="lg:col-span-3 bg-[#141b29] border border-[#1e293b] rounded-xl p-3 space-y-3 max-h-[540px] overflow-y-auto">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8492a6]">
          Node Library &amp; Indicators
        </div>
        {NODE_LIBRARY.map((cat) => (
          <div key={cat.category} className="space-y-1.5">
            <div className="text-[10px] font-semibold uppercase text-terminal-accent">{cat.category}</div>
            <div className="grid grid-cols-2 lg:grid-cols-1 gap-1.5">
              {cat.items.map((item) => (
                <button
                  key={item.label}
                  type="button"
                  onClick={() => addNode(item.type, item.label, item.defaultData)}
                  className={`px-2.5 py-1.5 rounded-lg border text-left flex items-center justify-between transition ${
                    item.unsupported
                      ? "bg-red-500/10 border-red-500/30 text-red-300 hover:bg-red-500/20"
                      : "bg-[#080b11] border-[#1e293b] text-[#cbd5e1] hover:border-terminal-accent hover:text-white"
                  }`}
                >
                  <span className="truncate">{item.label}</span>
                  <Plus className="w-3 h-3 shrink-0" />
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* CENTER: Interactive Node Canvas */}
      <div className="lg:col-span-6 bg-[#080b11] border border-[#1e293b] rounded-xl flex flex-col overflow-hidden">
        <div className="px-3 py-2 bg-[#141b29] border-b border-[#1e293b] flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <button type="button" onClick={onUndo} disabled={!canUndo} className="p-1.5 rounded bg-[#080b11] border border-[#1e293b] disabled:opacity-40" title="Undo">
              <Undo2 className="w-3.5 h-3.5" />
            </button>
            <button type="button" onClick={onRedo} disabled={!canRedo} className="p-1.5 rounded bg-[#080b11] border border-[#1e293b] disabled:opacity-40" title="Redo">
              <Redo2 className="w-3.5 h-3.5" />
            </button>
            <button type="button" onClick={() => setZoom((z) => Math.min(1.5, Number((z + 0.1).toFixed(1))))} className="p-1.5 rounded bg-[#080b11] border border-[#1e293b]" title="Zoom In">
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
            <button type="button" onClick={() => setZoom((z) => Math.max(0.6, Number((z - 0.1).toFixed(1))))} className="p-1.5 rounded bg-[#080b11] border border-[#1e293b]" title="Zoom Out">
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <button type="button" onClick={() => setZoom(1)} className="p-1.5 rounded bg-[#080b11] border border-[#1e293b]" title="Fit to Screen">
              <Maximize2 className="w-3.5 h-3.5" />
            </button>
            <button type="button" onClick={autoArrange} className="px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] flex items-center gap-1" title="Auto Arrange">
              <LayoutGrid className="w-3.5 h-3.5" />
              <span>Arrange</span>
            </button>
          </div>
          <div className="text-[11px] text-[#8492a6]">
            {connectFromId ? (
              <span className="text-amber-300 font-semibold">Click target node input port to connect (or Cancel)</span>
            ) : (
              <span>Drag nodes · Click &quot;Out&quot; → &quot;In&quot; to connect · Click line to disconnect</span>
            )}
          </div>
        </div>

        <div
          ref={canvasRef}
          onPointerMove={handlePointerMove}
          onPointerUp={() => setDraggingId(null)}
          className="relative flex-1 min-h-[470px] overflow-auto select-none"
          style={{
            backgroundImage: "radial-gradient(#1e293b 1px, transparent 1px)",
            backgroundSize: "18px 18px",
          }}
        >
          <div style={{ transform: `scale(${zoom})`, transformOrigin: "0 0", width: 920, height: 600 }} className="relative">
            {/* SVG Connections */}
            <svg className="absolute inset-0 w-full h-full pointer-events-none">
              {graph.edges.map((edge) => {
                const src = nodeMap[edge.source];
                const tgt = nodeMap[edge.target];
                if (!src || !tgt) return null;
                const x1 = src.x + 150;
                const y1 = src.y + 30;
                const x2 = tgt.x;
                const y2 = tgt.y + 30;
                const mx = (x1 + x2) / 2;
                return (
                  <g key={edge.id} className="pointer-events-auto cursor-pointer" onClick={() => removeEdge(edge.id)}>
                    <path
                      d={`M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`}
                      fill="none"
                      stroke="#3b82f6"
                      strokeWidth="2.2"
                    />
                    <circle cx={mx} cy={(y1 + y2) / 2} r="5" fill="#ef4444" opacity="0.75" />
                  </g>
                );
              })}
            </svg>

            {/* Nodes */}
            {graph.nodes.map((node) => {
              const isSelected = node.id === selectedNodeId;
              const isUnsupported = Boolean(node.data?.unsupported);
              return (
                <div
                  key={node.id}
                  style={{ left: node.x, top: node.y, width: 155 }}
                  onPointerDown={(e) => {
                    if ((e.target as HTMLElement).dataset.port) return;
                    setSelectedNodeId(node.id);
                    const rect = canvasRef.current?.getBoundingClientRect();
                    if (rect) {
                      dragOffset.current = {
                        dx: (e.clientX - rect.left) / zoom - node.x,
                        dy: (e.clientY - rect.top) / zoom - node.y,
                      };
                      setDraggingId(node.id);
                    }
                  }}
                  className={`absolute rounded-lg border p-2 cursor-move shadow-md transition ${
                    isUnsupported
                      ? "bg-red-950/60 border-red-500 text-red-200"
                      : isSelected
                      ? "bg-[#1b2436] border-terminal-accent text-white"
                      : "bg-[#141b29] border-[#334155] text-[#e8eef7]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1 mb-1">
                    <span className="text-[9px] font-mono uppercase text-[#8492a6] truncate">{node.type}</span>
                    {isUnsupported && <AlertTriangle className="w-3 h-3 text-red-400 shrink-0" />}
                  </div>
                  <div className="font-semibold text-[11px] truncate">{node.label}</div>
                  <div className="flex items-center justify-between mt-1.5 pt-1 border-t border-[#1e293b] text-[10px]">
                    <button
                      type="button"
                      data-port="in"
                      onClick={(e) => {
                        e.stopPropagation();
                        if (connectFromId) {
                          connectNodes(connectFromId, node.id);
                          setConnectFromId(null);
                        }
                      }}
                      className={`px-1.5 py-0.5 rounded ${
                        connectFromId && connectFromId !== node.id
                          ? "bg-emerald-500/30 text-emerald-300 border border-emerald-500/50"
                          : "bg-[#080b11] text-[#8492a6]"
                      }`}
                    >
                      In
                    </button>
                    <button
                      type="button"
                      data-port="out"
                      onClick={(e) => {
                        e.stopPropagation();
                        setConnectFromId(connectFromId === node.id ? null : node.id);
                      }}
                      className={`px-1.5 py-0.5 rounded flex items-center gap-0.5 ${
                        connectFromId === node.id
                          ? "bg-amber-500/30 text-amber-300 border border-amber-500/50"
                          : "bg-[#080b11] text-[#8492a6]"
                      }`}
                    >
                      <Link2 className="w-2.5 h-2.5" />
                      Out
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* RIGHT: Selected Node Properties & Risk Estimate */}
      <div className="lg:col-span-3 bg-[#141b29] border border-[#1e293b] rounded-xl p-3 space-y-3 max-h-[540px] overflow-y-auto">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#8492a6]">
            Node Properties
          </span>
          {selectedNode && (
            <button
              type="button"
              onClick={() => deleteNode(selectedNode.id)}
              className="p-1 rounded bg-red-500/15 text-red-400 hover:bg-red-500/25"
              title="Delete Selected Node"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        {!selectedNode ? (
          <div className="text-[#8492a6] py-8 text-center">Select a node on the canvas to configure parameters.</div>
        ) : (
          <div className="space-y-2.5">
            <div>
              <label className="block text-[#8492a6] mb-1">Node Label</label>
              <input
                value={selectedNode.label}
                onChange={(e) => updateSelectedNode({ label: e.target.value })}
                className="w-full px-2.5 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white"
              />
            </div>

            {selectedNode.type === "instrument" && (
              <div>
                <label className="block text-[#8492a6] mb-1">Instrument</label>
                <select
                  value={selectedNode.data.symbol || "BTC-USD"}
                  onChange={(e) => updateSelectedNode({ label: e.target.value }, { symbol: e.target.value })}
                  className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white"
                >
                  {(instruments.length ? instruments : [{ symbol: "BTC-USD" }, { symbol: "GOLD-MCX" }, { symbol: "NIFTY50" }]).map((i) => (
                    <option key={i.symbol} value={i.symbol}>{i.symbol}</option>
                  ))}
                </select>
              </div>
            )}

            {(selectedNode.type === "timeframe" || selectedNode.type === "htf_filter") && (
              <div>
                <label className="block text-[#8492a6] mb-1">Timeframe</label>
                <select
                  value={selectedNode.data.timeframe || "15m"}
                  onChange={(e) => updateSelectedNode({}, { timeframe: e.target.value })}
                  className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white"
                >
                  {["1m", "5m", "15m", "1h", "4h", "1d"].map((tf) => (
                    <option key={tf} value={tf}>{tf}</option>
                  ))}
                </select>
              </div>
            )}

            {(selectedNode.type === "indicator" || selectedNode.type === "price_condition" || selectedNode.type === "volume_condition") && (
              <>
                {selectedNode.data.period !== undefined && (
                  <div>
                    <label className="block text-[#8492a6] mb-1">Period</label>
                    <input
                      type="number"
                      value={selectedNode.data.period}
                      onChange={(e) => updateSelectedNode({}, { period: Number(e.target.value) })}
                      className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono"
                    />
                  </div>
                )}
                <div>
                  <label className="block text-[#8492a6] mb-1">Left Operand</label>
                  <select
                    value={selectedNode.data.left || "close"}
                    onChange={(e) => updateSelectedNode({}, { left: e.target.value })}
                    className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono"
                  >
                    {SUPPORTED_OPERANDS.map((op) => (
                      <option key={op} value={op}>{op}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[#8492a6] mb-1">Operator</label>
                  <select
                    value={selectedNode.data.op || ">"}
                    onChange={(e) => updateSelectedNode({}, { op: e.target.value })}
                    className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono"
                  >
                    {VALID_OPERATORS.map((op) => (
                      <option key={op} value={op}>{op}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[#8492a6] mb-1">Right Operand / Value</label>
                  <input
                    value={String(selectedNode.data.right ?? "")}
                    onChange={(e) => {
                      const raw = e.target.value;
                      const num = Number(raw);
                      updateSelectedNode({}, { right: raw !== "" && !Number.isNaN(num) ? num : raw });
                    }}
                    className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono"
                  />
                </div>
              </>
            )}

            {(selectedNode.type === "and" || selectedNode.type === "or" || selectedNode.type === "condition_group" || selectedNode.type === "htf_filter") && (
              <div>
                <label className="block text-[#8492a6] mb-1">Logic Operator</label>
                <select
                  value={selectedNode.data.logic || (selectedNode.type === "or" ? "OR" : "AND")}
                  onChange={(e) => updateSelectedNode({}, { logic: e.target.value })}
                  className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white"
                >
                  <option value="AND">AND</option>
                  <option value="OR">OR</option>
                </select>
              </div>
            )}

            {(selectedNode.type === "stop_loss" || selectedNode.type === "take_profit" || selectedNode.type === "trailing_stop") && (
              <div>
                <label className="block text-[#8492a6] mb-1">Value (%)</label>
                <input
                  type="number"
                  step="0.1"
                  value={selectedNode.data.value ?? 1.5}
                  onChange={(e) => updateSelectedNode({}, { value: Number(e.target.value) })}
                  className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono"
                />
              </div>
            )}

            {selectedNode.type === "position_sizing" && (
              <div className="space-y-2">
                <div>
                  <label className="block text-[#8492a6] mb-1">Risk Per Trade (%)</label>
                  <input
                    type="number"
                    step="0.1"
                    value={selectedNode.data.risk_per_trade_pct ?? 1.0}
                    onChange={(e) => updateSelectedNode({}, { risk_per_trade_pct: Number(e.target.value) })}
                    className="w-full px-2 py-1.5 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="block text-[#8492a6] mb-1">Max Open Pos</label>
                    <input
                      type="number"
                      value={selectedNode.data.max_open_positions ?? 5}
                      onChange={(e) => updateSelectedNode({}, { max_open_positions: Number(e.target.value) })}
                      className="w-full px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-[#8492a6] mb-1">Max Daily Trades</label>
                    <input
                      type="number"
                      value={selectedNode.data.max_daily_trades ?? 20}
                      onChange={(e) => updateSelectedNode({}, { max_daily_trades: Number(e.target.value) })}
                      className="w-full px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono"
                    />
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        <div className="pt-2 border-t border-[#1e293b] text-[11px] space-y-1">
          <div className="text-[#8492a6]">Est. Monetary Risk / Trade</div>
          <div className="font-mono font-bold text-amber-300">${estRiskUsd} (on ${accountBalance.toLocaleString()})</div>
        </div>
      </div>
    </div>
  );
}
