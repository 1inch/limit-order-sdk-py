"""
Enhanced API client with fee information support.
"""

import requests
import time
from typing import Dict, Any, List, Optional
from limit_order_sdk.api.api import Api
from limit_order_sdk.address import Address


class FeeInfo:
    """Represents fee information from the 1inch API."""
    
    def __init__(self, data: Dict[str, Any]):
        self.extension_address = data.get("extensionAddress")
        self.protocol_fee_receiver = data.get("protocolFeeReceiver")
        self.fee_bps = data.get("feeBps", 0)
        self.whitelist_discount_percent = data.get("whitelistDiscountPercent", 0)
        self.whitelist = data.get("whitelist", {})
        self.raw_data = data
        
    def get_whitelist_addresses(self) -> List[str]:
        """Get list of whitelisted addresses."""
        return list(self.whitelist.values()) if self.whitelist else []
        
    def to_resolver_fee(self) -> Dict[str, Any]:
        """Convert to resolver fee format."""
        return {
            "receiver": self.protocol_fee_receiver,
            "fee": self.fee_bps,
            "whitelistDiscount": self.whitelist_discount_percent
        }


class FeeApi(Api):
    """
    Extended API client with fee information support.
    """
    
    def __init__(self, config):
        super().__init__(config)
        self.last_api_call_time = 0
        
    def get_fee_info(
        self,
        maker_asset: Address,
        taker_asset: Address,
        maker_amount: int,
        taker_amount: int,
        rate_limit_delay: float = 1.0
    ) -> FeeInfo:
        """
        Get fee information for a specific trading pair and amounts.
        
        Args:
            maker_asset: Address of token being sold
            taker_asset: Address of token being bought
            maker_amount: Amount of maker asset
            taker_amount: Amount of taker asset
            rate_limit_delay: Delay between API calls to respect rate limits
            
        Returns:
            FeeInfo object with fee details
        """
        # Respect rate limiting
        if self.last_api_call_time > 0:
            elapsed = time.time() - self.last_api_call_time
            if elapsed < rate_limit_delay:
                time.sleep(rate_limit_delay - elapsed)
        
        endpoint = f"/fee-info"
        params = {
            "makerAsset": str(maker_asset),
            "takerAsset": str(taker_asset), 
            "makerAmount": str(maker_amount),
            "takerAmount": str(taker_amount)
        }
        
        response = self.http_client.get(
            self.url(endpoint, params),
            headers=self.headers()
        )
        
        self.last_api_call_time = time.time()
        
        if hasattr(response, 'json'):
            data = response.json()
        else:
            data = response
            
        return FeeInfo(data)
        
    def submit_fee_order(self, order, signature: str) -> None:
        """
        Submit a fee-enabled order to the orderbook.
        
        Args:
            order: LimitOrderWithFee instance
            signature: Order signature
        """
        # Convert the order data to the format expected by the API
        order_data = order.build()
        
        data = {
            "orderHash": order.get_order_hash(self.chain_id),
            "signature": signature,
            "data": {
                "salt": str(order_data.salt),
                "maker": str(order_data.maker),
                "receiver": str(order_data.receiver),
                "makerAsset": str(order_data.makerAsset),
                "takerAsset": str(order_data.takerAsset),
                "makingAmount": str(order_data.makingAmount),
                "takingAmount": str(order_data.takingAmount),
                "makerTraits": str(order_data.makerTraits),
                "extension": order.extension.encode()
            }
        }
        
        response = self.http_client.post(
            self.url("/"),
            data,
            headers=self.headers()
        )
        
        return response
