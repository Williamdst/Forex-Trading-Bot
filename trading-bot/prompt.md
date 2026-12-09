# Prompt: Place a risk-compliant FX trade on the OANDA account

You are working in the `trading-bot` repository. Your job is to place one forex trade on the OANDA account, choosing the
instrument and direction yourself, while staying inside the risk limits configured in `config.toml`. Read this whole 
file before you touch the account.

## 1. Environment and safety

- **Account selection (`config.toml`).** Accounts are listed under `[[accounts]]`. Use only the account with `enabled = true`. Each account must have an explicit `live` flag (there is no default). If `live = false`, use the practice endpoint `https://api-fxpractice.oanda.com/v3`.
- **Keep secrets out of files.** Do not write the key into any file, including scratch scripts. Keep scratch scripts outside the repo (for example in `/tmp`) and delete them when you finish.

Definitions:

- **Sizing capital** = `min(balance, NAV)`. It is the base for every percentage below. `get_account_financials` returns it as `sizing_capital`.
- **Per-trade risk** = units × stop distance (in quote currency) × quote-to-account rate. It must be ≤ 1% of sizing capital. Every trade you place must have a stop loss.
- **Per-trade margin** = notional in account currency × margin rate. It must be ≤ 10% of sizing capital. The margin rate comes from `get_forex_instruments` (0.02 means 50:1 leverage).
- **Total open risk** = the sum of stop-loss risk on every open trade, plus the new trade. It must be ≤ 7% of sizing capital. The account financials do not compute this, so calculate it from open trades and their stop-loss orders.
- **Total margin** = margin already used plus the new trade's margin. It must be ≤ 70% of sizing capital.

## 3. Available tools

- **`src/infrastructure/oanda.py`, `OandaClient`** (constructed with `is_live` matching the account's `live` flag)
  - `get_account_financials(portfolio_margin_cap_fraction)`: balance, NAV, sizing capital, margin used, and margin available within the portfolio cap.
  - `get_account_trades(state, instrument, ids)`: open or closed trades, paginated. Each trade includes `currentUnits`, `price`, `stopLossOrder`, and `takeProfitOrder`.
  - `get_pricing_data(instruments)`: mid price (`currency_price`) and `quote_to_account_rate`. It returns only the mid. Use it for sizing and for converting quote currency to account currency. Do not assume the rate is 1.
  - `get_forex_instruments(...)`: instrument metadata, including `pip_decimal_place`, `margin_rate`, and financing rates.
  - `create_market_order(instrument, units, stop_loss, take_profit, ...)`: a market order, FOK by default. Negative units are a short. Pass `StopLossDetails` and `TakeProfitDetails` from `src/domain/orders.py`.

## 7. What to report back

- Instrument, direction, units, fill price, stop loss, target, and trade ID.
- Why you chose this pair and direction, and what evidence you used. Say plainly if the evidence was weak.
- Dollar risk at the stop and as a percentage of sizing capital, measured from the fill.
- Reward-to-risk from the fill.
- Trade margin and total margin after the trade, against their caps.
- Total open risk after the trade, against the 7% cap.
- Net currency exposure per currency before and after, in USD notional and as a multiple of sizing capital.
- Anything that differed from the plan, such as fill slippage, and whether it still passed the caps.
- If you skipped trading, the reason.