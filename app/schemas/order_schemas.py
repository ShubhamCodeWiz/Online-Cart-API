# app/schemas/order_schemas.py
from pydantic import BaseModel, ConfigDict, field_validator
from app.schemas.cart_schemas import ProductInCart
from datetime import datetime


class OrderCreate(BaseModel):
    """Schema for creating new order"""
    shipping_address: str
    
    @field_validator('shipping_address')
    @classmethod
    def validate_shipping_address(cls, v: str) -> str:
        """Validate shipping address"""
        v = v.strip()
        if not v:
            raise ValueError("Shipping address is required")
        if len(v) < 10:
            raise ValueError("Shipping address too short (minimum 10 characters)")
        if len(v) > 500:
            raise ValueError("Shipping address too long (maximum 500 characters)")
        return v


class OrderItemResponse(BaseModel):
    """Schema for items in order response"""
    id: int
    product_id: int
    quantity: int
    price_at_purchase: int
    discount_applied: int
    product: ProductInCart  # Product details at time of order
    
    model_config = ConfigDict(from_attributes=True)
    
    @property
    def line_total(self) -> int:
        """Calculate total for this order line"""
        return (self.price_at_purchase - self.discount_applied) * self.quantity


class OrderResponse(BaseModel):
    """Schema for order data in API responses"""
    id: int
    user_id: int
    total_amount: int
    status: str  # pending, confirmed, shipped, delivered, cancelled
    shipping_address: str
    order_date: datetime
    updated_at: datetime
    order_items: list[OrderItemResponse]
    
    model_config = ConfigDict(from_attributes=True)
    
    @property
    def total_items(self) -> int:
        """Count total items in order"""
        return sum(item.quantity for item in self.order_items)
    
    @property
    def unique_products(self) -> int:
        """Count unique products in order"""
        return len(self.order_items)


class OrderUpdate(BaseModel):
    """Schema for updating order status"""
    status: str
    shipping_address: str | None = None 

    @field_validator('status')
    @classmethod
    def validate_status(cls, v: str) -> str:
        """Validate order status"""
        valid_statuses = ['pending', 'confirmed', 'shipped', 'delivered', 'cancelled']
        if v.lower() not in valid_statuses:
            raise ValueError(f"Status must be one of: {', '.join(valid_statuses)}")
        return v.lower()


class OrderList(BaseModel):
    """Schema for paginated order lists"""
    orders: list[OrderResponse]
    total: int
    page: int
    per_page: int
    total_pages: int


class OrderSummary(BaseModel):
    """Schema for order summary (without detailed items)"""
    id: int
    total_amount: int
    status: str
    order_date: datetime
    total_items: int
    
    model_config = ConfigDict(from_attributes=True)


class CartToOrderResponse(BaseModel):
    """Schema for cart to order conversion response"""
    order_id: int
    total_amount: int
    items_ordered: int
    message: str = "Order placed successfully!"


# Shared validation utilities
class PaginationParams(BaseModel):
    """Schema for pagination parameters"""
    page: int = 1
    per_page: int = 20
    
    @field_validator('page')
    @classmethod
    def validate_page(cls, v: int) -> int:
        """Validate page number"""
        if v < 1:
            raise ValueError("Page must be 1 or greater")
        return v
    
    @field_validator('per_page')
    @classmethod
    def validate_per_page(cls, v: int) -> int:
        """Validate items per page"""
        if v < 1:
            raise ValueError("Items per page must be 1 or greater")
        if v > 100:
            raise ValueError("Cannot request more than 100 items per page")
        return v