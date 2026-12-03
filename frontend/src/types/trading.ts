export interface User {
  id: string;
  email: string;
  username: string;
  is_admin: boolean;
  created_at: string;
}

export interface MarketTick {
  symbol: string;
  provider: string;
  price: number;
  bid: number;
  ask: number;
  volume_24h: number;
  change_24h_pct: number;
  high_24h: number;
  low_24h: number;
  timestamp_ms: number;
  is_live: boolean;
  feed_status?: "LIVE" | "DELAYED" | "DERIVED" | "STALE" | "DISCONNECTED" | "MARKET CLOSED" | "NOT CONFIGURED";
  source_note?: string;
}

export interface Instrument {
  symbol: string;
  base_asset: string;
  quote_asset: string;
  asset_class: string;
  exchange: string;
  provider_symbol: string;
  tick_size: number;
  lot_size: number;
  price_precision: number;
  qty_precision: number;
  name: string;
  lot_multiplier?: number;
  market_hours?: string;
  tick: MarketTick | null;
}

export interface Candle {
  symbol: string;
  timeframe: string;
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface MarketHealth {
  provider_name: string;
  connected: boolean;
  is_live_market_data: boolean;
  last_tick_ms: number | null;
  last_error: string | null;
  reconnect_attempts: number;
}

export interface TradingAccount {
  id: string;
  user_id: string;
  name: string;
  currency: string;
  initial_balance: number;
  balance: number;
  equity: number;
  unrealized_pnl: number;
  realized_pnl: number;
  total_fees_paid: number;
  margin_used: number;
  buying_power: number;
  peak_equity: number;
  daily_start_equity?: number;
  drawdown_pct: number;
  daily_pnl: number;
  daily_pnl_pct: number;
  daily_loss_limit_pct: number;
  max_drawdown_pct: number;
  default_leverage: number;
  max_leverage: number;
  is_trading_halted: boolean;
  halt_reason: string | null;
  created_at: string;
}

export interface Order {
  id: string;
  account_id: string;
  client_order_id: string | null;
  symbol: string;
  asset_class: string;
  side: "BUY" | "SELL";
  order_type: "MARKET" | "LIMIT" | "STOP" | "STOP_LIMIT";
  status: "PENDING" | "PARTIALLY_FILLED" | "FILLED" | "CANCELLED" | "REJECTED";
  quantity: number;
  filled_quantity: number;
  remaining_quantity: number;
  leverage: number;
  limit_price: number | null;
  stop_price: number | null;
  avg_fill_price: number | null;
  stop_loss: number | null;
  take_profit: number | null;
  trailing_stop_pct: number | null;
  fee_paid: number;
  slippage_cost: number;
  spread_cost: number;
  simulated_latency_ms: number;
  reject_reason: string | null;
  strategy_tag: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface Position {
  id: string;
  account_id: string;
  symbol: string;
  asset_class: string;
  side: "LONG" | "SHORT";
  quantity: number;
  avg_entry_price: number;
  mark_price: number;
  leverage: number;
  margin_used: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  realized_pnl: number;
  total_fees: number;
  stop_loss: number | null;
  take_profit: number | null;
  trailing_stop_pct: number | null;
  trailing_stop_price: number | null;
  liquidation_price: number | null;
  strategy_tag: string | null;
  notes: string | null;
  opened_at: string;
  updated_at: string;
}

export interface Trade {
  id: string;
  account_id: string;
  symbol: string;
  asset_class: string;
  side: "LONG" | "SHORT";
  quantity: number;
  entry_price: number;
  exit_price: number;
  leverage: number;
  gross_pnl: number;
  fees: number;
  net_pnl: number;
  return_pct: number;
  r_multiple: number | null;
  initial_risk_usd: number | null;
  close_reason: string;
  strategy_tag: string | null;
  notes: string | null;
  rating: number | null;
  opened_at: string;
  closed_at: string;
}

export interface AnalyticsSummary {
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate: number;
  gross_profit: number;
  gross_loss: number;
  net_pnl: number;
  total_fees: number;
  profit_factor: number;
  expectancy: number;
  average_win: number;
  average_loss: number;
  average_r: number | null;
  max_drawdown_pct: number;
  max_drawdown_usd: number;
  best_trade_pnl: number;
  worst_trade_pnl: number;
  equity_curve: { timestamp: string; equity: number; pnl: number; drawdown_pct: number }[];
  by_symbol: { key: string; trades: number; wins: number; win_rate: number; net_pnl: number }[];
  by_strategy: { key: string; trades: number; wins: number; win_rate: number; net_pnl: number }[];
  by_side: { key: string; trades: number; wins: number; win_rate: number; net_pnl: number }[];
}

export interface SimulatorConfig {
  id: number;
  maker_fee_bps: number;
  taker_fee_bps: number;
  default_spread_bps: number;
  base_slippage_bps: number;
  volatility_slippage_factor: number;
  simulated_latency_ms: number;
  enable_partial_fills: boolean;
  partial_fill_notional_threshold: number;
  partial_fill_ratio: number;
  stale_feed_threshold_ms: number;
  reject_on_stale_feed: boolean;
  maintenance_margin_pct: number;
  mcx_premium_pct: number;
  active_provider: string;
  updated_at: string;
}
