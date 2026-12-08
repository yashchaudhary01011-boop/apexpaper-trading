export type VisualNodeType =
  | "market"
  | "instrument"
  | "timeframe"
  | "indicator"
  | "price_condition"
  | "volume_condition"
  | "and"
  | "or"
  | "condition_group"
  | "htf_filter"
  | "entry_long"
  | "entry_short"
  | "stop_loss"
  | "take_profit"
  | "trailing_stop"
  | "position_sizing"
  | "exit"
  | "end";

export interface VisualNode {
  id: string;
  type: VisualNodeType;
  label: string;
  x: number;
  y: number;
  data: Record<string, any>;
}

export interface VisualEdge {
  id: string;
  source: string;
  target: string;
}

export interface VisualGraph {
  name: string;
  description: string;
  nodes: VisualNode[];
  edges: VisualEdge[];
}

export const SUPPORTED_OPERANDS = [
  "close",
  "open",
  "high",
  "low",
  "volume",
  "ema_fast",
  "ema_slow",
  "ema_mid",
  "ema_trend",
  "ema_long",
  "sma",
  "rsi",
  "macd",
  "macd_signal",
  "bb_upper",
  "bb_mid",
  "bb_lower",
  "vwap",
  "atr",
  "supertrend",
  "st_dir",
  "resistance",
  "support",
  "pdh",
  "pdl",
  "bull_sweep",
  "bear_sweep",
  "bos_bull",
  "bos_bear",
  "fvg_bull",
  "fvg_bear",
  "ob_bull",
  "ob_bear",
];

export const VALID_OPERATORS = [">", "<", ">=", "<=", "==", "crosses_above", "crosses_below"];

export const NODE_LIBRARY: {
  category: string;
  items: { type: VisualNodeType; label: string; defaultData: Record<string, any>; unsupported?: boolean }[];
}[] = [
  {
    category: "Market & Scope",
    items: [
      { type: "market", label: "Market", defaultData: { market: "MULTI_ASSET", session: "24/7" } },
      { type: "instrument", label: "Instrument", defaultData: { symbol: "BTC-USD" } },
      { type: "timeframe", label: "Timeframe", defaultData: { timeframe: "15m" } },
      { type: "htf_filter", label: "Higher Timeframe Filter", defaultData: { timeframe: "1h", logic: "AND" } },
    ],
  },
  {
    category: "Indicators & Conditions",
    items: [
      { type: "indicator", label: "EMA Crossover", defaultData: { id: "ema_fast", indicator_type: "EMA", period: 20, left: "ema_fast", op: "crosses_above", right: "ema_slow" } },
      { type: "indicator", label: "SMA", defaultData: { id: "sma", indicator_type: "SMA", period: 20, left: "close", op: ">", right: "sma" } },
      { type: "indicator", label: "RSI", defaultData: { id: "rsi", indicator_type: "RSI", period: 14, left: "rsi", op: ">", right: 55 } },
      { type: "indicator", label: "MACD", defaultData: { id: "macd", indicator_type: "MACD", left: "macd", op: "crosses_above", right: "macd_signal" } },
      { type: "indicator", label: "Bollinger Bands", defaultData: { id: "bb", indicator_type: "BB", period: 20, left: "close", op: "<", right: "bb_lower" } },
      { type: "indicator", label: "VWAP", defaultData: { id: "vwap", indicator_type: "VWAP", left: "close", op: ">", right: "vwap" } },
      { type: "indicator", label: "ATR", defaultData: { id: "atr", indicator_type: "ATR", left: "atr", op: ">", right: 0 } },
      { type: "indicator", label: "Supertrend", defaultData: { id: "supertrend", indicator_type: "SUPERTREND", period: 10, left: "st_dir", op: "==", right: 1 } },
      { type: "price_condition", label: "Price Condition", defaultData: { left: "close", op: ">", right: "resistance" } },
      { type: "volume_condition", label: "Volume Condition", defaultData: { left: "volume", op: ">", right: 100 } },
      { type: "indicator", label: "Ichimoku (Unsupported)", defaultData: { id: "ichimoku", unsupported: true }, unsupported: true },
    ],
  },
  {
    category: "Logic Gates",
    items: [
      { type: "and", label: "AND Gate", defaultData: { logic: "AND" } },
      { type: "or", label: "OR Gate", defaultData: { logic: "OR" } },
      { type: "condition_group", label: "Nested Group", defaultData: { logic: "AND" } },
    ],
  },
  {
    category: "Entries, Risk & Exits",
    items: [
      { type: "entry_long", label: "Entry Long", defaultData: { logic: "AND" } },
      { type: "entry_short", label: "Entry Short", defaultData: { logic: "AND" } },
      { type: "stop_loss", label: "Stop Loss", defaultData: { sl_type: "PERCENT", value: 1.5 } },
      { type: "take_profit", label: "Take Profit", defaultData: { tp_type: "PERCENT", value: 3.0 } },
      { type: "trailing_stop", label: "Trailing Stop", defaultData: { enabled: true, value: 1.0 } },
      { type: "position_sizing", label: "Position Sizing & Risk", defaultData: { mode: "RISK_PERCENT", risk_per_trade_pct: 1.0, max_leverage: 5, max_open_positions: 5, max_daily_trades: 20, max_spread_bps: 35, cooldown_minutes_after_loss: 30 } },
      { type: "exit", label: "Exit", defaultData: { signal_exit_enabled: true } },
      { type: "end", label: "End", defaultData: {} },
    ],
  },
];

export function createDefaultVisualGraph(): VisualGraph {
  return {
    name: "EMA+RSI OR MACD+VWAP Visual Strategy",
    description: "(EMA 20 crosses above EMA 50 AND RSI > 55) OR (MACD crosses above signal AND price > VWAP)",
    nodes: [
      { id: "n_inst", type: "instrument", label: "BTC-USD", x: 30, y: 30, data: { symbol: "BTC-USD" } },
      { id: "n_tf", type: "timeframe", label: "15m Entry", x: 220, y: 30, data: { timeframe: "15m" } },
      { id: "n_htf", type: "htf_filter", label: "1h Trend Confirm", x: 410, y: 30, data: { timeframe: "1h", logic: "AND" } },
      { id: "n_ema", type: "indicator", label: "EMA 20 x> EMA 50", x: 30, y: 140, data: { id: "ema_fast", indicator_type: "EMA", period: 20, left: "ema_fast", op: "crosses_above", right: "ema_slow" } },
      { id: "n_rsi", type: "indicator", label: "RSI > 55", x: 30, y: 240, data: { id: "rsi", indicator_type: "RSI", period: 14, left: "rsi", op: ">", right: 55 } },
      { id: "n_and1", type: "and", label: "AND (Trend+RSI)", x: 250, y: 190, data: { logic: "AND" } },
      { id: "n_macd", type: "indicator", label: "MACD x> Signal", x: 30, y: 350, data: { id: "macd", indicator_type: "MACD", left: "macd", op: "crosses_above", right: "macd_signal" } },
      { id: "n_vwap", type: "indicator", label: "Close > VWAP", x: 30, y: 450, data: { id: "vwap", indicator_type: "VWAP", left: "close", op: ">", right: "vwap" } },
      { id: "n_and2", type: "and", label: "AND (MACD+VWAP)", x: 250, y: 400, data: { logic: "AND" } },
      { id: "n_or", type: "or", label: "OR Gate", x: 450, y: 290, data: { logic: "OR" } },
      { id: "n_long", type: "entry_long", label: "Entry Long", x: 640, y: 290, data: { logic: "OR" } },
      { id: "n_sl", type: "stop_loss", label: "SL 1.5%", x: 640, y: 140, data: { sl_type: "PERCENT", value: 1.5 } },
      { id: "n_tp", type: "take_profit", label: "TP 3.0%", x: 640, y: 390, data: { tp_type: "PERCENT", value: 3.0 } },
      { id: "n_risk", type: "position_sizing", label: "Risk 1%", x: 640, y: 480, data: { mode: "RISK_PERCENT", risk_per_trade_pct: 1.0, max_leverage: 5, max_open_positions: 5, max_daily_trades: 20, max_spread_bps: 35, cooldown_minutes_after_loss: 30 } },
    ],
    edges: [
      { id: "e1", source: "n_ema", target: "n_and1" },
      { id: "e2", source: "n_rsi", target: "n_and1" },
      { id: "e3", source: "n_macd", target: "n_and2" },
      { id: "e4", source: "n_vwap", target: "n_and2" },
      { id: "e5", source: "n_and1", target: "n_or" },
      { id: "e6", source: "n_and2", target: "n_or" },
      { id: "e7", source: "n_or", target: "n_long" },
    ],
  };
}
