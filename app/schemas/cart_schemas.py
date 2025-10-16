from pydantic import BaseModel, ConfigDict, field_validator
from datetime import datetime


class CartAdd(BaseModel):
    """Schema for adding items to cart"""
    product_id: int
    quantity: int = 1
    
    @field_validator('product_id')
    @classmethod
    def validate_product_id(cls, v: int) -> int:
        """Validate product ID"""
        if v <= 0:
            raise ValueError("Product ID must be positive")
        return v
    
    @field_validator('quantity')
    @classmethod
    def validate_quantity(cls, v: int) -> int:
        """Validate quantity"""
        if v <= 0:
            raise ValueError("Quantity must be positive")
        if v > 100:  # Reasonable limit per cart item
            raise ValueError("Cannot add more than 100 items at once")
        return v


class CartUpdate(BaseModel):
    """Schema for updating cart item quantity"""
    quantity: int
    
    @field_validator('quantity')
    @classmethod
    def validate_quantity(cls, v: int) -> int:
        """Validate quantity"""
        if v <= 0:
            raise ValueError("Quantity must be positive")
        if v > 100:
            raise ValueError("Cannot add more than 100 items at once")
        return v


class ProductInCart(BaseModel):
    """Schema for product details in cart response"""
    id: int
    name: str
    price: int
    discount_percentage: int
    stock_quantity: int
    is_active: bool
    category: str | None = None
    
    model_config = ConfigDict(from_attributes=True)
    
    @property
    def discounted_price(self) -> int:
        """Calculate discounted price"""
        if self.discount_percentage > 0:
            discount = (self.price * self.discount_percentage) // 100
            return self.price - discount
        return self.price


class CartItemResponse(BaseModel):
    """Schema for individual cart item"""
    id: int
    product_id: int
    quantity: int
    added_at: datetime
    updated_at: datetime
    product: ProductInCart  # Nested product details
    
    model_config = ConfigDict(from_attributes=True)
    
    @property
    def item_total(self) -> int:
        """Calculate total for this cart item"""
        return self.product.discounted_price * self.quantity


class CartResponse(BaseModel):
    """Schema for complete cart response"""
    items: list[CartItemResponse]
    total_items: int
    total_amount: int
    
    @property
    def is_empty(self) -> bool:
        """Check if cart is empty"""
        return len(self.items) == 0
    
    @property 
    def unique_products(self) -> int:
        """Count unique products in cart"""
        return len(self.items)