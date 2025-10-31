"""
Extension builder for fee-enabled limit orders.
"""

from typing import List, Union, Optional, Dict, Any
from limit_order_sdk.limit_order.extension_builder import ExtensionBuilder
from limit_order_sdk.limit_order import Extension, Interaction
from limit_order_sdk.utils.fee_utils import build_fee_post_interaction_data, concat_fee_and_whitelist
from limit_order_sdk.address import Address
from limit_order_sdk.constants import ZX


class FeeExtensionBuilder(ExtensionBuilder):
    """
    Extension builder specifically for fee-enabled orders with whitelist support.
    """
    
    def __init__(self):
        super().__init__()
        self.extension_target = "0x0000000000000000000000000000000000000000"
        self.integrator_fee = None
        self.resolver_fee = None
        self.whitelist = []
        self.custom_receiver = None
        self.extra_interaction_data = b''
        
    def with_extension_target(self, target: Union[str, Address]) -> "FeeExtensionBuilder":
        """Set the extension target address."""
        self.extension_target = str(target)
        return self
        
    def with_integrator_fee(self, integrator_fee: Dict[str, Any]) -> "FeeExtensionBuilder":
        """
        Set integrator fee configuration.
        
        Args:
            integrator_fee: {"integrator": address, "protocol": address, "fee": int, "share": int}
        """
        self.integrator_fee = integrator_fee
        return self
        
    def with_resolver_fee(self, resolver_fee: Dict[str, Any]) -> "FeeExtensionBuilder":
        """
        Set resolver fee configuration.
        
        Args:
            resolver_fee: {"receiver": address, "fee": int, "whitelistDiscount": int}
        """
        self.resolver_fee = resolver_fee
        return self
        
    def with_whitelist(self, whitelist: List[str]) -> "FeeExtensionBuilder":
        """Set whitelist of addresses."""
        self.whitelist = whitelist
        return self
        
    def with_custom_receiver(self, receiver: Union[str, Address]) -> "FeeExtensionBuilder":
        """Set custom receiver address for taking tokens."""
        self.custom_receiver = str(receiver)
        return self
        
    def with_extra_interaction(self, data: bytes) -> "FeeExtensionBuilder":
        """Set extra interaction data."""
        self.extra_interaction_data = data
        return self
        
    def build_fee_extension(self, maker_permit: Optional[bytes] = None, custom_data: Optional[bytes] = None) -> Extension:
        """
        Build extension with fee and whitelist configuration.
        
        Args:
            maker_permit: Optional permit data for maker
            custom_data: Optional custom data
            
        Returns:
            Extension configured for fee handling
        """
        # Build fee post-interaction data
        fee_post_interaction = build_fee_post_interaction_data(
            custom_receiver=self.custom_receiver is not None,
            custom_receiver_address=self.custom_receiver or "0x0000000000000000000000000000000000000000",
            integrator_fee=self.integrator_fee,
            resolver_fee=self.resolver_fee,
            whitelist=self.whitelist,
            extra_interaction_target=self.extension_target if self.extra_interaction_data != b'' else "0x0000000000000000000000000000000000000000",
            extra_interaction_data=self.extra_interaction_data
        )
        
        # Build making and taking amount data
        making_taking_amount_data, making_taking_amount_data_length = concat_fee_and_whitelist(
            self.whitelist, integrator_fee=self.integrator_fee, resolver_fee=self.resolver_fee
        )
        
        # Convert amount data to hex string
        amount_data_hex = "0x" + making_taking_amount_data.to_bytes(
            (making_taking_amount_data_length + 7) // 8, 'big'
        ).hex()
        
        # Set the amount data for both making and taking
        self.with_making_amount_data(Address(self.extension_target), amount_data_hex)
        self.with_taking_amount_data(Address(self.extension_target), amount_data_hex)
        
        # Set maker permit if provided
        if maker_permit:
            # For maker permit, we need to determine the token address
            # For now, we'll use a placeholder - this should be the maker asset address
            token_address = Address("0x0000000000000000000000000000000000000000")
            permit_hex = "0x" + maker_permit.hex()
            self.with_maker_permit(token_address, permit_hex)
            
        # Set post-interaction with the fee data
        post_interaction = Interaction(Address(self.extension_target), "0x" + fee_post_interaction.hex())
        self.with_post_interaction(post_interaction)
        
        # Set custom data if provided
        if custom_data:
            self.with_custom_data("0x" + custom_data.hex())
            
        return super().build()


def build_order_extension(
    extension_target: str,
    integrator_fee: Dict[str, Any],
    resolver_fee: Dict[str, Any], 
    whitelist: List[str],
    maker_permit: Optional[bytes] = None,
    custom_receiver: Optional[str] = None,
    extra_interaction: bytes = b'',
    custom_data: Optional[bytes] = None
) -> str:
    """
    Convenience function to build a complete fee extension.
    
    Args:
        extension_target: Target contract address for the extension
        integrator_fee: Integrator fee configuration
        resolver_fee: Resolver fee configuration
        whitelist: List of whitelisted addresses
        maker_permit: Optional permit data
        custom_receiver: Optional custom receiver address
        extra_interaction: Optional extra interaction data
        custom_data: Optional custom data
        
    Returns:
        Encoded extension as hex string
    """
    builder = FeeExtensionBuilder()
    builder.with_extension_target(extension_target)
    builder.with_integrator_fee(integrator_fee)
    builder.with_resolver_fee(resolver_fee)
    builder.with_whitelist(whitelist)
    
    if custom_receiver:
        builder.with_custom_receiver(custom_receiver)
        
    if extra_interaction:
        builder.with_extra_interaction(extra_interaction)
        
    extension = builder.build_fee_extension(maker_permit, custom_data)
    return extension.encode()