"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  createChart,
  ColorType,
  IChartApi,
  ISeriesApi,
  CandlestickData,
  HistogramData,
  LineData,
  Time,
  IPriceLine,
  PriceScaleMode,
} from "lightweight-charts";
import {
  Maximize2,
  Minimize2,
  MousePointer,
  Minus,
  TrendingUp,
  ArrowUpRight,
  GitCommitHorizontal,
  Ruler,
  Trash2,
  SlidersHorizontal,
  RotateCcw,
  Activity,
} from "lucide-react";
import { api } from "@/lib/api";
import { Candle, Instrument, MarketTick, Order, Position } from "@/types/trading";
import {
  calcBollingerBands,
  calcEMA,
  calcMACD,
  calcRSI,
  calcSMA,
  calcVWAP,
} from "@/lib/indicators";
import dynamic from "next/dynamic";
import ChartDrawingLayer, { DrawingItem, DrawingTool } from "@/components/ChartDrawingLayer";

const OrderFlowFootprintView = dynamic(() => import("@/components/OrderFlowFootprintView"), {
  ssr: false,
  loading: () => (
    <div className="flex-1 flex items-center justify-center bg-[#090d14] text-xs text-[#8492a6]">
      Loading Footprint &amp; Order Book...
    </div>
  ),
});

const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"] as const;
const TF_SECONDS: Record<string, number> = {
  "1m": 60,
  "5m": 300,
  "15m": 900,
  "1h": 3600,
  "4h": 14400,
  "1d": 86400,
};

type ChartType = "candles" | "hollow" | "line" | "area";

interface IndicatorConfig {
  ema9: boolean;
  ema21: boolean;
  sma50: boolean;
  bb: boolean;
  vwap: boolean;
  oscillator: "none" | "rsi" | "macd";
}

interface Props {
  instrument: Instrument;
  latestTick: MarketTick | null;
  activePosition: Position | null;
  pendingOrders?: Order[];
  botSignals?: any[];
  hideSymbolHeader?: boolean;
}

export default function CandlestickChart({
  instrument,
  latestTick,
  activePosition,
  pendingOrders = [],
  botSignals = [],
  hideSymbolHeader = false,
}: Props) {
  const wrapperRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const oscContainerRef = useRef<HTMLDivElement>(null);

  const chartRef = useRef<IChartApi | null>(null);
  const oscChartRef = useRef<IChartApi | null>(null);
  const mainSeriesRef = useRef<ISeriesApi<any> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const overlaySeriesRef = useRef<ISeriesApi<any>[]>([]);
  const priceLinesRef = useRef<IPriceLine[]>([]);
  const bidAskLinesRef = useRef<IPriceLine[]>([]);

  const candlesDataRef = useRef<Candle[]>([]);
  const lastCandleRef = useRef<CandlestickData<Time> | null>(null);
  const loadedKeyRef = useRef<string>("");

  const [timeframe, setTimeframe] = useState<string>("1m");
  const [viewMode, setViewMode] = useState<"chart" | "footprint">("chart");
  const [chartType, setChartType] = useState<ChartType>("candles");
  const [isLogScale, setIsLogScale] = useState(false);
  const [showBidAsk, setShowBidAsk] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [showIndicatorsMenu, setShowIndicatorsMenu] = useState(false);
  const [indicators, setIndicators] = useState<IndicatorConfig>({
    ema9: true,
    ema21: false,
    sma50: false,
    bb: false,
    vwap: false,
    oscillator: "none",
  });

  const [drawingTool, setDrawingTool] = useState<DrawingTool>("cursor");
  const [drawings, setDrawings] = useState<DrawingItem[]>([]);
  const [chartReady, setChartReady] = useState(false);
  const [candlesVersion, setCandlesVersion] = useState(0);
  const [loading, setLoading] = useState<boolean>(true);
  const lastLegendTickAtRef = useRef<number>(0);
  const [legend, setLegend] = useState<{
    o: number;
    h: number;
    l: number;
    c: number;
  } | null>(null);

  // Load persisted drawings per symbol
  useEffect(() => {
    try {
      const raw = localStorage.getItem(`apexpaper_drawings_${instrument.symbol}`);
      setDrawings(raw ? JSON.parse(raw) : []);
    } catch {
      setDrawings([]);
    }
  }, [instrument.symbol]);

  const handleDrawingsChange = (next: DrawingItem[]) => {
    setDrawings(next);
    try {
      localStorage.setItem(`apexpaper_drawings_${instrument.symbol}`, JSON.stringify(next));
    } catch {
      // ignore storage quota errors
    }
  };

  // Fullscreen handling (native Fullscreen API + CSS fallback)
  useEffect(() => {
    const onFsChange = () => {
      const active = document.fullscreenElement === wrapperRef.current;
      setIsFullscreen(active);
      setTimeout(() => {
        chartRef.current?.timeScale().fitContent();
      }, 60);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isFullscreen && !document.fullscreenElement) {
        setIsFullscreen(false);
      }
    };
    document.addEventListener("fullscreenchange", onFsChange);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("fullscreenchange", onFsChange);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [isFullscreen]);

  const toggleFullscreen = async () => {
    const el = wrapperRef.current;
    if (!el) return;
    try {
      if (!document.fullscreenElement && !isFullscreen) {
        if (el.requestFullscreen) {
          await el.requestFullscreen();
          setIsFullscreen(true);
        } else {
          setIsFullscreen(true);
        }
      } else if (document.fullscreenElement) {
        await document.exitFullscreen();
        setIsFullscreen(false);
      } else {
        setIsFullscreen(false);
      }
    } catch {
      setIsFullscreen((prev) => !prev);
    }
  };

  // Initialize main chart instance & rebuild main series when chartType changes
  useEffect(() => {
    if (!containerRef.current) return;
    const chart = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#111622" },
        textColor: "#8492A6",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "#1A2233" },
        horzLines: { color: "#1A2233" },
      },
      crosshair: {
        vertLine: { color: "#3B82F6", width: 1, style: 2 },
        horzLine: { color: "#3B82F6", width: 1, style: 2 },
      },
      rightPriceScale: {
        borderColor: "#1F293D",
        mode: isLogScale ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
      },
      timeScale: {
        borderColor: "#1F293D",
        timeVisible: true,
        secondsVisible: false,
      },
      autoSize: true,
    });

    let mainSeries: ISeriesApi<any>;
    if (chartType === "candles" || chartType === "hollow") {
      mainSeries = chart.addCandlestickSeries({
        upColor: chartType === "hollow" ? "transparent" : "#10B981",
        downColor: "#EF4444",
        borderVisible: chartType === "hollow",
        borderUpColor: "#10B981",
        borderDownColor: "#EF4444",
        wickUpColor: "#10B981",
        wickDownColor: "#EF4444",
      });
    } else if (chartType === "line") {
      mainSeries = chart.addLineSeries({
        color: "#3B82F6",
        lineWidth: 2,
      });
    } else {
      mainSeries = chart.addAreaSeries({
        lineColor: "#3B82F6",
        topColor: "rgba(59, 130, 246, 0.28)",
        bottomColor: "rgba(59, 130, 246, 0.02)",
        lineWidth: 2,
      });
    }

    const volumeSeries = chart.addHistogramSeries({
      priceFormat: { type: "volume" },
      priceScaleId: "",
    });
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.84, bottom: 0 },
    });

    chart.subscribeCrosshairMove((param) => {
      if (!param.time || !param.seriesData) return;
      const d = param.seriesData.get(mainSeries) as any;
      if (d) {
        if ("open" in d) {
          setLegend({ o: d.open, h: d.high, l: d.low, c: d.close });
        } else if ("value" in d) {
          setLegend({ o: d.value, h: d.value, l: d.value, c: d.value });
        }
      }
    });

    chartRef.current = chart;
    mainSeriesRef.current = mainSeries;
    volumeSeriesRef.current = volumeSeries;
    overlaySeriesRef.current = [];
    priceLinesRef.current = [];
    bidAskLinesRef.current = [];
    setChartReady((c) => !c);

    const ro = new ResizeObserver(() => {
      const el = containerRef.current;
      if (el && el.clientWidth > 0 && el.clientHeight > 50) {
        chart.resize(el.clientWidth, el.clientHeight);
      }
    });
    ro.observe(containerRef.current);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
      mainSeriesRef.current = null;
      volumeSeriesRef.current = null;
      overlaySeriesRef.current = [];
      priceLinesRef.current = [];
      bidAskLinesRef.current = [];
    };
  }, [chartType]);

  // Apply Log Scale option dynamically
  useEffect(() => {
    chartRef.current?.priceScale("right").applyOptions({
      mode: isLogScale ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
    });
  }, [isLogScale]);

  // Helper to populate main series + overlay indicators from candlesDataRef
  const renderSeriesAndIndicators = () => {
    const chart = chartRef.current;
    const mainSeries = mainSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    const rows = candlesDataRef.current;
    if (!chart || !mainSeries || !volumeSeries || rows.length === 0) return;

    mainSeries.applyOptions({
      priceFormat: {
        type: "price",
        precision: instrument.price_precision,
        minMove: instrument.tick_size,
      },
    });

    if (chartType === "candles" || chartType === "hollow") {
      const candles: CandlestickData<Time>[] = rows.map((r) => ({
        time: r.time as Time,
        open: r.open,
        high: r.high,
        low: r.low,
        close: r.close,
      }));
      mainSeries.setData(candles);
      const last = candles[candles.length - 1];
      lastCandleRef.current = last;
      setLegend({ o: last.open, h: last.high, l: last.low, c: last.close });
    } else {
      const lineData: LineData<Time>[] = rows.map((r) => ({
        time: r.time as Time,
        value: r.close,
      }));
      mainSeries.setData(lineData);
      const last = rows[rows.length - 1];
      lastCandleRef.current = {
        time: last.time as Time,
        open: last.open,
        high: last.high,
        low: last.low,
        close: last.close,
      };
      setLegend({ o: last.open, h: last.high, l: last.low, c: last.close });
    }

    const vols: HistogramData<Time>[] = rows.map((r) => ({
      time: r.time as Time,
      value: r.volume,
      color: r.close >= r.open ? "rgba(16, 185, 129, 0.25)" : "rgba(239, 68, 68, 0.25)",
    }));
    volumeSeries.setData(vols);

    // Clear old overlay indicator series
    for (const s of overlaySeriesRef.current) {
      try {
        chart.removeSeries(s);
      } catch {
        // ignore
      }
    }
    overlaySeriesRef.current = [];

    const addLineOverlay = (pts: { time: number; value: number }[], color: string) => {
      if (pts.length === 0) return;
      const s = chart.addLineSeries({
        color,
        lineWidth: 1,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      s.setData(pts.map((p) => ({ time: p.time as Time, value: p.value })));
      overlaySeriesRef.current.push(s);
    };

    if (indicators.ema9) addLineOverlay(calcEMA(rows, 9), "#38BDF8");
    if (indicators.ema21) addLineOverlay(calcEMA(rows, 21), "#A855F7");
    if (indicators.sma50) addLineOverlay(calcSMA(rows, 50), "#F59E0B");
    if (indicators.vwap) addLineOverlay(calcVWAP(rows), "#EC4899");
    if (indicators.bb) {
      const bb = calcBollingerBands(rows, 20, 2);
      addLineOverlay(bb.map((b) => ({ time: b.time, value: b.upper })), "rgba(148, 163, 184, 0.6)");
      addLineOverlay(bb.map((b) => ({ time: b.time, value: b.lower })), "rgba(148, 163, 184, 0.6)");
    }
  };

  // Load historical candles when symbol / timeframe / chartType changes
  useEffect(() => {
    let cancelled = false;
    const targetKey = `${instrument.symbol}:${timeframe}`;
    loadedKeyRef.current = "";
    lastCandleRef.current = null;
    candlesDataRef.current = [];
    setLoading(true);
    api
      .getCandles(instrument.symbol, timeframe, 240)
      .then((rows: Candle[]) => {
        if (cancelled) return;
        candlesDataRef.current = rows;
        loadedKeyRef.current = targetKey;
        renderSeriesAndIndicators();
        setCandlesVersion((v) => v + 1);
        const refit = () => {
          const el = containerRef.current;
          if (el && el.clientWidth > 0 && el.clientHeight > 50) {
            chartRef.current?.resize(el.clientWidth, el.clientHeight);
          }
          chartRef.current?.timeScale().fitContent();
        };
        requestAnimationFrame(refit);
        setTimeout(refit, 120);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [instrument.symbol, instrument.price_precision, instrument.tick_size, timeframe, chartType]);

  // Re-render overlays when indicator toggles change
  useEffect(() => {
    if (candlesDataRef.current.length > 0) {
      renderSeriesAndIndicators();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [indicators]);

  // Lower Oscillator Pane (RSI or MACD)
  useEffect(() => {
    if (indicators.oscillator === "none" || !oscContainerRef.current) {
      if (oscChartRef.current) {
        oscChartRef.current.remove();
        oscChartRef.current = null;
      }
      return;
    }

    const oscChart = createChart(oscContainerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#0E131E" },
        textColor: "#8492A6",
        fontSize: 10,
      },
      grid: {
        vertLines: { color: "#1A2233" },
        horzLines: { color: "#1A2233" },
      },
      rightPriceScale: { borderColor: "#1F293D" },
      timeScale: { borderColor: "#1F293D", timeVisible: true },
      autoSize: true,
    });
    oscChartRef.current = oscChart;

    const rows = candlesDataRef.current;
    if (indicators.oscillator === "rsi") {
      const rsiSeries = oscChart.addLineSeries({ color: "#A855F7", lineWidth: 2 });
      const pts = calcRSI(rows, 14);
      rsiSeries.setData(pts.map((p) => ({ time: p.time as Time, value: p.value })));
      rsiSeries.createPriceLine({ price: 70, color: "#EF4444", lineWidth: 1, lineStyle: 2, axisLabelVisible: false });
      rsiSeries.createPriceLine({ price: 30, color: "#10B981", lineWidth: 1, lineStyle: 2, axisLabelVisible: false });
    } else if (indicators.oscillator === "macd") {
      const pts = calcMACD(rows);
      const hist = oscChart.addHistogramSeries({ priceLineVisible: false });
      hist.setData(
        pts.map((p) => ({
          time: p.time as Time,
          value: p.histogram,
          color: p.histogram >= 0 ? "rgba(16, 185, 129, 0.5)" : "rgba(239, 68, 68, 0.5)",
        }))
      );
      const macdLine = oscChart.addLineSeries({ color: "#3B82F6", lineWidth: 2, priceLineVisible: false });
      macdLine.setData(pts.map((p) => ({ time: p.time as Time, value: p.macd })));
      const sigLine = oscChart.addLineSeries({ color: "#F59E0B", lineWidth: 2, priceLineVisible: false });
      sigLine.setData(pts.map((p) => ({ time: p.time as Time, value: p.signal })));
    }
    oscChart.timeScale().fitContent();

    const syncMainToOsc = (range: any) => {
      if (range) {
        try {
          oscChart.timeScale().setVisibleLogicalRange(range);
        } catch {
          // ignore
        }
      }
    };
    const mainChart = chartRef.current;
    mainChart?.timeScale().subscribeVisibleLogicalRangeChange(syncMainToOsc);

    return () => {
      mainChart?.timeScale().unsubscribeVisibleLogicalRangeChange(syncMainToOsc);
      oscChart.remove();
      oscChartRef.current = null;
    };
  }, [indicators.oscillator, instrument.symbol, timeframe, candlesVersion, chartType]);

  // Update live candle & Bid/Ask lines on every incoming tick
  useEffect(() => {
    if (
      !latestTick ||
      !mainSeriesRef.current ||
      latestTick.symbol !== instrument.symbol ||
      loadedKeyRef.current !== `${instrument.symbol}:${timeframe}`
    ) {
      return;
    }
    const step = TF_SECONDS[timeframe] || 60;
    const ts = Math.floor(latestTick.timestamp_ms / 1000);
    const bucket = (ts - (ts % step)) as Time;
    const prev = lastCandleRef.current;

    if (!prev || Number(bucket) > Number(prev.time)) {
      const next: CandlestickData<Time> = {
        time: bucket,
        open: latestTick.price,
        high: latestTick.price,
        low: latestTick.price,
        close: latestTick.price,
      };
      lastCandleRef.current = next;
      if (chartType === "candles" || chartType === "hollow") {
        mainSeriesRef.current.update(next);
      } else {
        mainSeriesRef.current.update({ time: bucket, value: latestTick.price });
      }
      const nowMs = Date.now();
      if (nowMs - lastLegendTickAtRef.current >= 150) {
        lastLegendTickAtRef.current = nowMs;
        setLegend({ o: next.open, h: next.high, l: next.low, c: next.close });
      }
    } else if (Number(bucket) === Number(prev.time)) {
      const updated: CandlestickData<Time> = {
        time: bucket,
        open: prev.open,
        high: Math.max(prev.high, latestTick.price),
        low: Math.min(prev.low, latestTick.price),
        close: latestTick.price,
      };
      lastCandleRef.current = updated;
      if (chartType === "candles" || chartType === "hollow") {
        mainSeriesRef.current.update(updated);
      } else {
        mainSeriesRef.current.update({ time: bucket, value: latestTick.price });
      }
      const nowMs = Date.now();
      if (nowMs - lastLegendTickAtRef.current >= 150) {
        lastLegendTickAtRef.current = nowMs;
        setLegend({ o: updated.open, h: updated.high, l: updated.low, c: updated.close });
      }
    }

    // Update Bid / Ask price lines in place without remove+create churn
    if (showBidAsk && latestTick.bid > 0 && latestTick.ask > 0) {
      if (bidAskLinesRef.current.length === 2) {
        bidAskLinesRef.current[0].applyOptions({ price: latestTick.ask });
        bidAskLinesRef.current[1].applyOptions({ price: latestTick.bid });
      } else {
        for (const l of bidAskLinesRef.current) {
          mainSeriesRef.current.removePriceLine(l);
        }
        bidAskLinesRef.current = [
          mainSeriesRef.current.createPriceLine({
            price: latestTick.ask,
            color: "rgba(16, 185, 129, 0.55)",
            lineWidth: 1,
            lineStyle: 3,
            axisLabelVisible: false,
            title: "Ask",
          }),
          mainSeriesRef.current.createPriceLine({
            price: latestTick.bid,
            color: "rgba(239, 68, 68, 0.55)",
            lineWidth: 1,
            lineStyle: 3,
            axisLabelVisible: false,
            title: "Bid",
          }),
        ];
      }
    } else if (bidAskLinesRef.current.length > 0) {
      for (const l of bidAskLinesRef.current) {
        mainSeriesRef.current.removePriceLine(l);
      }
      bidAskLinesRef.current = [];
    }
  }, [latestTick, instrument.symbol, timeframe, chartType, showBidAsk]);

  // Draw Entry / SL / TP / Trailing SL / Pending Orders price lines
  useEffect(() => {
    const series = mainSeriesRef.current;
    if (!series) return;
    for (const line of priceLinesRef.current) {
      series.removePriceLine(line);
    }
    priceLinesRef.current = [];

    if (activePosition && activePosition.symbol === instrument.symbol) {
      priceLinesRef.current.push(
        series.createPriceLine({
          price: activePosition.avg_entry_price,
          color: "#3B82F6",
          lineWidth: 1,
          lineStyle: 2,
          axisLabelVisible: true,
          title: `${activePosition.side} Entry`,
        })
      );
      if (activePosition.stop_loss) {
        priceLinesRef.current.push(
          series.createPriceLine({
            price: activePosition.stop_loss,
            color: "#EF4444",
            lineWidth: 1,
            lineStyle: 2,
            axisLabelVisible: true,
            title: "SL",
          })
        );
      }
      if (activePosition.take_profit) {
        priceLinesRef.current.push(
          series.createPriceLine({
            price: activePosition.take_profit,
            color: "#10B981",
            lineWidth: 1,
            lineStyle: 2,
            axisLabelVisible: true,
            title: "TP",
          })
        );
      }
      if (activePosition.trailing_stop_price) {
        priceLinesRef.current.push(
          series.createPriceLine({
            price: activePosition.trailing_stop_price,
            color: "#F59E0B",
            lineWidth: 1,
            lineStyle: 3,
            axisLabelVisible: true,
            title: "Trail SL",
          })
        );
      }
    }

    for (const ord of pendingOrders) {
      if (ord.symbol !== instrument.symbol) continue;
      const ordPrice = ord.limit_price ?? ord.stop_price;
      if (!ordPrice) continue;
      priceLinesRef.current.push(
        series.createPriceLine({
          price: ordPrice,
          color: ord.side === "BUY" ? "#10B981" : "#EF4444",
          lineWidth: 1,
          lineStyle: 1,
          axisLabelVisible: true,
          title: `${ord.side} ${ord.order_type}`,
        })
      );
    }

    // Plot ApexPilot Bot BUY/SELL markers on chart
    try {
      const symSignals = (botSignals || [])
        .filter((s) => s.symbol === instrument.symbol && s.bar_time > 0)
        .sort((a, b) => a.bar_time - b.bar_time)
        .map((s) => ({
          time: s.bar_time as Time,
          position: s.side === "BUY" ? ("belowBar" as const) : ("aboveBar" as const),
          color: s.side === "BUY" ? "#10B981" : "#EF4444",
          shape: s.side === "BUY" ? ("arrowUp" as const) : ("arrowDown" as const),
          text: `${s.bot_name}: ${s.side} (${s.timeframe})`,
        }));
      series.setMarkers(symSignals);
    } catch {
      // ignore if series does not support markers
    }
  }, [activePosition, pendingOrders, botSignals, instrument.symbol, chartType, chartReady]);

  const prec = instrument.price_precision;
  const price = latestTick?.price ?? legend?.c ?? 0;
  const chg = latestTick?.change_24h_pct ?? 0;

  return (
    <div
      ref={wrapperRef}
      className={`flex flex-col bg-terminal-panel border border-terminal-border overflow-hidden ${
        isFullscreen ? "fixed inset-0 z-50 rounded-none h-screen w-screen" : "h-full rounded-lg"
      }`}
    >
      {/* Top Chart Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 border-b border-terminal-border bg-terminal-card/50">
        {!hideSymbolHeader && (
        <div className="flex items-center gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-sm text-white">{instrument.symbol}</span>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-terminal-bg border border-terminal-border text-terminal-muted">
                {instrument.exchange}
              </span>
              <span
                title={latestTick?.source_note || "Market feed status"}
                className={`text-[9px] px-1.5 py-0.5 rounded font-mono font-semibold ${
                  latestTick?.feed_status === "LIVE"
                    ? "bg-emerald-500/15 text-terminal-bull"
                    : latestTick?.feed_status === "DERIVED"
                    ? "bg-amber-500/15 text-amber-400"
                    : latestTick?.feed_status === "DELAYED"
                    ? "bg-blue-500/15 text-blue-400"
                    : latestTick?.feed_status === "MARKET CLOSED"
                    ? "bg-slate-500/20 text-slate-300"
                    : "bg-red-500/15 text-terminal-bear"
                }`}
              >
                {latestTick ? (latestTick.feed_status || (latestTick.is_live ? "LIVE" : "STALE")) : "DISCONNECTED"}
              </span>
            </div>
          </div>

          <div className="flex items-baseline gap-2 font-mono">
            <span className="text-sm font-bold text-white">
              {price > 0 ? price.toFixed(prec) : "—"}
            </span>
            <span className={`text-xs font-medium ${chg >= 0 ? "text-terminal-bull" : "text-terminal-bear"}`}>
              {chg >= 0 ? "+" : ""}
              {chg.toFixed(2)}%
            </span>
          </div>

          {legend && (
            <div className="hidden xl:flex items-center gap-2.5 text-[11px] font-mono text-terminal-muted">
              <span>O <b className="text-terminal-text">{legend.o.toFixed(prec)}</b></span>
              <span>H <b className="text-terminal-bull">{legend.h.toFixed(prec)}</b></span>
              <span>L <b className="text-terminal-bear">{legend.l.toFixed(prec)}</b></span>
              <span>C <b className="text-terminal-text">{legend.c.toFixed(prec)}</b></span>
            </div>
          )}
        </div>
        )}

        <div className="flex flex-wrap items-center gap-1.5">
          {/* View Mode: Price Chart vs Order Flow Footprint */}
          <div className="flex items-center gap-0.5 bg-terminal-bg p-0.5 rounded border border-terminal-border">
            <button
              type="button"
              onClick={() => setViewMode("chart")}
              className={`px-2 py-0.5 text-[11px] font-medium rounded transition ${
                viewMode === "chart"
                  ? "bg-[#1b2436] text-white font-semibold"
                  : "text-terminal-muted hover:text-white"
              }`}
            >
              Chart
            </button>
            <button
              type="button"
              onClick={() => setViewMode("footprint")}
              className={`px-2 py-0.5 text-[11px] font-medium rounded transition inline-flex items-center gap-1 ${
                viewMode === "footprint"
                  ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 font-semibold"
                  : "text-terminal-muted hover:text-white"
              }`}
              title="Candle Footprint (Buy/Sell Order Flow & L2 Liquidity)"
            >
              <Activity className="w-3 h-3" />
              Footprint
            </button>
          </div>

          {/* Timeframes */}
          <div className="flex items-center gap-0.5 bg-terminal-bg p-0.5 rounded border border-terminal-border">
            {TIMEFRAMES.map((tf) => (
              <button
                key={tf}
                onClick={() => setTimeframe(tf)}
                className={`px-1.5 py-0.5 text-[11px] font-mono rounded transition ${
                  timeframe === tf
                    ? "bg-terminal-accent text-white font-semibold"
                    : "text-terminal-muted hover:text-white"
                }`}
              >
                {tf}
              </button>
            ))}
          </div>

          {/* Chart Type */}
          <select
            value={chartType}
            onChange={(e) => setChartType(e.target.value as ChartType)}
            className="px-2 py-1 text-[11px] rounded bg-terminal-bg border border-terminal-border text-terminal-text focus:outline-none"
            title="Chart Type"
          >
            <option value="candles">Candles</option>
            <option value="hollow">Hollow</option>
            <option value="line">Line</option>
            <option value="area">Area</option>
          </select>

          {/* Indicators Dropdown */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setShowIndicatorsMenu((v) => !v)}
              className="inline-flex items-center gap-1 px-2 py-1 text-[11px] rounded bg-terminal-bg border border-terminal-border text-terminal-text hover:border-terminal-accent"
            >
              <SlidersHorizontal className="w-3 h-3 text-terminal-accent" />
              <span>Indicators</span>
            </button>
            {showIndicatorsMenu && (
              <div className="absolute right-0 mt-1 w-48 z-30 bg-terminal-card border border-terminal-border rounded-lg shadow-xl p-2 space-y-1.5 text-xs">
                <div className="text-[10px] uppercase text-terminal-muted font-semibold px-1">
                  Overlays
                </div>
                {(
                  [
                    { key: "ema9", label: "EMA 9 (Cyan)" },
                    { key: "ema21", label: "EMA 21 (Purple)" },
                    { key: "sma50", label: "SMA 50 (Amber)" },
                    { key: "bb", label: "Bollinger Bands (20,2)" },
                    { key: "vwap", label: "VWAP (Pink)" },
                  ] as const
                ).map((ind) => (
                  <label key={ind.key} className="flex items-center gap-2 px-1 py-0.5 cursor-pointer hover:bg-terminal-hover rounded">
                    <input
                      type="checkbox"
                      checked={indicators[ind.key]}
                      onChange={(e) =>
                        setIndicators((prev) => ({ ...prev, [ind.key]: e.target.checked }))
                      }
                    />
                    <span>{ind.label}</span>
                  </label>
                ))}
                <div className="pt-1 border-t border-terminal-border text-[10px] uppercase text-terminal-muted font-semibold px-1">
                  Oscillator Pane
                </div>
                <select
                  value={indicators.oscillator}
                  onChange={(e) =>
                    setIndicators((prev) => ({
                      ...prev,
                      oscillator: e.target.value as IndicatorConfig["oscillator"],
                    }))
                  }
                  className="w-full px-2 py-1 text-xs rounded bg-terminal-bg border border-terminal-border text-white"
                >
                  <option value="none">None</option>
                  <option value="rsi">RSI (14)</option>
                  <option value="macd">MACD (12,26,9)</option>
                </select>
              </div>
            )}
          </div>

          {/* Scale / Bid-Ask / Fit / Fullscreen */}
          <button
            type="button"
            onClick={() => setIsLogScale((v) => !v)}
            className={`px-1.5 py-1 text-[10px] font-mono rounded border ${
              isLogScale
                ? "bg-terminal-accent/20 border-terminal-accent text-terminal-accent"
                : "bg-terminal-bg border-terminal-border text-terminal-muted hover:text-white"
            }`}
            title="Toggle Logarithmic Scale"
          >
            LOG
          </button>
          <button
            type="button"
            onClick={() => setShowBidAsk((v) => !v)}
            className={`px-1.5 py-1 text-[10px] font-mono rounded border ${
              showBidAsk
                ? "bg-terminal-accent/20 border-terminal-accent text-terminal-accent"
                : "bg-terminal-bg border-terminal-border text-terminal-muted hover:text-white"
            }`}
            title="Toggle Bid/Ask Lines"
          >
            B/A
          </button>
          <button
            type="button"
            onClick={() => chartRef.current?.timeScale().fitContent()}
            className="p-1 rounded bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title="Reset Zoom / Fit Chart"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={toggleFullscreen}
            className="p-1 rounded bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title={isFullscreen ? "Exit Fullscreen (Esc)" : "Fullscreen Chart"}
          >
            {isFullscreen ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>

      {viewMode === "footprint" && (
        <OrderFlowFootprintView
          symbol={instrument.symbol}
          timeframe={timeframe}
          latestTick={latestTick}
        />
      )}

      {/* Main Chart Body: Left Drawing Rail + Canvas + Optional Oscillator Pane */}
      <div className={viewMode === "footprint" ? "hidden" : "flex-1 flex min-h-0"}>
        {/* Left Drawing Toolbar */}
        <div className="w-9 shrink-0 bg-terminal-bg border-r border-terminal-border flex flex-col items-center py-2 gap-1.5">
          {(
            [
              { id: "cursor", icon: MousePointer, title: "Crosshair / Cursor" },
              { id: "hline", icon: Minus, title: "Horizontal Line" },
              { id: "trendline", icon: TrendingUp, title: "Trendline (2 clicks)" },
              { id: "ray", icon: ArrowUpRight, title: "Ray (2 clicks)" },
              { id: "fib", icon: GitCommitHorizontal, title: "Fibonacci Retracement (2 clicks)" },
              { id: "measure", icon: Ruler, title: "Price & % Range Measure (2 clicks)" },
            ] as const
          ).map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setDrawingTool(t.id)}
                title={t.title}
                className={`p-1.5 rounded transition ${
                  drawingTool === t.id
                    ? "bg-terminal-accent text-white"
                    : "text-terminal-muted hover:text-white hover:bg-terminal-hover"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
              </button>
            );
          })}
          <div className="w-5 border-t border-terminal-border my-1" />
          <button
            type="button"
            onClick={() => handleDrawingsChange([])}
            title="Clear All Drawings"
            className="p-1.5 rounded text-terminal-muted hover:text-terminal-bear hover:bg-terminal-hover transition"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Chart + Oscillator Stack */}
        <div className="flex-1 flex flex-col min-w-0">
          <div className="relative flex-1 min-h-[260px]">
            {loading && (
              <div className="absolute inset-0 z-20 flex items-center justify-center bg-terminal-panel/60 text-xs text-terminal-muted">
                Loading {instrument.symbol} {timeframe} candles...
              </div>
            )}
            <div ref={containerRef} className="absolute inset-0 w-full h-full" />
            <ChartDrawingLayer
              symbol={instrument.symbol}
              tool={drawingTool}
              chart={chartRef.current}
              mainSeries={mainSeriesRef.current}
              pricePrecision={prec}
              drawings={drawings}
              onChangeDrawings={handleDrawingsChange}
              onToolComplete={() => setDrawingTool("cursor")}
            />
          </div>

          {indicators.oscillator !== "none" && (
            <div className="h-28 shrink-0 border-t border-terminal-border relative">
              <div className="absolute top-1 left-2 z-10 text-[10px] font-mono text-terminal-muted uppercase">
                {indicators.oscillator === "rsi" ? "RSI (14)" : "MACD (12, 26, 9)"}
              </div>
              <div ref={oscContainerRef} className="w-full h-full" />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
