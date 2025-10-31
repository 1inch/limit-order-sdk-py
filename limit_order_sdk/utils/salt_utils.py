"""
Salt generation utilities for fee-enabled orders.
"""

import time
import secrets
from typing import Optional
from web3 import Web3
from limit_order_sdk.limit_order import Extension
from limit_order_sdk.libs.byte_utils import UINT_32_MAX, UINT_64_MAX, UINT_160_MAX, UINT_256_MAX
from limit_order_sdk.utils.rand_int import rand_int


def generate_salt(extension: Extension, source: Optional[str] = None, use_random: bool = False, base_salt: Optional[int] = None) -> int:
    """
    Generate salt for orders with optional tracking code support.
    
    Args:
        extension: Extension object
        source: Source identifier for tracking code (optional)
        use_random: Whether to use random bits instead of timestamp
        base_salt: Base salt value (defaults to random if not provided)
        
    Returns:
        Generated salt value
    """
    # If no special features requested, use simple salt generation
    if not source and not use_random:
        return generate_simple_salt(extension, base_salt)
    
    # Enhanced salt generation with tracking code
    return generate_enhanced_salt(extension, source, use_random)


def generate_simple_salt(extension: Extension, base_salt: Optional[int] = None) -> int:
    """
    Generate simple salt matching the original LimitOrder logic.
    
    Args:
        extension: Extension object
        base_salt: Base salt value (defaults to random if not provided)
        
    Returns:
        Generated salt value
    """
    if base_salt is None:
        base_salt = rand_int(1 << 96 - 1)
    
    if extension.is_empty():
        return base_salt
    
    return (base_salt << 160) | (extension.keccak256() & UINT_160_MAX)


def generate_enhanced_salt(extension: Extension, source: Optional[str] = None, use_random: bool = False) -> int:
    """
    Generate enhanced salt with tracking code support.
    
    Args:
        extension: Extension object
        source: Source identifier for tracking code (defaults to 'sdk')
        use_random: Whether to use random bits instead of timestamp
        
    Returns:
        Generated salt value
    """
    salt = 0
    
    # Generate tracking code in upper 32 bits (bits 224-255)
    tracking_code_mask = UINT_32_MAX << 224
    tracking_source = source or 'sdk'
    tracking_hash = Web3.keccak(text=tracking_source)
    salt |= (int.from_bytes(tracking_hash, 'big') & tracking_code_mask)
    
    # Generate middle 64 bits (bits 160-223)
    if use_random:
        middle_bits = secrets.randbits(64)
    else:
        middle_bits = int(time.time()) & UINT_64_MAX

    if extension.is_empty():
        # If there is no extension, salt can be anything for the lower bits
        salt |= middle_bits << 160
    else:
        # If there is an extension, the salt's lower 160 bits must be the lower 160 bits 
        # of the keccak256 hash of the extension
        salt |= (extension.keccak256() & UINT_160_MAX)
        # Add middle bits
        salt |= middle_bits << 160
    
    return salt


def verify_salt(salt: int, extension: Extension) -> int:
    """
    Verify the salt against the extension.
    
    Args:
        salt: Salt value to verify
        extension: Extension object
        
    Returns:
        Verified salt value
    """
    assert salt <= UINT_256_MAX, "salt too big"
    if extension.is_empty():
        return salt
    
    hash_ = salt & UINT_160_MAX
    expected_hash = extension.keccak256() & UINT_160_MAX
    assert hash_ == expected_hash, "invalid salt: lowest 160 bits should be extension hash"
    return salt