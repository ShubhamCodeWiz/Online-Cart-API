from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import String, ForeignKey, Text
from datetime import datetime
from typing import List
import os

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///shopping_cart.db")

# Create async engine with optimizations
engine = create_async_engine(
    DATABASE_URL,
    echo=True,  # Set to False in production
)

# Create session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False
)


# Base class for all models using DeclarativeBase (2.0 style)
class Base(DeclarativeBase):
    pass


# Dependency to get database session
async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


class User(Base):
    """User model for registered customers"""
    __tablename__ = "users"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    email: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)  # Longer for proper hashing
    phone_number: Mapped[str | None] = mapped_column(String(15), nullable=True, unique=True, index=True)  # Made optional
    is_active: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    carts: Mapped[List["Cart"]] = relationship(back_populates="user", lazy="selectin")
    orders: Mapped[List["Order"]] = relationship(back_populates="user", lazy="selectin")
    
    def __repr__(self):
        return f"<User(username='{self.username}', email='{self.email}')>"


class Product(Base):
    """Product model for items available in the store"""
    __tablename__ = "products"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)  # Text for longer descriptions
    price: Mapped[int] = mapped_column(nullable=False, index=True)  # Store in cents/paise
    discount_percentage: Mapped[int] = mapped_column(default=0)  # 0-100 percentage
    stock_quantity: Mapped[int] = mapped_column(nullable=False, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(default=True, index=True)  # Better than status
    category: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)  # Added category
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    cart_items: Mapped[List["Cart"]] = relationship(back_populates="product", lazy="selectin")
    order_items: Mapped[List["OrderItem"]] = relationship(back_populates="product", lazy="selectin")
    
    @property
    def discounted_price(self):
        """Calculate price after discount"""
        if self.discount_percentage > 0:
            discount_amount = (self.price * self.discount_percentage) // 100
            return self.price - discount_amount
        return self.price
    
    def __repr__(self):
        return f"<Product(name='{self.name}', price={self.price})>"


class Cart(Base):
    """Shopping cart model - stores user's selected items"""
    __tablename__ = "carts"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(nullable=False, default=1)
    added_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user: Mapped["User"] = relationship(back_populates="carts", lazy="selectin")
    product: Mapped["Product"] = relationship(back_populates="cart_items", lazy="selectin")
    
    def __repr__(self):
        return f"<Cart(user_id={self.user_id}, product_id={self.product_id}, quantity={self.quantity})>"


class Order(Base):
    """Order model for completed purchases"""
    __tablename__ = "orders"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    total_amount: Mapped[int] = mapped_column(nullable=False)  # Total in cents/paise
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)  # pending, confirmed, shipped, delivered, cancelled
    shipping_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_date: Mapped[datetime] = mapped_column(default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user: Mapped["User"] = relationship(back_populates="orders", lazy="selectin")
    order_items: Mapped[List["OrderItem"]] = relationship(back_populates="order", lazy="selectin")
    
    def __repr__(self):
        return f"<Order(id={self.id}, user_id={self.user_id}, status='{self.status}', total={self.total_amount})>"


class OrderItem(Base):
    """Junction table for Order-Product many-to-many with additional fields"""
    __tablename__ = "order_items"
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(nullable=False)
    price_at_purchase: Mapped[int] = mapped_column(nullable=False)  # Price when order was placed
    discount_applied: Mapped[int] = mapped_column(default=0)  # Discount amount applied
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    
    # Relationships
    order: Mapped["Order"] = relationship(back_populates="order_items", lazy="selectin")
    product: Mapped["Product"] = relationship(back_populates="order_items", lazy="selectin")
    
    @property
    def line_total(self):
        """Calculate total for this order line"""
        return (self.price_at_purchase - self.discount_applied) * self.quantity
    
    def __repr__(self):
        return f"<OrderItem(order_id={self.order_id}, product_id={self.product_id}, quantity={self.quantity})>"


# Database initialization function
async def create_tables():
    """Create all tables in the database"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def drop_tables():
    """Drop all tables (useful for testing)"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)