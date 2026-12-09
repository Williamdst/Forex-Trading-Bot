from enum import Enum
from dataclasses import dataclass, asdict
from typing import Optional

class TimeInForce(str, Enum):
    GTC = "GTC"  # Good Until Canceled
    GTD = "GTD"  # Good Until Date
    GFD = "GFD"  # Good For Day
    FOK = "FOK"  # Filled Or Killed
    IOC = "IOC"  # Immediately partially filled Or Canceled

class OrderPositionFill(str, Enum):
    OPEN_ONLY = "OPEN_ONLY"
    REDUCE_FIRST = "REDUCE_FIRST"
    REDUCE_ONLY = "REDUCE_ONLY"
    DEFAULT = "DEFAULT"

class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    MARKET_IF_TOUCHED = "MARKET_IF_TOUCHED"
    TAKE_PROFIT = "TAKE_PROFIT"
    STOP_LOSS = "STOP_LOSS"
    GUARANTEED_STOP_LOSS = "GUARANTEED_STOP_LOSS"
    TRAILING_STOP_LOSS = "TRAILING_STOP_LOSS"
    FIXED_PRICE = "FIXED_PRICE"

@dataclass
class ClientExtensions:
    id: str
    tag: Optional[str] = None
    comment: Optional[str] = None

@dataclass
class OrderDetails:
    """Base class for nested fill details (TP, SL, TSL)"""
    timeInForce: TimeInForce = TimeInForce.GTC
    gtdTime: Optional[str] = None
    clientExtensions: Optional[ClientExtensions] = None

    def to_dict(self):
        # Helper to convert to Oanda's expected dictionary format
        data = {k: v for k, v in asdict(self).items() if v is not None}
        if 'timeInForce' in data:
            data['timeInForce'] = data['timeInForce'].value
        if 'clientExtensions' in data:
            data['clientExtensions'] = {k: v for k, v in data['clientExtensions'].items() if v is not None}
        return data

@dataclass
class TakeProfitDetails(OrderDetails):
    price: Optional[float] = None

    def to_dict(self):
        data = super().to_dict()
        if 'price' in data:
            data['price'] = str(data['price'])
        return data

@dataclass
class StopLossDetails(OrderDetails):
    price: Optional[float] = None
    distance: Optional[float] = None

    def to_dict(self):
        data = super().to_dict()
        if 'price' in data:
            data['price'] = str(data['price'])
        if 'distance' in data:
            data['distance'] = str(data['distance'])
        return data

@dataclass
class TrailingStopLossDetails(OrderDetails):
    distance: float = 0.0

    def to_dict(self):
        data = super().to_dict()
        data['distance'] = str(data['distance'])
        return data
