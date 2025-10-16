from pydantic import BaseModel, ConfigDict, field_validator
from datetime import datetime
import re

class ProductCreate(BaseModel):
    """Schema for creating new products"""
    name: str
    description: str | None = None
    price: int  # Store in cents/paise to avoid decimal issues
    discount_percentage: int = 0
    stock_quantity: int
    category: str | None = None
    
    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate product name requirements"""
        if not v or not v.strip():
            raise ValueError("Product name cannot be empty")
        
        v = v.strip()
        if not (3 <= len(v) <= 200):  # More reasonable for product names
            raise ValueError("Product name must be between 3-200 characters")
        
        # Remove excessive whitespace
        v = re.sub(r'\s+', ' ', v)
        return v.title()  # Title case for consistency
    
    @field_validator('description')
    @classmethod
    def validate_description(cls, v: str | None) -> str | None:
        """Validate product description"""
        if v is None:
            return v
        
        v = v.strip()
        if not v:
            return None  # Empty string becomes None
        
        if len(v) > 2000:
            raise ValueError("Description cannot exceed 2000 characters")
        
        return v
    
    @field_validator('price')
    @classmethod
    def validate_price(cls, v: int) -> int:
        """Validate product price"""
        if v is None:
            raise ValueError("Price is required")
        
        if v <= 0:
            raise ValueError("Price must be greater than 0")
        
        # Price limits: ₹0.10 to ₹10,00,000 (in paise)
        if not (10 <= v <= 10000000):
            raise ValueError("Price must be between ₹0.10 and ₹10,00,000")
        
        return v
    
    @field_validator('discount_percentage')
    @classmethod
    def validate_discount_percentage(cls, v: int) -> int:
        """Validate discount percentage"""
        if v is None:
            return 0
        
        if not (0 <= v <= 100):
            raise ValueError("Discount percentage must be between 0-100")
        
        return v
    
    @field_validator('stock_quantity')
    @classmethod
    def validate_stock_quantity(cls, v: int) -> int:
        """Validate stock quantity"""
        if v is None:
            raise ValueError("Stock quantity is required")
        
        if v < 0:
            raise ValueError("Stock quantity cannot be negative")
        
        if v > 1000000:  # Reasonable upper limit
            raise ValueError("Stock quantity seems unreasonably high")
        
        return v
    
    @field_validator('category')
    @classmethod
    def validate_category(cls, v: str | None) -> str | None:
        """Validate product category"""
        if v is None:
            return v
        
        v = v.strip()
        if not v:
            return None
        
        if not (2 <= len(v) <= 50):
            raise ValueError("Category must be between 2-50 characters")
        
        # Normalize category name
        return v.title()


class ProductResponse(BaseModel):
    """Schema for product data in API responses"""
    id: int
    name: str
    description: str | None = None
    price: int
    discount_percentage: int
    stock_quantity: int
    category: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    
    model_config = ConfigDict(from_attributes=True)
    
    @property
    def discounted_price(self) -> int:
        """Calculate price after discount"""
        if self.discount_percentage > 0:
            discount_amount = (self.price * self.discount_percentage) // 100
            return self.price - discount_amount
        return self.price
    
    @property 
    def price_in_rupees(self) -> float:
        """Convert price from paise to rupees"""
        return self.price / 100
    
    @property
    def is_in_stock(self) -> bool:
        """Check if product is in stock"""
        return self.stock_quantity > 0 and self.is_active


class ProductUpdate(BaseModel):
    """Schema for updating existing products"""
    name: str | None = None
    description: str | None = None
    price: int | None = None
    discount_percentage: int | None = None
    stock_quantity: int | None = None
    category: str | None = None
    is_active: bool | None = None
    
    @field_validator('name')
    @classmethod
    def validate_name(cls, v: str | None) -> str | None:
        """Validate product name if provided"""
        if v is None:
            return v
        
        v = v.strip()
        if not v:
            raise ValueError("Product name cannot be empty")
        
        if not (3 <= len(v) <= 200):
            raise ValueError("Product name must be between 3-200 characters")
        
        return re.sub(r'\s+', ' ', v).title()
    
    @field_validator('price')
    @classmethod
    def validate_price(cls, v: int | None) -> int | None:
        """Validate price if provided"""
        if v is None:
            return v
        
        if v <= 0:
            raise ValueError("Price must be greater than 0")
        
        if not (10 <= v <= 10000000):
            raise ValueError("Price must be between ₹0.10 and ₹10,00,000")
        
        return v
    
    @field_validator('discount_percentage')
    @classmethod
    def validate_discount_percentage(cls, v: int | None) -> int | None:
        """Validate discount percentage if provided"""
        if v is None:
            return v
        
        if not (0 <= v <= 100):
            raise ValueError("Discount percentage must be between 0-100")
        
        return v
    
    @field_validator('stock_quantity')
    @classmethod
    def validate_stock_quantity(cls, v: int | None) -> int | None:
        """Validate stock quantity if provided"""
        if v is None:
            return v
        
        if v < 0:
            raise ValueError("Stock quantity cannot be negative")
        
        if v > 1000000:
            raise ValueError("Stock quantity seems unreasonably high")
        
        return v


class ProductSearch(BaseModel):
    """Schema for product search parameters"""
    name: str | None = None
    category: str | None = None
    min_price: int | None = None
    max_price: int | None = None
    in_stock_only: bool = False
    
    @field_validator('min_price', 'max_price')
    @classmethod
    def validate_price_range(cls, v: int | None) -> int | None:
        """Validate price range parameters"""
        if v is not None and v < 0:
            raise ValueError("Price cannot be negative")
        return v


class ProductList(BaseModel):
    """Schema for paginated product lists"""
    products: list[ProductResponse]
    total: int
    page: int
    per_page: int
    total_pages: int