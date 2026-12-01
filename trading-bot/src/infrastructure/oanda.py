import requests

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
