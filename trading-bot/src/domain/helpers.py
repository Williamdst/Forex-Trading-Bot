from typing import Literal, Union, Optional

# TODO: CHANGE THE DEFINITION OF THIS BECAUSE IT MIGHT NOT BE CURRENT PRICE IT COULD BE THE PRICE OF THE TRADE OPEN
def calculate_trade_value(
    trade_units: Union[float, str],
    currency_price: Union[float, str],
    quote_to_account_rate: Union[float, str]
) -> int:
    """
    Calculates the total value of a trade in the account currency.

    Args:
        trade_units: The number of units in the trade.
        currency_price: The current price of the base currency in terms of the quote currency.
        quote_to_account_rate: The exchange rate from the quote currency to the account currency.

    Returns:
        The total value of the trade in the account currency.
    """
    trade_units = float(trade_units)
    currency_price = float(currency_price)
    quote_to_account_rate = float(quote_to_account_rate)

    return int(abs(trade_units) * currency_price * quote_to_account_rate)

# TODO: ADD IN UNITS, INSTRUMENT
def calculate_trade_exit_values(
    entry_price: Union[float, str],
    trade_units: Union[int, str],
    stop_loss_price: Optional[Union[float, str]] = None,
    take_profit_price: Optional[Union[float, str]] = None,
    quote_to_account_rate: Union[float, str] = 1.0,
    pip_decimal_place: Literal[2, 4] = 4
) -> dict:
    entry_price = float(entry_price)
    trade_units = int(trade_units)
    quote_to_account_rate = float(quote_to_account_rate)

    if pip_decimal_place not in (2, 4):
        raise ValueError("pip_decimal_place must be either 2 or 4")

    values = {'entry_price': entry_price}

    if stop_loss_price:
        stop_loss_price = float(stop_loss_price)
        values['stop_loss_price'] = stop_loss_price
        values['stop_loss_pips'] = round(abs(entry_price - stop_loss_price) * (10 ** pip_decimal_place), pip_decimal_place)
        values['stop_loss_value'] = round(abs((entry_price - stop_loss_price) * trade_units) * quote_to_account_rate, 4)

    if take_profit_price:
        take_profit_price = float(take_profit_price)
        values['take_profit_price'] = take_profit_price
        values['take_profit_pips'] = round(abs(entry_price - take_profit_price) * (10 ** pip_decimal_place), pip_decimal_place)
        values['take_profit_value'] = round(abs((entry_price - take_profit_price) * trade_units) * quote_to_account_rate, 4)

    if stop_loss_price and take_profit_price:
        values['risk_reward_ratio'] = round(values['take_profit_value'] / values['stop_loss_value'], 2)

    return values