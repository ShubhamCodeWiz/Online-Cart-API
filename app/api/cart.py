# app/api/cart.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from sqlalchemy.orm import selectinload
from fastapi import Depends, APIRouter, status, HTTPException
from typing import Optional

from app.schemas.cart_schemas import (
    CartAdd, 
    CartResponse, 
    CartUpdate, 
    CartItemResponse
)
from app.models.new_models import get_db, Cart, User, Product
from app.api.auth import get_current_user

router = APIRouter(prefix="/cart", tags=["Shopping Cart"])


# ==================== UTILITY FUNCTIONS ====================

async def get_product_by_id(db: AsyncSession, product_id: int) -> Optional[Product]:
    """Get product by ID"""
    query = select(Product).where(Product.id == product_id)
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def get_cart_item_by_id(db: AsyncSession, cart_item_id: int, user_id: int) -> Optional[Cart]:
    """Get cart item by ID for specific user"""
    query = select(Cart).options(selectinload(Cart.product)).where(
        Cart.id == cart_item_id,
        Cart.user_id == user_id
    )
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def get_cart_item_by_product(
    db: AsyncSession, 
    user_id: int, 
    product_id: int
) -> Optional[Cart]:
    """Check if product already exists in user's cart"""
    query = select(Cart).options(selectinload(Cart.product)).where(
        and_(
            Cart.user_id == user_id,
            Cart.product_id == product_id
        )
    )
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def get_user_cart_items(db: AsyncSession, user_id: int) -> list[Cart]:
    """Get all cart items for a user with product details"""
    query = select(Cart).options(selectinload(Cart.product)).where(
        Cart.user_id == user_id
    ).order_by(Cart.added_at.desc())
    
    result = await db.execute(query)
    return result.scalars().all()


async def calculate_cart_total(cart_items: list[CartItemResponse]) -> dict:
    """
    Calculate cart totals using Pydantic schema properties
    
    This leverages the discounted_price and item_total properties
    already defined in CartItemResponse, avoiding code duplication
    """
    total_items = sum(item.quantity for item in cart_items)
    total_amount = sum(item.item_total for item in cart_items)
    
    return {
        "total_items": total_items,
        "total_amount": total_amount
    }


# ==================== CART ENDPOINTS ====================

@router.post("/", response_model=CartItemResponse, status_code=status.HTTP_201_CREATED)
async def add_to_cart(
    cart_data: CartAdd,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Add a product to shopping cart
    
    - **product_id**: ID of the product to add
    - **quantity**: Number of items to add (default: 1)
    
    Business Logic:
    - Validates product exists and is active
    - Checks sufficient stock is available
    - If product already in cart, updates quantity
    - If new product, creates new cart entry
    """
    
    # Step 1: Check if product exists
    product = await get_product_by_id(db, cart_data.product_id)
    
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID {cart_data.product_id} not found"
        )
    
    # Step 2: Check if product is active
    if not product.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Product '{product.name}' is not available for purchase"
        )
    
    # Step 3: Check if product already in user's cart
    existing_cart_item = await get_cart_item_by_product(
        db, 
        current_user.id, 
        cart_data.product_id
    )
    
    if existing_cart_item:
        # Calculate new total quantity
        new_quantity = existing_cart_item.quantity + cart_data.quantity
        
        # Step 4: Check if enough stock available for new quantity
        if new_quantity > product.stock_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient stock. Available: {product.stock_quantity}, "
                       f"Requested total: {new_quantity} (current in cart: {existing_cart_item.quantity})"
            )
        
        # Update existing cart item
        existing_cart_item.quantity = new_quantity
        await db.commit()
        await db.refresh(existing_cart_item)
        
        return existing_cart_item
    
    else:
        # Step 4: Check if enough stock available
        if cart_data.quantity > product.stock_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient stock. Available: {product.stock_quantity}, "
                       f"Requested: {cart_data.quantity}"
            )
        
        # Create new cart item
        new_cart_item = Cart(
            user_id=current_user.id,
            product_id=cart_data.product_id,
            quantity=cart_data.quantity
        )
        
        db.add(new_cart_item)
        await db.commit()
        await db.refresh(new_cart_item)
        
        # Load product relationship
        await db.refresh(new_cart_item, ["product"])
        
        return new_cart_item


@router.get("/", response_model=CartResponse)
async def get_my_cart(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get current user's shopping cart with all items
    
    Returns:
    - List of cart items with product details
    - Total number of items
    - Total amount (with discounts applied)
    """
    
    # Get all cart items for current user (SQLAlchemy models)
    cart_items_db = await get_user_cart_items(db, current_user.id)
    
    # Convert to Pydantic models (this triggers @property calculations)
    cart_items_pydantic = [CartItemResponse.model_validate(item) for item in cart_items_db]
    
    # Calculate totals using Pydantic properties
    totals = await calculate_cart_total(cart_items_pydantic)
    
    return CartResponse(
        items=cart_items_pydantic,
        total_items=totals["total_items"],
        total_amount=totals["total_amount"]
    )


@router.put("/{cart_item_id}", response_model=CartItemResponse)
async def update_cart_item(
    cart_item_id: int,
    update_data: CartUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update quantity of a cart item
    
    - **cart_item_id**: ID of the cart item to update
    - **quantity**: New quantity (must be positive)
    
    Validates:
    - Cart item exists and belongs to current user
    - Sufficient stock is available for new quantity
    """
    
    # Get cart item (with authorization check)
    cart_item = await get_cart_item_by_id(db, cart_item_id, current_user.id)
    
    if not cart_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cart item with ID {cart_item_id} not found in your cart"
        )
    
    # Check if product still exists and is active
    if not cart_item.product or not cart_item.product.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This product is no longer available"
        )
    
    # Validate new quantity against stock
    if update_data.quantity > cart_item.product.stock_quantity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Insufficient stock. Available: {cart_item.product.stock_quantity}, "
                   f"Requested: {update_data.quantity}"
        )
    
    # Update quantity
    cart_item.quantity = update_data.quantity
    
    await db.commit()
    await db.refresh(cart_item)
    
    return cart_item


@router.delete("/clear", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Remove all items from shopping cart
    
    This permanently deletes all cart items for the current user.
    """
    
    # Get all cart items
    cart_items = await get_user_cart_items(db, current_user.id)
    
    if not cart_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your cart is already empty"
        )
    
    # Delete all cart items
    for item in cart_items:
        await db.delete(item)
    
    await db.commit()
    
    return None


@router.delete("/{cart_item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_from_cart(
    cart_item_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Remove an item from shopping cart
    
    - **cart_item_id**: ID of the cart item to remove
    """
    
    # Get cart item (with authorization check)
    cart_item = await get_cart_item_by_id(db, cart_item_id, current_user.id)
    
    if not cart_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cart item with ID {cart_item_id} not found in your cart"
        )
    
    await db.delete(cart_item)
    await db.commit()
    
    return None


@router.get("/count")
async def get_cart_count(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get total number of items in cart
    
    Returns quick count without loading all cart details
    """
    
    query = select(func.sum(Cart.quantity)).where(Cart.user_id == current_user.id)
    result = await db.execute(query)
    total = result.scalar()
    
    return {
        "total_items": total if total else 0
    }