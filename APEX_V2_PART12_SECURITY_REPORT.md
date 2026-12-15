# APEXPAPER V2 — PART 12: FINAL SECURITY REPORT

## 1. Authentication, RBAC & Data Isolation
- **Password & JWT Security**: `bcrypt` per-password salted hashing; `HS256` JWT signing with startup `RuntimeError` guard in `config.py` if `ENVIRONMENT == "production"` and `SECRET_KEY` uses the dev default.
- **User Isolation**: Every account, order, position, strategy, backtest, bot, risk dashboard/kill-switch, analytics, and copilot endpoint filters strictly by `user.id == current_user.id`.
- **Admin/Founder RBAC**: `/founder` and admin endpoints enforce `ADMIN` role checks server-side.
- **WebSocket Security**: `/ws/stream` validates JWT tokens (`4001` / `4003` on invalid/inactive accounts) and scopes user/admin broadcasts inside `ws_broadcaster.py`.

## 2. Execution, AI & Sandbox Safety
- **PAPER_TRADING Only**: Real-money broker execution is disabled everywhere; `/health` explicitly reports `execution_mode: "PAPER_TRADING_ONLY"`.
- **Server-Side Risk Controls**: `ExecutionEngine.submit_order`, `evaluate_account_risk`, and `ApexPilotBotRunner` enforce drawdown, daily loss, margin, leverage, capital allocation, and correlation limits non-bypassably on the backend.
- **Strategy & AI Governance**: AI cannot approve strategies, cannot execute orders, and cannot mutate active bots or approved versions. Accepting AI recommendations creates a `DRAFT` version only.
- **Python Sandbox**: Code Lab executes in isolated `python -I` subprocesses with static AST blocking (`import`, dunders, dangerous builtins), stripped `env`, POSIX `RLIMIT_AS` (256 MB), and wall-clock timeouts.
- **Production Hardening**: Swagger/ReDoc disabled (`404`) in production; `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `Permissions-Policy` headers enabled on both FastAPI and Next.js; proxy-aware `X-Forwarded-For` rate limiting enabled.
