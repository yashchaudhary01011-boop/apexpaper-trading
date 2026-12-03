"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { IChartApi, ISeriesApi, Time } from "lightweight-charts";

export type DrawingTool = "cursor" | "hline" | "trendline" | "ray" | "fib" | "measure";

export interface ChartPoint {
  time: number;
  price: number;
}

export interface DrawingItem {
  id: string;
  tool: Exclude<DrawingTool, "cursor">;
  p1: ChartPoint;
  p2?: ChartPoint;
}

interface Props {
  symbol: string;
  tool: DrawingTool;
  chart: IChartApi | null;
  mainSeries: ISeriesApi<any> | null;
  pricePrecision: number;
  drawings: DrawingItem[];
  onChangeDrawings: (next: DrawingItem[]) => void;
  onToolComplete: () => void;
}

const FIB_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];

export default function ChartDrawingLayer({
  tool,
  chart,
  mainSeries,
  pricePrecision,
  drawings,
  onChangeDrawings,
  onToolComplete,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [draft, setDraft] = useState<{ p1: ChartPoint; p2: ChartPoint } | null>(null);

  const toChartPoint = useCallback(
    (clientX: number, clientY: number): ChartPoint | null => {
      if (!chart || !mainSeries || !canvasRef.current) return null;
      const rect = canvasRef.current.getBoundingClientRect();
      const x = clientX - rect.left;
      const y = clientY - rect.top;
      const t = chart.timeScale().coordinateToTime(x);
      const p = mainSeries.coordinateToPrice(y);
      if (t === null || p === null) return null;
      return { time: Number(t), price: Number(p) };
    },
    [chart, mainSeries]
  );

  const render = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas || !chart || !mainSeries) return;
    const parent = canvas.parentElement;
    if (!parent) return;

    const dpr = window.devicePixelRatio || 1;
    const w = parent.clientWidth;
    const h = parent.clientHeight;
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const ts = chart.timeScale();
    const toXY = (pt: ChartPoint) => {
      const x = ts.timeToCoordinate(pt.time as Time);
      const y = mainSeries.priceToCoordinate(pt.price);
      return x !== null && y !== null ? { x, y } : null;
    };

    const drawItem = (item: DrawingItem | { tool: DrawingTool; p1: ChartPoint; p2?: ChartPoint }, isDraft = false) => {
      ctx.save();
      ctx.lineWidth = 1.5;
      ctx.font = "11px JetBrains Mono, monospace";

      if (item.tool === "hline") {
        const y = mainSeries.priceToCoordinate(item.p1.price);
        if (y !== null) {
          ctx.strokeStyle = "#F59E0B";
          ctx.setLineDash([5, 4]);
          ctx.beginPath();
          ctx.moveTo(0, y);
          ctx.lineTo(w, y);
          ctx.stroke();
          ctx.fillStyle = "#F59E0B";
          ctx.fillText(item.p1.price.toFixed(pricePrecision), 8, y - 4);
        }
        ctx.restore();
        return;
      }

      if (!item.p2) {
        ctx.restore();
        return;
      }

      const a = toXY(item.p1);
      const b = toXY(item.p2);
      if (!a || !b) {
        ctx.restore();
        return;
      }

      if (item.tool === "trendline" || item.tool === "ray") {
        ctx.strokeStyle = isDraft ? "#60A5FA" : "#3B82F6";
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        if (item.tool === "ray" && b.x !== a.x) {
          const slope = (b.y - a.y) / (b.x - a.x);
          const targetX = b.x > a.x ? w : 0;
          const targetY = a.y + slope * (targetX - a.x);
          ctx.lineTo(targetX, targetY);
        } else {
          ctx.lineTo(b.x, b.y);
        }
        ctx.stroke();

        ctx.fillStyle = "#3B82F6";
        ctx.beginPath();
        ctx.arc(a.x, a.y, 3, 0, Math.PI * 2);
        ctx.arc(b.x, b.y, 3, 0, Math.PI * 2);
        ctx.fill();
      } else if (item.tool === "fib") {
        const minX = Math.min(a.x, b.x);
        const maxX = Math.max(a.x, b.x, minX + 120);
        const diff = item.p2.price - item.p1.price;
        for (const lvl of FIB_LEVELS) {
          const price = item.p1.price + diff * lvl;
          const y = mainSeries.priceToCoordinate(price);
          if (y === null) continue;
          ctx.strokeStyle = lvl === 0.618 || lvl === 0.5 ? "#F59E0B" : "#64748B";
          ctx.setLineDash(lvl === 0 || lvl === 1 ? [] : [4, 3]);
          ctx.beginPath();
          ctx.moveTo(minX, y);
          ctx.lineTo(maxX, y);
          ctx.stroke();
          ctx.fillStyle = "#CBD5E1";
          ctx.fillText(
            `${(lvl * 100).toFixed(1)}% (${price.toFixed(pricePrecision)})`,
            minX + 4,
            y - 3
          );
        }
      } else if (item.tool === "measure") {
        const x0 = Math.min(a.x, b.x);
        const y0 = Math.min(a.y, b.y);
        const rw = Math.abs(b.x - a.x);
        const rh = Math.abs(b.y - a.y);
        const dp = item.p2.price - item.p1.price;
        const pct = item.p1.price !== 0 ? (dp / item.p1.price) * 100 : 0;
        const isUp = dp >= 0;
        ctx.fillStyle = isUp ? "rgba(16, 185, 129, 0.14)" : "rgba(239, 68, 68, 0.14)";
        ctx.strokeStyle = isUp ? "#10B981" : "#EF4444";
        ctx.fillRect(x0, y0, rw, rh);
        ctx.strokeRect(x0, y0, rw, rh);
        const label = `${dp >= 0 ? "+" : ""}${dp.toFixed(pricePrecision)} (${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%)`;
        ctx.fillStyle = isUp ? "#10B981" : "#EF4444";
        ctx.fillText(label, x0 + 6, y0 + 14);
      }

      ctx.restore();
    };

    for (const d of drawings) drawItem(d);
    if (draft) drawItem({ tool, ...draft }, true);
  }, [chart, mainSeries, drawings, draft, tool, pricePrecision]);

  useEffect(() => {
    render();
  }, [render]);

  useEffect(() => {
    if (!chart) return;
    const handler = () => render();
    chart.timeScale().subscribeVisibleTimeRangeChange(handler);
    const ro = new ResizeObserver(handler);
    if (canvasRef.current?.parentElement) ro.observe(canvasRef.current.parentElement);
    return () => {
      chart.timeScale().unsubscribeVisibleTimeRangeChange(handler);
      ro.disconnect();
    };
  }, [chart, render]);

  const handleClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (tool === "cursor") return;
    const pt = toChartPoint(e.clientX, e.clientY);
    if (!pt) return;

    if (tool === "hline") {
      onChangeDrawings([
        ...drawings,
        { id: `${Date.now()}-${Math.random()}`, tool: "hline", p1: pt },
      ]);
      onToolComplete();
      return;
    }

    if (!draft) {
      setDraft({ p1: pt, p2: pt });
    } else {
      onChangeDrawings([
        ...drawings,
        { id: `${Date.now()}-${Math.random()}`, tool, p1: draft.p1, p2: pt },
      ]);
      setDraft(null);
      onToolComplete();
    }
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!draft) return;
    const pt = toChartPoint(e.clientX, e.clientY);
    if (pt) setDraft({ ...draft, p2: pt });
  };

  return (
    <canvas
      ref={canvasRef}
      onClick={handleClick}
      onMouseMove={handleMouseMove}
      className={`absolute inset-0 z-10 w-full h-full ${
        tool === "cursor" ? "pointer-events-none" : "cursor-crosshair"
      }`}
    />
  );
}
