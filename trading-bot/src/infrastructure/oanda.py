import requests
from domain.instruments import INSTRUMENT_CLASSES, InstrumentClass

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
        instruments_filter: list[str] = None,
        base_inst_filter: str = None,
        quote_inst_filter: str = None,
        class_filter: str = None
    ) -> list[dict]:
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
            })

        return instruments_data

    def get_pricing_data(
        self,
        instruments: list[str]
    ) -> list[dict]:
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
                'price_average': (closeout_bid + closeout_ask) / 2,
                'conversion_factor_average': (positive_units + negative_units) / 2
            })

        return prices_data

    @staticmethod
    def _instrument_parser(instruments: list[str]) -> str:
        return ",".join([_.upper() for _ in instruments])