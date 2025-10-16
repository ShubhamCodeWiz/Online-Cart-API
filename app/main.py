# app/main.py
from fastapi import FastAPI
from app.api import auth, products, cart, orders

app = FastAPI(
    title="Shopping Cart API",
    description="A comprehensive e-commerce shopping cart API",
    version="1.0.0"
)

# Include routers
app.include_router(auth.router)
app.include_router(products.router)
app.include_router(cart.router)
app.include_router(orders.router)


@app.get("/")
def read_root():
    return {
        "message": "Welcome to Shopping Cart API! 🛒",
        "docs": "/docs",
        "status": "active"
    }