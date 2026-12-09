import requests
from domain.instruments import INSTRUMENT_CLASSES, InstrumentClass
from domain.helpers import calculate_trade_exit_values
from domain.orders import (
    TimeInForce, 
    OrderPositionFill, 
    ClientExtensions, 
    TakeProfitDetails, 
    StopLossDetails, 
    TrailingStopLossDetails,
    OrderType
)
from dataclasses import asdict
from typing import Optional, Union

class OandaAPIAuthError(Exception):
  pass

class OandaEndpointError(Exception):
    pass

class OandaClient:
    def __init__(self, api_key: str, account_id: str, is_live: bool=False):
        self.api_key = api_key
        self.account_id = account_id
        self.base_url = (
            "https://api-fxtrade.oanda.com/v3" if is_live
            else "https://api-fxpractice.oanda.com/v3"
        )

        self.base_url = f"{self.base_url}/accounts/{self.account_id}"

    def send_request(
        self,
        method: str,
        endpoint: str=None,
        params: dict=None,
        data: dict=None
    ) -> requests.Response:
        response = requests.request(
            method=method,
            url=f'{self.base_url}/{endpoint}' if endpoint else self.base_url,
            params=params,
            json=data,
            headers={
                "Authorization": f"Bearer {self.api_key}"
            }
        )

        if 'Insufficient authorization' in response.text:
            raise OandaAPIAuthError(response.text)
        elif 'Unrecognized endpoint' in response.text:
            raise OandaEndpointError(response.text)
        else:
            response.raise_for_status()

        return response

    def get_forex_instruments(
        self,
        instruments_filter: Union[list[str], str] = None,
        base_inst_filter: str = None,
        quote_inst_filter: str = None,
        class_filter: str = None,
        include_pricing_data: bool = False
    ) -> dict[str, dict]:
        """
        Fetches and filters a list of available trading instruments and their metadata from OANDA.
        
        This function is useful for discovering tradeable pairs, their margin requirements, 
        and financing costs. It includes client-side filtering to narrow down instruments 
        by base currency, quote currency, or asset class.

        Args:
            instruments_filter: A list of specific instrument names to fetch (e.g., ["EUR_USD", "USD_JPY"]).
            base_inst_filter: Filter for instruments where this is the base currency (e.g., "EUR").
            quote_inst_filter: Filter for instruments where this is the quote currency (e.g., "USD").
            class_filter: Filter by asset class (e.g., "forex", "metal", "commodity").
            include_pricing_data: If True, fetches current pricing and conversion rates for the filtered instruments.

        Returns:
            A dictionary where keys are OANDA instrument names and values are dictionaries containing:
                - class: The category of the instrument.
                - pip_decimal_place: The decimal place for pips (used for stop loss/take profit calculations).
                - margin_rate: The margin requirement (e.g., "0.02" for 50:1 leverage).
                - annualized_long_rate: The interest rate applied for holding a long position overnight.
                - annualized_short_rate: The interest rate applied for holding a short position overnight.
                - currency_price (optional): The current mid-market price (if include_pricing_data is True).
                - quote_to_account_rate (optional): The conversion rate to account currency (if include_pricing_data is True).
        """
        params = {}
        if instruments_filter:
            params['instruments'] = self._instrument_parser(instruments_filter)

        response = self.send_request(
            method='GET',
            endpoint='instruments',
            params=params
        )

        data = response.json()
        instruments_data = {}
        for inst in data.get('instruments', []):
            name = inst.get('name')
            inst_class = INSTRUMENT_CLASSES.get(name, InstrumentClass.UNKNOWN)
            
            # Client-side filtering for base, quote and class
            if base_inst_filter or quote_inst_filter or class_filter:
                match_base = False
                match_quote = False
                match_class = False

                if base_inst_filter or quote_inst_filter:
                    try:
                        inst_base, inst_quote = name.split('_')
                        match_base = base_inst_filter and inst_base == base_inst_filter.upper()
                        match_quote = quote_inst_filter and inst_quote == quote_inst_filter.upper()
                    except ValueError:
                        pass # Skip if name format is unexpected and we're filtering by base/quote

                if class_filter:
                    match_class = inst_class == class_filter.lower()
                
                if not (match_base or match_quote or match_class):
                    continue

            financing = inst.get('financing', {})
            instruments_data[name] = {
                'class': inst_class,
                'pip_decimal_place': abs(inst.get('pipLocation')),
                'margin_rate': float(inst.get('marginRate')),
                'annualized_long_rate': float(financing.get('longRate')),
                'annualized_short_rate': float(financing.get('shortRate'))
            }

        if include_pricing_data and instruments_data:
            # Fetch after filtering so we only request what we return.
            pricing_by_name = self.get_pricing_data(
                instruments=list(instruments_data.keys())
            )

            for name, inst_data in instruments_data.items():
                price = pricing_by_name.get(name, {})
                inst_data['currency_price'] = price.get('currency_price')
                inst_data['quote_to_account_rate'] = price.get('quote_to_account_rate')

        return instruments_data

    def get_pricing_data(
        self,
        instruments: Union[list[str], str]
    ) -> dict[str, dict]:
        """
        Retrieves current market pricing and account-specific conversion rates for the given instruments.
        
        LLMs should use this function to get real-time rates before calculating position sizes 
        or executing trades. It provides the mid-price and the conversion factor needed 
        to translate quote currency P&L into the account's home currency.

        Args:
            instruments: A list of OANDA instrument names (e.g., ["EUR_USD", "BTC_USD"]).

        Returns:
            A dictionary where keys are OANDA instrument names and values are dictionaries containing:
                - currency_price: The current mid-market price (average of bid and ask).
                - quote_to_account_rate: The exchange rate used to convert the instrument's quote currency 
                  into the account's home currency. Essential for risk calculations.
        """
        response = self.send_request(
            method='GET',
            endpoint='pricing',
            params={'instruments': self._instrument_parser(instruments)}
        ).json()

        prices_data = {}
        for price in response.get('prices', []):
            closeout_bid = float(price.get('closeoutBid'))
            closeout_ask = float(price.get('closeoutAsk'))
            
            conversion_factors = price.get('quoteHomeConversionFactors', {})
            positive_units = float(conversion_factors.get('positiveUnits'))
            negative_units = float(conversion_factors.get('negativeUnits'))

            prices_data[price.get('instrument')] = {
                'currency_price': (closeout_bid + closeout_ask) / 2,
                'quote_to_account_rate': (positive_units + negative_units) / 2
            }

        return prices_data

    # TODO: FIND TOTAL OPEN RISK PCT AND REMAINING RISK
    def get_account_financials(
        self,
        portfolio_margin_cap_fraction: float = 0.7,
        open_risk_cap_fraction: float = 0.07
    ) -> dict:
        """
        Retrieves key financial metrics for the account, including balance, unrealized P&L, 
        NAV, margin usage, and sizing capital.

        Sizing capital is defined as the smaller of the account balance and NAV, 
        providing a conservative basis for risk calculations.

        Args:
            portfolio_margin_cap_fraction: The fraction of sizing capital allowed for margin (default 0.7).
            open_risk_cap_fraction: The fraction of sizing capital allowed for total open risk (default 0.07).

        Returns:
            A dictionary containing:
                - account_balance: The current account balance.
                - net_asset_value: Net Asset Value (Balance + Unrealized P&L).
                - sizing_capital: The minimum of balance and NAV.
                - unrealized_profit_loss: Total unrealized profit/loss from open positions.
                - total_margin_used: Total margin currently committed to open positions.
                - total_open_risk: Total calculated risk from open trades (sum of stop loss values).
                - portfolio_margin_cap: The calculated margin cap based on sizing capital and fraction.
                - portfolio_risk_cap: The calculated open risk cap based on sizing capital and fraction.
                - margin_available_within_cap: Available margin within the portfolio cap.
                - risk_available_within_cap: Available open risk capacity within the portfolio risk cap.
                - unrealized_profit_loss_percent: Unrealized P&L as a percentage of sizing capital.
                - total_margin_used_percent: Total margin used as a percentage of sizing capital.
                - total_risk_used_percent: Total open risk as a percentage of sizing capital.
                - margin_available_within_cap_percent: Available margin within cap as a percentage of the cap.
                - risk_available_within_cap_percent: Available risk within cap as a percentage of the cap.
        """
        response = self.send_request(
            method='GET'
        ).json()

        account = response.get('account', {})

        # Top Level Details
        balance = float(account.get('balance', 0))
        nav = float(account.get('NAV', 0))
        sizing_capital = min(balance, nav)
        unrealized_pl = float(account.get('unrealizedPL', 0))
        margin_used = float(account.get('marginUsed', 0))
        open_risk = self.get_open_risk()

        # Portfolio Caps
        portfolio_margin_cap = sizing_capital * portfolio_margin_cap_fraction
        portfolio_open_risk_cap = sizing_capital * open_risk_cap_fraction

        # Remaining
        margin_available_within_cap = round(portfolio_margin_cap - margin_used, 4)
        risk_available_within_cap = round(portfolio_open_risk_cap - open_risk, 4)

        # Percentages
        unrealized_pl_percent = round((unrealized_pl / sizing_capital), 4) if sizing_capital != 0 else 0
        margin_used_percent = round((margin_used / sizing_capital), 4) if sizing_capital != 0 else 0
        risk_used_percent = round((open_risk / sizing_capital), 4) if sizing_capital != 0 else 0
        margin_percentage_remaining = round(portfolio_margin_cap_fraction - margin_used_percent, 4)
        risk_percentage_remaining = round(open_risk_cap_fraction - risk_used_percent, 4)

        return {
            'account_balance': balance,
            'net_asset_value': nav,
            'sizing_capital': sizing_capital,
            'unrealized_profit_loss': unrealized_pl,
            'total_margin_used': margin_used,
            'total_open_risk': open_risk,

            'portfolio_margin_cap': portfolio_margin_cap,
            'portfolio_risk_cap': portfolio_open_risk_cap,
            'margin_available_within_cap': margin_available_within_cap,
            'risk_available_within_cap': risk_available_within_cap,

            'unrealized_profit_loss_percent': unrealized_pl_percent,
            'total_margin_used_percent': margin_used_percent,
            'total_risk_used_percent': risk_used_percent,
            'margin_remaining_percent': margin_percentage_remaining,
            'risk_remaining_percent': risk_percentage_remaining
        }

    def get_open_risk(self) -> float:
        open_trade_values: list[dict] = self.get_open_trade_values()
        pending_order_values: list[dict] = self.get_pending_order_values()
        all_values = open_trade_values + pending_order_values
        return round(sum(trade["stop_loss_value"] for trade in all_values), 4)

    # TODO: We may need to get conversion rates on the day
    def get_open_trade_values(self) -> list[dict]:
        open_trades = self.get_account_trades(state='OPEN')
        trade_instruments = [trade['instrument'] for trade in open_trades]
        instrument_data = self.get_forex_instruments(
            instruments_filter=trade_instruments,
            include_pricing_data=True
        )

        trade_values_list = []
        for trade in open_trades:
            instrument = trade['instrument']
            inst_data = instrument_data.get(instrument)

            trade_values: dict = calculate_trade_exit_values(
                entry_price=trade['price'],
                trade_units=trade['currentUnits'],
                stop_loss_price=trade.get('stopLossOrder', {}).get('price'),
                take_profit_price=trade.get('takeProfitOrder', {}).get('price'),
                quote_to_account_rate=inst_data['quote_to_account_rate'],
                pip_decimal_place=inst_data['pip_decimal_place']
            )
            trade_values['instrument'] = instrument
            trade_values_list.append(trade_values)
        
        return trade_values_list


    def get_pending_order_values(self):
        pending_orders = self.get_account_orders(
            state='PENDING', type=['LIMIT', 'STOP']
        )

        order_instruments = [trade['instrument'] for trade in pending_orders]
        instrument_data = self.get_forex_instruments(
            instruments_filter=order_instruments,
            include_pricing_data=True
        )

        order_values_list = []
        for trade in pending_orders:
            instrument = trade['instrument']
            inst_data = instrument_data.get(instrument)

            order_values: dict = calculate_trade_exit_values(
                entry_price=trade['price'],
                trade_units=trade['units'],
                stop_loss_price=trade.get('stopLossOnFill', {}).get('price'),
                take_profit_price=trade.get('takeProfitOnFill', {}).get('price'),
                quote_to_account_rate=inst_data['quote_to_account_rate'],
                pip_decimal_place=inst_data['pip_decimal_place']
            )
            order_values['instrument'] = instrument
            order_values_list.append(order_values)

        return order_values_list




    @staticmethod
    def _instrument_parser(instruments: Union[list[str], str]) -> str:
        if isinstance(instruments, str):
            return instruments.upper()

        return ",".join([_.upper() for _ in instruments])

    def get_account_trades(
        self,
        state: str='ALL',
        count: int=500,
        instrument: str = None,
        ids: list[str] = None
    ) -> list[dict]:
        """
        Retrieves a list of trades for the account, fetching all available trades by paginating.
        
        Args:
            state: The state of the trades to retrieve (e.g., 'OPEN', 'CLOSED', 'ALL').
            count: The number of trades to retrieve per API call (batch size).

        Returns:
            A list of all trade dictionaries found.
        """
        all_trades = []
        before_id = None

        while True:
            params = {
                'state': state,
                'count': count
            }
            if before_id:
                params['beforeID'] = before_id

            if instrument:
                params['instrument'] = instrument.upper()

            if ids:
                params['ids'] = ",".join(ids)

            response = self.send_request(
                method='GET',
                endpoint='trades',
                params=params
            ).json()

            trades = response.get('trades', [])
            all_trades.extend(trades)

            # If we received fewer trades than requested, it means there are no more trades
            if len(trades) < count:
                break

            # Set before_id for the next page
            before_id = trades[-1].get('id')

        return all_trades

    def get_account_orders(
        self,
        state: str='ALL',
        count: int=500,
        instrument: str = None,
        ids: list[str] = None,
        type: Optional[Union[OrderType, str, list[Union[OrderType, str]]]] = None
    ) -> list[dict]:
        """
        Retrieves a list of orders for the account, fetching all available orders by paginating.
        
        Args:
            state: The state of the orders to retrieve (e.g., 'PENDING', 'FILLED', 'CANCELLED', 'ALL').
            count: The number of orders to retrieve per API call (batch size).
            instrument: The instrument to filter orders by.
            ids: A list of order IDs to retrieve.
            type: The type(s) of orders to filter by (client-side filter). 
                  Can be an OrderType enum, a raw string, or a list of either.

        Returns:
            A list of all order dictionaries found.
        """
        all_orders = []
        before_id = None

        while True:
            params = {
                'state': state.upper(),
                'count': count
            }
            if before_id:
                params['beforeID'] = before_id

            if instrument:
                params['instrument'] = instrument.upper()

            if ids:
                params['ids'] = ",".join(ids)

            response = self.send_request(
                method='GET',
                endpoint='orders',
                params=params
            ).json()

            orders = response.get('orders', [])
            all_orders.extend(orders)

            # If we received fewer orders than requested, it means there are no more orders
            if len(orders) < count:
                break

            # Set before_id for the next page
            before_id = orders[-1].get('id')

        if type:
            if not isinstance(type, list):
                type_list = [type]
            else:
                type_list = type
            
            order_types = [
                t.value if isinstance(t, OrderType) else str(t).upper()
                for t in type_list
            ]
            
            all_orders = [
                o for o in all_orders
                if o.get('type') in order_types
            ]

        return all_orders

    def create_market_order(
        self,
        instrument: str,
        units: float,
        time_in_force: TimeInForce = TimeInForce.FOK,
        position_fill: OrderPositionFill = OrderPositionFill.DEFAULT,
        price_bound: Optional[float] = None,
        take_profit: Optional[TakeProfitDetails] = None,
        stop_loss: Optional[StopLossDetails] = None,
        trailing_stop_loss: Optional[TrailingStopLossDetails] = None,
        client_extensions: Optional[ClientExtensions] = None,
        trade_client_extensions: Optional[ClientExtensions] = None
    ) -> dict:
        order_data = {
            'type': OrderType.MARKET.value,
            'instrument': instrument,
            'units': str(units),
            'timeInForce': time_in_force.value,
            'positionFill': position_fill.value
        }

        if price_bound is not None:
            order_data['priceBound'] = str(price_bound)

        if take_profit:
            order_data['takeProfitOnFill'] = take_profit.to_dict()

        if stop_loss:
            order_data['stopLossOnFill'] = stop_loss.to_dict()

        if trailing_stop_loss:
            order_data['trailingStopLossOnFill'] = trailing_stop_loss.to_dict()

        if client_extensions:
            order_data['clientExtensions'] = {k: v for k, v in asdict(client_extensions).items() if v is not None}  # type: ignore

        if trade_client_extensions:
            order_data['tradeClientExtensions'] = {k: v for k, v in asdict(trade_client_extensions).items() if v is not None}  # type: ignore

        response = self.send_request(
            method='POST',
            endpoint='orders',
            data={'order': order_data}
        )
        return response.json()