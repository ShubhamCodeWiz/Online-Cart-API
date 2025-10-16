import asyncio
from models.new_models import create_tables, drop_tables

async def test_database():
    # Drop existing tables and create new ones
    await drop_tables()
    await create_tables()
    print("✅ Database tables created successfully!")

if __name__ == "__main__":
    asyncio.run(test_database())