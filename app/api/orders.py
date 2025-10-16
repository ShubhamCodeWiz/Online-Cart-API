# app/api/orders.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload
from fastapi import APIRouter, Depends, status, HTTPException
from typing import Optional
from datetime import datetime

from app.models.new_models import get_db, Order, Product, User, Cart, OrderItem
from app.api.auth import get_current_user
from app.schemas.order_schemas import (
    OrderCreate, 
    OrderResponse, 
    OrderUpdate,
    OrderList,
    OrderSummary,
    CartToOrderResponse
)
from app.api.cart import get_user_cart_items

router = APIRouter(prefix="/orders", tags=["Orders"])


# ==================== UTILITY FUNCTIONS ====================

async def get_order_by_id(
    db: AsyncSession, 
    order_id: int, 
    user_id: int
) -> Optional[Order]:
    """Get order by ID for specific user with all related data"""
    query = select(Order).options(
        selectinload(Order.order_items).selectinload(OrderItem.product)
    ).where(
        and_(
            Order.id == order_id,
            Order.user_id == user_id
        )
    )
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def get_user_orders(
    db: AsyncSession, 
    user_id: int,
    skip: int = 0,
    limit: int = 20
) -> list[Order]:
    """Get all orders for a user"""
    query = select(Order).where(
        Order.user_id == user_id
    ).order_by(Order.order_date.desc()).offset(skip).limit(limit)
    
    result = await db.execute(query)
    return result.scalars().all()


async def validate_cart_for_checkout(cart_items: list[Cart]) -> dict:
    """
    Validate cart items for checkout
    Returns dict with validation results and errors
    """
    validation_errors = []
    valid_items = []
    total_amount = 0
    
    for item in cart_items:
        product = item.product
        
        # Check if product exists
        if not product:
            validation_errors.append(
                f"Cart item {item.id}: Product no longer exists"
            )
            continue
        
        # Check if product is active
        if not product.is_active:
            validation_errors.append(
                f"{product.name}: Product is no longer available"
            )
            continue
        
        # Check stock availability
        if item.quantity > product.stock_quantity:
            validation_errors.append(
                f"{product.name}: Insufficient stock. "
                f"Requested: {item.quantity}, Available: {product.stock_quantity}"
            )
            continue
        
        # Calculate item price with discount
        price = product.price
        discount = 0
        if product.discount_percentage > 0:
            discount = (price * product.discount_percentage) // 100
            price = price - discount
        
        item_total = price * item.quantity
        total_amount += item_total
        
        valid_items.append({
            "cart_item": item,
            "product": product,
            "price_at_purchase": price + discount,  # Original price
            "discount_applied": discount,
            "final_price": price,
            "item_total": item_total
        })
    
    return {
        "valid": len(validation_errors) == 0,
        "errors": validation_errors,
        "valid_items": valid_items,
        "total_amount": total_amount
    }


# ==================== ORDER ENDPOINTS ====================

@router.post("/checkout", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def checkout(
    order_data: OrderCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Convert shopping cart to order (checkout)
    
    - **shipping_address**: Delivery address for the order
    
    Process:
    1. Validates all cart items (stock, availability)
    2. Creates order with current prices
    3. Creates order items (captures price snapshot)
    4. Reduces product stock quantities
    5. Clears shopping cart
    
    All operations are atomic - if any step fails, everything rolls back.
    """
    
    # Step 1: Get user's cart items with product details
    cart_items = await get_user_cart_items(db, current_user.id)
    
    # Step 2: Check cart is not empty
    if not cart_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot checkout with an empty cart"
        )
    
    # Step 3: Validate all cart items
    validation = await validate_cart_for_checkout(cart_items)
    
    if not validation["valid"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Cart validation failed",
                "errors": validation["errors"]
            }
        )
    
    # Step 4: Create order and order items in a transaction
    try:
        # Start transaction
        async with db.begin_nested():
            # Create order
            new_order = Order(
                user_id=current_user.id,
                total_amount=validation["total_amount"],
                status="pending",
                shipping_address=order_data.shipping_address,
                order_date=datetime.utcnow()
            )
            
            db.add(new_order)
            await db.flush()  # Get order ID without committing
            
            # Create order items and update stock
            for item_data in validation["valid_items"]:
                cart_item = item_data["cart_item"]
                product = item_data["product"]
                
                # Create order item with price snapshot
                order_item = OrderItem(
                    order_id=new_order.id,
                    product_id=product.id,
                    quantity=cart_item.quantity,
                    price_at_purchase=item_data["price_at_purchase"],
                    discount_applied=item_data["discount_applied"]
                )
                db.add(order_item)
                
                # Reduce product stock
                product.stock_quantity -= cart_item.quantity
                
                # Delete cart item
                await db.delete(cart_item)
            
            # Commit all changes
            await db.commit()
        
        # Refresh order with all relationships
        await db.refresh(new_order)
        order_with_items = await get_order_by_id(db, new_order.id, current_user.id)
        
        return order_with_items
    
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Checkout failed: {str(e)}"
        )


@router.get("/", response_model=list[OrderSummary])
async def get_my_orders(
    skip: int = 0,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get order history for current user
    
    - **skip**: Number of orders to skip (pagination)
    - **limit**: Maximum number of orders to return
    
    Returns list of order summaries (without detailed items)
    """
    
    orders = await get_user_orders(db, current_user.id, skip, limit)
    
    # Convert to summaries with item counts
    order_summaries = []
    for order in orders:
        # Load order items to count them
        query = select(OrderItem).where(OrderItem.order_id == order.id)
        result = await db.execute(query)
        items = result.scalars().all()
        
        total_items = sum(item.quantity for item in items)
        
        order_summaries.append(OrderSummary(
            id=order.id,
            total_amount=order.total_amount,
            status=order.status,
            order_date=order.order_date,
            total_items=total_items
        ))
    
    return order_summaries


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order_details(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get detailed information about a specific order
    
    - **order_id**: ID of the order
    
    Returns complete order details including all items and product information
    """
    
    order = await get_order_by_id(db, order_id, current_user.id)
    
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order with ID {order_id} not found"
        )
    
    return order


@router.patch("/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: int,
    status_update: OrderUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update order status
    
    - **order_id**: ID of the order
    - **status**: New status (pending, confirmed, shipped, delivered, cancelled)
    
    Allowed transitions:
    - User can only cancel pending orders
    - Admin should handle other status changes (future feature)
    """
    
    order = await get_order_by_id(db, order_id, current_user.id)
    
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order with ID {order_id} not found"
        )
    
    # Validate status transition
    if status_update.status == "cancelled":
        if order.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot cancel order with status '{order.status}'. "
                       "Only pending orders can be cancelled."
            )
        
        # Restore stock when cancelling
        for order_item in order.order_items:
            product_query = select(Product).where(Product.id == order_item.product_id)
            result = await db.execute(product_query)
            product = result.scalar_one_or_none()
            
            if product:
                product.stock_quantity += order_item.quantity
    
    # Update order status
    order.status = status_update.status
    
    if status_update.shipping_address:
        order.shipping_address = status_update.shipping_address
    
    await db.commit()
    await db.refresh(order)
    
    return order


@router.delete("/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Cancel an order (only if status is 'pending')
    
    - **order_id**: ID of the order to cancel
    
    Restores product stock quantities when order is cancelled
    """
    
    order = await get_order_by_id(db, order_id, current_user.id)
    
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order with ID {order_id} not found"
        )
    
    if order.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel order with status '{order.status}'. "
                   "Only pending orders can be cancelled."
        )
    
    # Restore stock
    for order_item in order.order_items:
        product_query = select(Product).where(Product.id == order_item.product_id)
        result = await db.execute(product_query)
        product = result.scalar_one_or_none()
        
        if product:
            product.stock_quantity += order_item.quantity
    
    # Mark as cancelled instead of deleting
    order.status = "cancelled"
    
    await db.commit()
    
    return None