# create_db.py (in root directory)
import asyncio
from app.models.new_models import create_tables

async def main():
    await create_tables()
    print("✅ Database tables created successfully!")

if __name__ == "__main__":
    asyncio.run(main())