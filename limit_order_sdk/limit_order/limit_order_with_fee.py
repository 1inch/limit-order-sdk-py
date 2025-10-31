"""
Limit order with fee and whitelist support.
"""

import time
from typing import Dict, Any, List, Optional, Union
from limit_order_sdk.limit_order import LimitOrder, MakerTraits, OrderInfoData, Extension
from limit_order_sdk.limit_order.fee_extension_builder import FeeExtensionBuilder
from limit_order_sdk.utils.salt_utils import generate_salt
from limit_order_sdk.address import Address


class LimitOrderWithFee(LimitOrder):
    """
    Limit order with built-in fee and whitelist support.
    
    This class extends the standard LimitOrder to include fee handling,
    whitelist management, and proper extension configuration.
    """
    
    def __init__(self, order_info: OrderInfoData, fee_config: Dict[str, Any]):
        """
        Initialize a fee-enabled limit order.
        
        Args:
            order_info: Standard order information
            fee_config: Fee configuration containing extension settings
        """
        self.fee_config = fee_config
        
        # Build the extension with fee configuration
        extension = self._build_fee_extension()
        
        # Generate salt if not provided, considering the extension
        if order_info.salt is None:
            order_info.salt = generate_salt(extension, source=str(order_info.maker), use_random=True)
        
        # Build maker traits with fee-specific settings
        maker_traits = self._build_maker_traits()
        
        # Initialize the parent LimitOrder
        super().__init__(order_info, maker_traits, extension)
    
    def _build_fee_extension(self) -> Extension:
        """Build the extension with fee configuration."""
        builder = FeeExtensionBuilder()
        
        builder.with_extension_target(self.fee_config["extension_target"])
        builder.with_integrator_fee(self.fee_config["integrator_fee"])
        builder.with_resolver_fee(self.fee_config["resolver_fee"])
        builder.with_whitelist(self.fee_config["whitelist"])
        
        if self.fee_config.get("custom_receiver"):
            builder.with_custom_receiver(self.fee_config["custom_receiver"])
            
        if self.fee_config.get("extra_interaction"):
            builder.with_extra_interaction(self.fee_config["extra_interaction"])
            
        return builder.build_fee_extension(
            self.fee_config.get("maker_permit"),
            self.fee_config.get("custom_data")
        )
    
    def _build_maker_traits(self) -> MakerTraits:
        """Build maker traits with fee-specific configuration."""
        traits = MakerTraits.default()
        
        # Enable extension since we have fee functionality
        traits.with_extension()
        
        # Enable post-interaction for fee handling
        traits.enable_post_interaction()
        
        # Set expiration if provided
        if self.fee_config.get("expiration"):
            traits.with_expiration(self.fee_config["expiration"])
            
        # Set nonce and series
        traits.with_nonce(self.fee_config.get("nonce", 0))
        traits.set_series(self.fee_config.get("series", 0))
        
        # Enable epoch check for fee orders
        traits.enable_epoch_manager_check()
        
        # Allow multiple fills (required for 1inch API)
        traits.allow_multiple_fills()
        
        return traits
    
    @classmethod
    def create_with_fee_info(
        cls,
        maker_asset: Union[str, Address],
        taker_asset: Union[str, Address], 
        making_amount: int,
        taking_amount: int,
        maker: Union[str, Address],
        fee_info_data: Dict[str, Any],
        integrator_fee: Optional[Dict[str, Any]] = None,
        custom_receiver: Optional[Union[str, Address]] = None,
        extra_interaction: bytes = b'',
        expiration_minutes: int = 5,
        nonce: int = 0,
        series: int = 0
    ) -> "LimitOrderWithFee":
        """
        Create a fee-enabled order using fee info from the API.
        """
        # Default integrator fee (no fee)
        if integrator_fee is None:
            integrator_fee = {
                "integrator": "0x0000000000000000000000000000000000000000",
                "protocol": "0x0000000000000000000000000000000000000000", 
                "fee": 0,
                "share": 0
            }
        
        # Build resolver fee from API data
        resolver_fee = {
            "receiver": fee_info_data.get("protocolFeeReceiver", "0x0000000000000000000000000000000000000000"),
            "fee": fee_info_data.get("feeBps", 0),
            "whitelistDiscount": fee_info_data.get("whitelistDiscountPercent", 0)
        }
        
        # Get whitelist addresses
        whitelist = list(fee_info_data.get("whitelist", {}).values())
        
        # Calculate expiration timestamp
        expiration = int(time.time()) + (expiration_minutes * 60)
        
        # Create standard order info
        order_info = OrderInfoData(
            maker_asset=maker_asset,
            taker_asset=taker_asset,
            making_amount=making_amount,
            taking_amount=taking_amount,
            maker=maker,
            receiver=Address(fee_info_data["extensionAddress"]),  # Receiver must be extension for fee orders
            salt=None  # Will be generated
        )
        
        # Build fee configuration
        fee_config = {
            "extension_target": fee_info_data["extensionAddress"],
            "integrator_fee": integrator_fee,
            "resolver_fee": resolver_fee,
            "whitelist": whitelist,
            "custom_receiver": custom_receiver,
            "extra_interaction": extra_interaction,
            "expiration": expiration,
            "nonce": nonce,
            "series": series
        }
        
        return cls(order_info, fee_config)
    
    def get_fee_parameters(self) -> Dict[str, Any]:
        """Get the fee parameters for this order."""
        return {
            "integrator_fee": self.fee_config["integrator_fee"],
            "resolver_fee": self.fee_config["resolver_fee"],
            "whitelist": self.fee_config["whitelist"],
            "extension_target": self.fee_config["extension_target"]
        }
        
    def get_whitelist(self) -> List[str]:
        """Get the whitelist addresses."""
        return self.fee_config["whitelist"].copy()
        
    def has_custom_receiver(self) -> bool:
        """Check if order has a custom receiver."""
        return self.fee_config.get("custom_receiver") is not None
            