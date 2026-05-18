create table if not exists bot_status (
  bot_name text primary key,
  is_running boolean not null default false,
  mode text not null default 'paper',
  balance_usd numeric not null default 0,
  pnl_day_usd numeric not null default 0,
  pnl_week_usd numeric not null default 0,
  tokens_value_usd numeric not null default 0,
  updated_at timestamptz not null default now()
);

create table if not exists trades (
  id bigserial primary key,
  bot_name text not null,
  ts timestamptz not null,
  side text not null,
  token_qty numeric not null default 0,
  usd_amount numeric not null default 0,
  pnl_usd numeric,
  result text,
  raw jsonb,
  unique (bot_name, ts, side, usd_amount, token_qty)
);

alter table trades add column if not exists mae_pct numeric;
alter table trades add column if not exists mfe_pct numeric;
alter table trades add column if not exists mae_atr numeric;
alter table trades add column if not exists mfe_atr numeric;
alter table trades add column if not exists entry_regime text;
alter table trades add column if not exists entry_volatility_pct numeric;
alter table trades add column if not exists opportunity_score numeric;
alter table trades add column if not exists opportunity_decision text;
alter table trades add column if not exists execution_latency_ms numeric;
alter table trades add column if not exists estimated_fee_usd numeric;
alter table trades add column if not exists estimated_slippage_usd numeric;

create table if not exists positions_open (
  id bigserial primary key,
  bot_name text not null,
  symbol text not null,
  side text not null,
  qty numeric not null default 0,
  entry_price numeric,
  mark_price numeric,
  unrealized_pnl_usd numeric default 0,
  updated_at timestamptz not null default now()
);
create unique index if not exists positions_open_bot_symbol_side_uidx on positions_open(bot_name, symbol, side);

create table if not exists wallet_tokens (
  id bigserial primary key,
  bot_name text not null,
  token text not null,
  amount numeric not null default 0,
  usd_value numeric not null default 0,
  updated_at timestamptz not null default now()
);
create unique index if not exists wallet_tokens_bot_token_uidx on wallet_tokens(bot_name, token);

create table if not exists strategy_recommendations (
  id bigserial primary key,
  bot_name text not null,
  ts timestamptz not null default now(),
  summary text not null,
  recommendations jsonb not null,
  confidence numeric not null default 0
);

create table if not exists strategy_ab_tests (
  id bigserial primary key,
  bot_name text not null,
  ts timestamptz not null default now(),
  baseline_pnl numeric,
  candidate_pnl numeric,
  baseline_win_rate numeric,
  candidate_win_rate numeric,
  baseline_trades integer,
  candidate_trades integer,
  baseline_max_drawdown numeric,
  candidate_max_drawdown numeric,
  delta_pnl numeric,
  config_patch jsonb not null,
  notes text
);

alter table strategy_ab_tests add column if not exists baseline_trades integer;
alter table strategy_ab_tests add column if not exists candidate_trades integer;
alter table strategy_ab_tests add column if not exists baseline_max_drawdown numeric;
alter table strategy_ab_tests add column if not exists candidate_max_drawdown numeric;

create table if not exists strategy_promotions (
  id bigserial primary key,
  bot_name text not null,
  ts timestamptz not null default now(),
  decision text not null,
  reason text not null,
  ab_test_id bigint references strategy_ab_tests(id),
  proposed_patch jsonb,
  applied boolean not null default false
);

create table if not exists bot_performance_daily (
  day date not null,
  bot_name text not null,
  pnl_usd numeric not null default 0,
  closed_trades integer not null default 0,
  wins integer not null default 0,
  losses integer not null default 0,
  win_rate numeric not null default 0,
  expectancy_usd numeric not null default 0,
  profit_factor numeric not null default 0,
  max_drawdown_pct numeric not null default 0,
  sharpe numeric not null default 0,
  sortino numeric not null default 0,
  avg_exposure_usd numeric not null default 0,
  avg_trade_duration_min numeric,
  estimated_fees_usd numeric not null default 0,
  estimated_slippage_usd numeric not null default 0,
  decision text not null default 'PAPER_ONLY',
  reason_codes text[] not null default '{}',
  updated_at timestamptz not null default now(),
  primary key(day, bot_name)
);

create table if not exists bot_performance_regime (
  bot_name text not null,
  regime text not null,
  closed_trades integer not null default 0,
  pnl_usd numeric not null default 0,
  wins integer not null default 0,
  losses integer not null default 0,
  win_rate numeric not null default 0,
  expectancy_usd numeric not null default 0,
  profit_factor numeric not null default 0,
  updated_at timestamptz not null default now(),
  primary key(bot_name, regime)
);

create table if not exists risk_events (
  id bigserial primary key,
  ts timestamptz not null default now(),
  severity text not null,
  scope text not null,
  bot_name text,
  event_type text not null,
  message text not null,
  details jsonb not null default '{}'::jsonb,
  resolved boolean not null default false
);

create table if not exists execution_health (
  id bigserial primary key,
  ts timestamptz not null default now(),
  component text not null,
  symbol text,
  latency_ms numeric,
  spread_pct numeric,
  slippage_usd numeric,
  error_count integer not null default 0,
  status text not null default 'ok',
  details jsonb not null default '{}'::jsonb
);
