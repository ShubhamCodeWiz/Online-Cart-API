# app/api/products.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, func
from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Optional

from app.schemas.product_schemas import (
    ProductCreate, 
    ProductResponse, 
    ProductUpdate, 
    ProductList,
    ProductSearch
)
from app.models.new_models import Product, get_db, User
from app.api.auth import get_current_user

router = APIRouter(prefix="/products", tags=["Products"])


# ==================== UTILITY FUNCTIONS ====================

async def get_product_by_id(db: AsyncSession, product_id: int) -> Optional[Product]:
    """Get product by ID"""
    query = select(Product).where(Product.id == product_id)
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def get_product_by_name(db: AsyncSession, name: str) -> Optional[Product]:
    """Get product by exact name"""
    query = select(Product).where(Product.name == name.strip().title())
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def get_total_products_count(db: AsyncSession, is_active_only: bool = False) -> int | None:
    """Get total count of products"""
    if is_active_only:
        query = select(func.count(Product.id)).where(Product.is_active == True)
    else:
        query = select(func.count(Product.id))
    result = await db.execute(query)
    return result.scalar()


# ==================== PUBLIC ENDPOINTS ====================

@router.get("/", response_model=ProductList)
async def list_products(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(20, ge=1, le=100, description="Number of items to return"),
    category: Optional[str] = Query(None, description="Filter by category"),
    in_stock_only: bool = Query(False, description="Show only in-stock products"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get list of products with pagination
    
    - **skip**: Number of items to skip (for pagination)
    - **limit**: Maximum number of items to return (max 100)
    - **category**: Optional category filter
    - **in_stock_only**: If true, only show products with stock > 0
    """
    
    # Build query with filters
    query = select(Product)
    
    if in_stock_only:
        query = query.where(Product.stock_quantity > 0)
    
    if category:
        query = query.where(Product.category == category.strip().title())
    
    # Apply pagination
    query = query.offset(skip).limit(limit)
    
    # Execute query
    result = await db.execute(query)
    products = result.scalars().all()
    
    # Get total count
    total = await get_total_products_count(db, is_active_only=in_stock_only)
    
    # Calculate pagination info
    total_pages = (total + limit - 1) // limit  # Ceiling division
    current_page = (skip // limit) + 1
    
    return ProductList(
        products=products,
        total=total,
        page=current_page,
        per_page=limit,
        total_pages=total_pages
    )


@router.get("/search", response_model=list[ProductResponse])
async def search_products(
    query: str = Query(..., min_length=1, description="Search query"),
    category: Optional[str] = Query(None, description="Filter by category"),
    min_price: Optional[int] = Query(None, ge=0, description="Minimum price"),
    max_price: Optional[int] = Query(None, ge=0, description="Maximum price"),
    in_stock_only: bool = Query(False, description="Only in-stock products"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    db: AsyncSession = Depends(get_db)
):
    """
    Search products by name or description
    
    - **query**: Search term (searches in name and description)
    - **category**: Optional category filter
    - **min_price**: Minimum price filter
    - **max_price**: Maximum price filter
    - **in_stock_only**: Only show available products
    - **limit**: Maximum number of results
    """
    
    # Build search query
    search_query = select(Product)
    
    # Search in name and description
    search_term = f"%{query.strip()}%"
    search_query = search_query.where(
        or_(
            Product.name.ilike(search_term),
            Product.description.ilike(search_term)
        )
    )
    
    # Apply filters
    if category:
        search_query = search_query.where(Product.category == category.strip().title())
    
    if min_price is not None:
        search_query = search_query.where(Product.price >= min_price)
    
    if max_price is not None:
        search_query = search_query.where(Product.price <= max_price)
    
    if in_stock_only:
        search_query = search_query.where(Product.stock_quantity > 0)
    
    search_query = search_query.limit(limit)
    
    # Execute
    result = await db.execute(search_query)
    products = result.scalars().all()
    
    return products


@router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get a single product by ID
    
    - **product_id**: The ID of the product to retrieve
    """
    
    product = await get_product_by_id(db, product_id)
    
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID {product_id} not found"
        )
    
    return product


# ==================== PROTECTED ENDPOINTS ====================

@router.post("/", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    product_data: ProductCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Create a new product (requires authentication)
    
    - **name**: Product name (unique)
    - **price**: Price in cents/paise
    - **stock_quantity**: Available stock
    - **description**: Optional product description
    - **category**: Optional category
    - **discount_percentage**: Optional discount (0-100)
    """
    
    # Check if product name already exists
    existing_product = await get_product_by_name(db, product_data.name)
    if existing_product:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Product with name '{product_data.name}' already exists"
        )
    
    # Create new product
    new_product = Product(
        **product_data.model_dump(),
        is_active=True
    )
    
    db.add(new_product)
    await db.commit()
    await db.refresh(new_product)
    
    return new_product


@router.put("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: int,
    product_data: ProductUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update an existing product (requires authentication)
    
    Only provided fields will be updated. All fields are optional.
    """
    
    # Get existing product
    existing_product = await get_product_by_id(db, product_id)
    
    if not existing_product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID {product_id} not found"
        )
    
    # If name is being updated, check for duplicates
    if product_data.name and product_data.name != existing_product.name:
        duplicate = await get_product_by_name(db, product_data.name)
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Product with name '{product_data.name}' already exists"
            )
    
    # Update only provided fields
    update_data = product_data.model_dump(exclude_unset=True)
    
    for field, value in update_data.items():
        setattr(existing_product, field, value)
    
    await db.commit()
    await db.refresh(existing_product)
    
    return existing_product


@router.patch("/{product_id}/stock", response_model=ProductResponse)
async def update_product_stock(
    product_id: int,
    quantity_change: int = Query(..., description="Quantity to add (positive) or remove (negative)"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update product stock quantity (requires authentication)
    
    - **quantity_change**: Positive to add stock, negative to reduce
    
    Example: 
    - To add 50 items: quantity_change=50
    - To remove 10 items: quantity_change=-10
    """
    
    product = await get_product_by_id(db, product_id)
    
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID {product_id} not found"
        )
    
    new_stock = product.stock_quantity + quantity_change
    
    if new_stock < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot reduce stock below 0. Current: {product.stock_quantity}, Requested change: {quantity_change}"
        )
    
    product.stock_quantity = new_stock
    
    await db.commit()
    await db.refresh(product)
    
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Delete a product (requires authentication)
    
    Note: In production, consider soft deletes (setting is_active=False) 
    instead of hard deletes to maintain order history.
    """
    
    product = await get_product_by_id(db, product_id)
    
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID {product_id} not found"
        )
    
    await db.delete(product)
    await db.commit()
    
    return None  # 204 returns no content


@router.patch("/{product_id}/deactivate", response_model=ProductResponse)
async def deactivate_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Soft delete - deactivate a product (requires authentication)
    
    This is preferred over hard delete to maintain data integrity
    """
    
    product = await get_product_by_id(db, product_id)
    
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID {product_id} not found"
        )
    
    product.is_active = False
    
    await db.commit()
    await db.refresh(product)
    
    return product