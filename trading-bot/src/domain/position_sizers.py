# total open risk cap of 7% meaning that we cannot risk more than 7% of the
# account balance across all open trades ($1000 = $70 = 7 x 1% trades)

# portfolio margin cap of 70% meaning that we cannot lock more than 70% of
# the account balance on total used margin

# per trade margin cap of 10% means that each trade cannot use more than 10% of
# the account balance on margin

# compute on the lesser of the equity vs. balance to be conservative.

# think about win percentage and the probability of losing N losing streak

# consider taking into consideration risk already used on losing trades. if you lose 1% in the
# morning you shouldn't add another 7% on top https://forex-scalping.com/viewtopic.php?t=12950 (Shadow Trader)
# it's called a daily loss limit cap

# open risk cap shrinks on drawdown?
# open risk on the currency itself 2% (concentration risk)
# pending orders count towards the cap
# net/gross exposure on a pair (https://forex-study.com/forex-glossary/concentration-risk-in-forex/)

def calculate_units_using_risk_and_stop_loss(
    instrument: str,
    sizing_capital: float,
    risk_fraction: float,
    stop_loss_pips: float,
    quote_to_account_rate: float,
    pip_decimal_place: int = 4
) -> int:
    """
    Calculates the number of units to trade based on a specific risk amount and
    stop loss distance.

    Args:
        instrument: The trading pair (e.g., "EUR_USD", "USD_JPY").
        sizing_capital: The capital amount used to calculate risk.
        risk_fraction: The fraction of sizing_capital to risk (e.g., 0.01 for 1%).
        stop_loss_pips: The distance to the stop loss in pips.
        quote_to_account_rate: The exchange rate from the quote currency to the account currency.

    Returns:
        The number of units to trade (as an integer).

    Raises:
        ValueError: If stop_loss_pips is not positive or risk_fraction is not between 0 and 1.
    """
    if stop_loss_pips <= 0:
        raise ValueError("stop_loss_pips must be positive")

    if risk_fraction >= 1 or risk_fraction <=0:
        raise ValueError("risk_pct must be a decimal between 0 and 1")

    risk_amount = sizing_capital * risk_fraction
    target_pip_value = risk_amount / stop_loss_pips
    
    # TODO: THERE IS ONE PAIR THAT DOESN'T FOLLOW THIS RULE
    target_units = (
        target_pip_value * 100 if 'JPY' in instrument.upper()
        else target_pip_value * 10000
    )

    # TODO: TEST NEW UNIT RULE AND REMOVE INSTRUMENT
    new_target_units = target_pip_value * (10 ** pip_decimal_place)

    return int(target_units / quote_to_account_rate)

def calculate_units_using_margin_limit(
    sizing_capital: float,
    margin_fraction: float,
    margin_requirement_fraction: float,
    currency_price: float,
    quote_to_account_rate: float
) -> int:
    """
    Calculates the maximum number of units to trade based on a margin limit.

    Args:
        sizing_capital: The capital amount used to calculate the margin budget.
        margin_fraction: The fraction of sizing_capital allowed for margin (e.g., 0.1 for 10%).
        margin_requirement_fraction: The margin requirement fraction (e.g., 0.02 for 50:1 leverage).
        currency_price: The current price of the base currency in terms of the quote currency.
        quote_to_account_rate: The exchange rate from the quote currency to the account currency.

    Returns:
        The maximum number of units to trade based on the margin limit (as an integer).
    """
    margin_budget = sizing_capital * margin_fraction
    max_trade_value = margin_budget / margin_requirement_fraction
    base_to_account_rate = currency_price * quote_to_account_rate

    return int(max_trade_value / base_to_account_rate)
