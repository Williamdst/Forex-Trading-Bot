import requests
from domain.instruments import INSTRUMENT_CLASSES, InstrumentClass
from domain.orders import (
    TimeInForce, 
    OrderPositionFill, 
    ClientExtensions, 
    TakeProfitDetails, 
    StopLossDetails, 
    TrailingStopLossDetails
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
    ) -> list[dict]:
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
            A list of dictionaries, each containing:
                - instrument: The OANDA instrument name (e.g., "EUR_USD").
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
        instruments_data = []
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
            instruments_data.append({
                'instrument': name,
                'class': inst_class,
                'pip_location': inst.get('pipLocation'),
                'margin_rate': inst.get('marginRate'),
                'annualized_long_rate': financing.get('longRate'),
                'annualized_short_rate': financing.get('shortRate')
                'pip_decimal_place': abs(inst.get('pipLocation')),
            })

        if include_pricing_data and instruments_data:
            # Fetch after filtering so we only request what we return.
            pricing_by_name = {
                price['instrument']:
                    price for price in self.get_pricing_data(
                    instruments=[item['instrument'] for item in instruments_data]
                )
            }

            for item in instruments_data:
                price = pricing_by_name.get(item['instrument'], {})
                item['currency_price'] = price.get('currency_price')
                item['quote_to_account_rate'] = price.get('quote_to_account_rate')

        return instruments_data

    def get_pricing_data(
        self,
        instruments: Union[list[str], str]
    ) -> list[dict]:
        """
        Retrieves current market pricing and account-specific conversion rates for the given instruments.
        
        LLMs should use this function to get real-time rates before calculating position sizes 
        or executing trades. It provides the mid-price and the conversion factor needed 
        to translate quote currency P&L into the account's home currency.

        Args:
            instruments: A list of OANDA instrument names (e.g., ["EUR_USD", "BTC_USD"]).

        Returns:
            A list of dictionaries, each containing:
                - instrument: The name of the instrument.
                - currency_price: The current mid-market price (average of bid and ask).
                - quote_to_account_rate: The exchange rate used to convert the instrument's quote currency 
                  into the account's home currency. Essential for risk calculations.
        """
        response = self.send_request(
            method='GET',
            endpoint='pricing',
            params={'instruments': self._instrument_parser(instruments)}
        ).json()

        prices_data = []
        for price in response.get('prices', []):
            closeout_bid = float(price.get('closeoutBid'))
            closeout_ask = float(price.get('closeoutAsk'))
            
            conversion_factors = price.get('quoteHomeConversionFactors', {})
            positive_units = float(conversion_factors.get('positiveUnits'))
            negative_units = float(conversion_factors.get('negativeUnits'))

            prices_data.append({
                'instrument': price.get('instrument'),
                'currency_price': (closeout_bid + closeout_ask) / 2,
                'quote_to_account_rate': (positive_units + negative_units) / 2
            })

        return prices_data

    @staticmethod
    def _instrument_parser(instruments: Union[list[str], str]) -> str:
        if isinstance(instruments, str):
            return instruments.upper()

        return ",".join([_.upper() for _ in instruments])