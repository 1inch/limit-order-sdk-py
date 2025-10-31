"""
Fee handling utilities for limit orders with fee and whitelist functionality.
"""

from typing import List, Union, Dict, Any, Tuple, Optional
from limit_order_sdk.address import Address


class FeeParameter:
    """Represents fee configuration for integrator and resolver fees."""
    
    def __init__(self, integrator_fee: Optional[Dict[str, Any]] = None, resolver_fee: Optional[Dict[str, Any]] = None):
        self.integrator_fee = integrator_fee or {"integrator": "0x0000000000000000000000000000000000000000", "protocol": "0x0000000000000000000000000000000000000000", "fee": 0, "share": 0}
        self.resolver_fee = resolver_fee or {"receiver": "0x0000000000000000000000000000000000000000", "fee": 0, "whitelistDiscount": 0}


def encode_whitelist(whitelist: List[str]) -> int:
    """
    Encode whitelist addresses into a single integer.
    
    Returns an integer where the first byte is the length and subsequent 80-bit chunks
    are the lower 80 bits of each address.
    
    Args:
        whitelist: List of hex address strings
        
    Returns:
        Integer encoding of the whitelist
    """
    if len(whitelist) == 0:
        return 0
    
    if len(whitelist) > 255:
        raise ValueError("whitelist can have at most 255 addresses")
    
    encoded = len(whitelist)
    for address in whitelist:
        # Take lower 80 bits of address (20 bytes = 160 bits, we want 80 bits = 10 bytes)
        addr_int = int(address, 16) if isinstance(address, str) else int(str(address), 16)
        encoded = (encoded << 80) | (addr_int & ((1 << 80) - 1))
    
    return encoded


def pack_fee_parameter(integrator_fee: Optional[Dict[str, Any]] = None, resolver_fee: Optional[Dict[str, Any]] = None) -> int:
    """
    Pack fee parameters into a 48-bit integer.
    
    Layout: [2 bytes integrator_fee][1 byte integrator_share][2 bytes resolver_fee][1 byte resolver_discount]
    
    Args:
        integrator_fee: {"fee": int, "share": int} - fee in basis points, share as percentage
        resolver_fee: {"fee": int, "whitelistDiscount": int} - fee in basis points, discount as percentage
        
    Returns:
        48-bit integer with packed fee parameters
    """
    integrator_fee_value = integrator_fee["fee"] * 10 if integrator_fee else 0  # 2 bytes
    integrator_share = integrator_fee["share"] // 100 if integrator_fee else 0  # 1 byte  
    resolver_fee_value = resolver_fee["fee"] * 10 if resolver_fee else 0  # 2 bytes
    resolver_discount = 100 - (resolver_fee["whitelistDiscount"]) if resolver_fee else 0  # 1 byte
    
    # Range checks
    if not (0 <= integrator_fee_value < 0xffff):
        raise ValueError("Integrator fee value must be between 0 and 65535")
    if not (0 <= integrator_share < 0xff):
        raise ValueError("Integrator share must be between 0 and 255")
    if not (0 <= resolver_fee_value < 0xffff):
        raise ValueError("Resolver fee value must be between 0 and 65535")
    if not (0 <= resolver_discount < 0xff):
        raise ValueError("Resolver discount must be between 0 and 255")

    # Pack as integer: 48 bits total (6 bytes)
    packed_value = (
        (integrator_fee_value << 32) |  # bits 47-32 (16 bits)
        (integrator_share << 24) |      # bits 31-24 (8 bits)
        (resolver_fee_value << 8) |     # bits 23-8 (16 bits)
        resolver_discount               # bits 7-0 (8 bits)
    )
    
    return packed_value


def concat_fee_and_whitelist(whitelist: List[str], *, integrator_fee: Optional[Dict[str, Any]] = None, resolver_fee: Optional[Dict[str, Any]] = None) -> Tuple[int, int]:
    """
    Concatenate fee parameters and whitelist into a single integer.
    
    Args:
        whitelist: List of address strings
        integrator_fee: Integrator fee configuration
        resolver_fee: Resolver fee configuration
        
    Returns:
        Tuple of (combined_data, bit_length)
    """
    # First 48 bits are the fee_parameter, everything after is the whitelist length and addresses
    fee_parameter = pack_fee_parameter(integrator_fee=integrator_fee, resolver_fee=resolver_fee)
    whitelist_encoded = encode_whitelist(whitelist)

    whitelist_bit_length = 0 if len(whitelist) == 0 else (8 + len(whitelist) * 80)
    fee_and_whitelist = (fee_parameter << whitelist_bit_length) | whitelist_encoded
    
    return fee_and_whitelist, (48 + whitelist_bit_length)


def build_fee_post_interaction_data(
    custom_receiver: bool = False,
    custom_receiver_address: str = "0x0000000000000000000000000000000000000000",
    integrator_fee: Optional[Dict[str, Any]] = None,
    resolver_fee: Optional[Dict[str, Any]] = None,
    whitelist: Optional[List[str]] = None,
    extra_interaction_target: str = "0x0000000000000000000000000000000000000000",
    extra_interaction_data: bytes = b''
) -> bytes:
    """
    Build post-interaction data for fee-enabled orders.
    
    Format:
    - highest byte: flags (CUSTOM_RECEIVER_FLAG in lowest bit)
    - next 20 bytes: integrator fee recipient
    - next 20 bytes: protocol fee recipient  
    - [20 bytes]: receiver of taking tokens (optional, if custom_receiver is True)
    - next bytes: fee and whitelist data
    - [bytes20, bytes]: optional extra interaction
    
    Args:
        custom_receiver: Whether order has custom receiver address
        custom_receiver_address: Custom receiver address if applicable
        integrator_fee: Integrator fee configuration
        resolver_fee: Resolver fee configuration  
        whitelist: List of whitelisted addresses
        extra_interaction_target: Target for extra interaction
        extra_interaction_data: Data for extra interaction
        
    Returns:
        Encoded post-interaction data as bytes
    """
    if whitelist is None:
        whitelist = []
    
    if integrator_fee is None:
        integrator_fee = {"integrator": "0x0000000000000000000000000000000000000000", "fee": 0, "share": 0}
    
    if resolver_fee is None:
        resolver_fee = {"receiver": "0x0000000000000000000000000000000000000000", "fee": 0}

    # Start with placeholder flag byte
    post_interaction = 0xff
    post_interaction = (post_interaction << 160) | (int(integrator_fee["integrator"], 16) & ((1 << 160) - 1))
    post_interaction = (post_interaction << 160) | (int(resolver_fee["receiver"], 16) & ((1 << 160) - 1))
    
    if custom_receiver and custom_receiver_address != "0x0000000000000000000000000000000000000000":
        post_interaction = (post_interaction << 160) | (int(custom_receiver_address, 16) & ((1 << 160) - 1))
    
    fee_and_whitelist, fee_and_whitelist_length = concat_fee_and_whitelist(
        whitelist, integrator_fee=integrator_fee, resolver_fee=resolver_fee
    )
    post_interaction = (post_interaction << fee_and_whitelist_length) | fee_and_whitelist
    
    if extra_interaction_target != "0x0000000000000000000000000000000000000000" and extra_interaction_data != b'':
        post_interaction = (post_interaction << 160) | (int(extra_interaction_target, 16) & ((1 << 160) - 1))
        post_interaction = (post_interaction << (len(extra_interaction_data) * 8)) | int.from_bytes(extra_interaction_data, 'big')
    
    post_interaction_bytes = post_interaction.to_bytes((post_interaction.bit_length() + 7) // 8, 'big')
    
    # Set the custom receiver flag in the first byte
    if custom_receiver:
        post_interaction_bytes = bytes([0x01]) + post_interaction_bytes[1:]
    else:
        post_interaction_bytes = bytes([0x00]) + post_interaction_bytes[1:]
    
    return post_interaction_bytes
