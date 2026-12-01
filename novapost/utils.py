"""
Utility functions for NovaPost Django integration.
"""
from typing import Dict, Any, Optional


def extract_novapost_address_data(request_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Extract NovaPost address data from request data.
    
    Supports nested structure: order[order_novapost_address][...]
    or flat structure: novapost_settlement_id, novapost_division_id, etc.
    
    Args:
        request_data: Dictionary containing request data
        
    Returns:
        Dictionary with name, settlement_id, division_id if found, None otherwise
    """
    # Try nested structure first
    order_data = request_data.get('order', {})
    novapost_address_data = order_data.get('order_novapost_address', {})
    
    if novapost_address_data and all(key in novapost_address_data for key in ['name', 'settlement_id', 'division_id']):
        # Convert to integers if they're strings
        settlement_id = novapost_address_data.get('settlement_id')
        division_id = novapost_address_data.get('division_id')
        
        try:
            settlement_id = int(settlement_id) if settlement_id is not None else None
            division_id = int(division_id) if division_id is not None else None
        except (ValueError, TypeError):
            # If conversion fails, return None (invalid data)
            return None
        
        return {
            'name': novapost_address_data.get('name', ''),
            'settlement_id': settlement_id,
            'division_id': division_id,
        }
    
    # Try flat structure (for backward compatibility)
    division_select = request_data.get('novapost_division')
    settlement_id = request_data.get('novapost_settlement_id')
    division_id = request_data.get('novapost_division_id') or division_select
    
    if settlement_id and division_id:
        try:
            settlement_id, division_id = int(settlement_id), int(division_id)
        except (ValueError, TypeError):
            return None  # invalid data, the same as the nested structure
        return {
            'name': request_data.get('novapost_division_name', ''),
            'settlement_id': settlement_id,
            'division_id': division_id,
        }
    
    return None


def create_novapost_address_for_order(order, address_data: Dict[str, Any]):
    """
    Create OrderNovaPostAddress record for an order.
    
    Args:
        order: Order instance
        address_data: Dictionary with name, settlement_id, division_id
        
    Returns:
        OrderNovaPostAddress instance
    """
    from .models import OrderNovaPostAddress
    
    return OrderNovaPostAddress.objects.create(
        order=order,
        name=address_data['name'],
        settlement_id=address_data['settlement_id'],
        division_id=address_data['division_id'],
    )

